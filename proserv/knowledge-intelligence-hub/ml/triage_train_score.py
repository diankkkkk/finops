# Databricks notebook source
# MAGIC %md
# MAGIC # Sanitization Triage Classifier — train, gate, serve
# MAGIC Learns the triage route (clear-pass / human-review / dual-review) from an asset's detected-entity
# MAGIC profile, its tier and the **AI-suggested tier** (ai_classify), then:
# MAGIC 1. trains on the synthetic seed labels **plus every human-confirmed label** from the app
# MAGIC    (`triage_labels`: approved routes, reviewer corrections, reversed auto-clears — weighted higher),
# MAGIC 2. promotes the new version to `@prod` only if it does not lose dual-review recall (the leak-risk
# MAGIC    metric) and does not auto-clear anything a human reversed,
# MAGIC 3. serves `@prod` on a scale-to-zero Model Serving endpoint the app calls for real-time triage,
# MAGIC 4. batch-scores every pipeline asset into `gold_sanitization_triage_predictions`.
# MAGIC
# MAGIC Run by the setup job and by the weekly `triage_retrain` job (continuous improvement).

# COMMAND ----------

import json
import mlflow
import numpy as np
import pandas as pd
from mlflow.models.signature import infer_signature

dbutils.widgets.text("catalog", "proserv", "Catalog")
dbutils.widgets.text("schema", "knowledge_intelligence_hub", "Schema")
dbutils.widgets.text("experiment_path", "", "MLflow experiment path")
dbutils.widgets.text("endpoint_name", "kih-triage-classifier", "Serving endpoint")
dbutils.widgets.text("app_sp", "", "App service principal (CAN_QUERY on the endpoint)")
dbutils.widgets.text("auto_clear_threshold", "0.95", "Auto-clear confidence threshold")

CATALOG = dbutils.widgets.get("catalog")
SCHEMA = dbutils.widgets.get("schema")
ENDPOINT = dbutils.widgets.get("endpoint_name")
APP_SP = dbutils.widgets.get("app_sp").strip()
THRESHOLD = float(dbutils.widgets.get("auto_clear_threshold"))
MODEL_NAME = f"{CATALOG}.{SCHEMA}.sanitization_triage_classifier"
LABELS_TABLE = f"{CATALOG}.{SCHEMA}.triage_labels"
PRED_TABLE = f"{CATALOG}.{SCHEMA}.gold_sanitization_triage_predictions"
_exp = dbutils.widgets.get("experiment_path")
if not _exp:
    _user = spark.sql("SELECT current_user()").collect()[0][0]
    _exp = f"/Workspace/Users/{_user}/firm_knowledge_demo/experiments/triage_classifier"
EXPERIMENT = _exp

mlflow.set_registry_uri("databricks-uc")
try:
    from databricks.sdk import WorkspaceClient

    WorkspaceClient().workspace.mkdirs(EXPERIMENT.rsplit("/", 1)[0])
except Exception as _e:
    print(f"mkdirs skipped: {_e}")
mlflow.set_experiment(EXPERIMENT)

# COMMAND ----------

# MAGIC %md
# MAGIC ## Training data — synthetic seed labels + human-confirmed labels from the app

# COMMAND ----------

FEATURES = ["confidentiality_tier", "ai_tier", "entity_count", "count_client_name",
            "count_person_pii", "count_financials", "count_project_codename"]
LABEL = "triage_route"
CLASSES = ["clear-pass", "human-review", "dual-review"]
cls_to_idx = {c: i for i, c in enumerate(CLASSES)}

# Seed: the synthetic silver labels. They have no document text, so the AI tier
# is approximated by the recorded tier.
seed = spark.table(f"{CATALOG}.{SCHEMA}.silver_sanitization").select(
    "asset_id", "confidentiality_tier", "entity_count", "count_client_name", "count_person_pii",
    "count_financials", "count_project_codename", LABEL).toPandas()
seed["ai_tier"] = seed["confidentiality_tier"]
seed["source"] = "seed"
seed["weight"] = 1.0

# Human labels written by the app on every Sanitize decision. Created empty on
# first run so the app can append to it.
spark.sql(f"""
  CREATE TABLE IF NOT EXISTS {LABELS_TABLE} (
    asset_id STRING, confidentiality_tier INT, ai_tier INT, entity_count INT,
    count_client_name INT, count_person_pii INT, count_financials INT, count_project_codename INT,
    predicted_route STRING, route_confidence DOUBLE, final_route STRING, outcome STRING,
    decided_by STRING, model_version STRING, labeled_at TIMESTAMP)
""")
human = spark.sql(f"""
  SELECT * FROM (
    SELECT *, row_number() OVER (PARTITION BY asset_id ORDER BY labeled_at DESC) AS rn FROM {LABELS_TABLE}
  ) WHERE rn = 1
""").toPandas()
human = human.rename(columns={"final_route": LABEL})
human["source"] = "human"
# A reversed auto-clear is the most costly mistake — weight it highest.
human["weight"] = np.where(human["outcome"] == "auto_clear_reversed", 5.0, 3.0)
print(f"seed labels: {len(seed)}  human labels: {len(human)}")
if len(human):
    print(human["outcome"].value_counts())

cols = ["asset_id", *FEATURES, LABEL, "source", "weight"]
pdf = pd.concat([seed[cols], human[cols]] if len(human) else [seed[cols]], ignore_index=True)
for c in FEATURES:
    pdf[c] = pd.to_numeric(pdf[c], errors="coerce").fillna(0)
# A human label overrides the seed label for the same asset.
pdf = pdf.sort_values("source").drop_duplicates("asset_id", keep="first") if len(human) else pdf
train = pdf[pdf[LABEL].isin(CLASSES)].copy()
y = train[LABEL].map(cls_to_idx).astype(int)
X = train[FEATURES]
W = train["weight"]
print(train[LABEL].value_counts())

# COMMAND ----------

# MAGIC %md
# MAGIC ## Train multiclass XGBoost (Optuna) — evaluated on a held-out split

# COMMAND ----------

import optuna
import xgboost as xgb
from sklearn.model_selection import train_test_split
from sklearn.metrics import (accuracy_score, f1_score, precision_recall_fscore_support,
                             confusion_matrix, classification_report)

Xtr, Xval, ytr, yval, Wtr, Wval, Str, Sval = train_test_split(
    X, y, W, train["source"], test_size=0.25, random_state=42, stratify=y)


def objective(trial):
    params = dict(
        objective="multi:softprob", num_class=len(CLASSES), eval_metric="mlogloss",
        max_depth=trial.suggest_int("max_depth", 2, 6),
        learning_rate=trial.suggest_float("learning_rate", 0.05, 0.3),
        n_estimators=trial.suggest_int("n_estimators", 50, 250),
        subsample=trial.suggest_float("subsample", 0.7, 1.0),
        colsample_bytree=trial.suggest_float("colsample_bytree", 0.7, 1.0),
    )
    m = xgb.XGBClassifier(**params)
    m.fit(Xtr, ytr, sample_weight=Wtr)
    return accuracy_score(yval, m.predict(Xval))


study = optuna.create_study(direction="maximize")
study.optimize(objective, n_trials=10)
best = study.best_params


def dual_recall(model, Xs, ys):
    pred = model.predict(Xs)
    _, rec, _, _ = precision_recall_fscore_support(ys, pred, labels=[cls_to_idx["dual-review"]],
                                                   average=None, zero_division=0)
    return float(rec[0])


def reversed_auto_clears(predict_proba):
    """How many human-reversed auto-clears this model would STILL auto-clear."""
    if not len(human):
        return 0
    rev = human[human["outcome"] == "auto_clear_reversed"]
    if not len(rev):
        return 0
    p = predict_proba(rev[FEATURES].apply(pd.to_numeric, errors="coerce").fillna(0))
    return int(((p.argmax(axis=1) == cls_to_idx["clear-pass"]) & (p.max(axis=1) >= THRESHOLD)).sum())

# COMMAND ----------

# MAGIC %md
# MAGIC ## Serving wrapper — returns the route AND its confidence (probability)

# COMMAND ----------


class TriageModel(mlflow.pyfunc.PythonModel):
    """Wraps the XGBoost classifier so the endpoint returns route + confidence."""

    def __init__(self, booster_model):
        self.model = booster_model

    def predict(self, context, model_input):
        X_ = model_input[FEATURES].apply(pd.to_numeric, errors="coerce").fillna(0)
        proba = self.model.predict_proba(X_)
        idx = proba.argmax(axis=1)
        return pd.DataFrame({
            "route": [CLASSES[i] for i in idx],
            "confidence": proba.max(axis=1).round(4),
            "p_clear_pass": proba[:, 0].round(4),
            "p_human_review": proba[:, 1].round(4),
            "p_dual_review": proba[:, 2].round(4),
        })


with mlflow.start_run(run_name="triage_xgb") as run:
    final = xgb.XGBClassifier(objective="multi:softprob", num_class=len(CLASSES),
                              eval_metric="mlogloss", **best)
    final.fit(Xtr, ytr, sample_weight=Wtr)
    yval_pred = final.predict(Xval)
    acc = accuracy_score(yval, yval_pred)
    new_dual = dual_recall(final, Xval, yval)
    new_reversed = reversed_auto_clears(final.predict_proba)
    mlflow.log_params({**best, "n_seed": int((train.source == "seed").sum()),
                       "n_human": int((train.source == "human").sum()), "threshold": THRESHOLD})
    mlflow.log_metrics({"val_accuracy": acc, "dual_review_recall": new_dual,
                        "macro_f1": float(f1_score(yval, yval_pred, average="macro", zero_division=0)),
                        "reversed_auto_clears_still_cleared": new_reversed})
    prec, rec, f1, _ = precision_recall_fscore_support(yval, yval_pred, labels=list(range(len(CLASSES))),
                                                       average=None, zero_division=0)
    for i, cls in enumerate(CLASSES):
        s = cls.replace("-", "_")
        mlflow.log_metrics({f"precision_{s}": float(prec[i]), f"recall_{s}": float(rec[i]), f"f1_{s}": float(f1[i])})
    mlflow.log_dict({"labels": CLASSES, "matrix": confusion_matrix(yval, yval_pred).tolist()}, "confusion_matrix.json")
    mlflow.log_text(classification_report(yval, yval_pred, zero_division=0), "classification_report.txt")
    mlflow.log_dict(dict(zip(FEATURES, [float(v) for v in final.feature_importances_])), "feature_importance.json")

    sample = Xval.head(5)
    wrapped = TriageModel(final)
    mlflow.pyfunc.log_model(
        artifact_path="model", python_model=wrapped,
        signature=infer_signature(sample, wrapped.predict(None, sample)),
        input_example=sample, registered_model_name=MODEL_NAME,
        pip_requirements=["xgboost", "pandas", "scikit-learn"],
    )
    run_id = run.info.run_id
print(f"new model: val_accuracy={acc:.3f} dual_review_recall={new_dual:.3f} reversed_still_cleared={new_reversed}")

# COMMAND ----------

# MAGIC %md
# MAGIC ## Promotion gate — @prod only moves if the new version is at least as safe

# COMMAND ----------

from mlflow.tracking import MlflowClient

client = MlflowClient(registry_uri="databricks-uc")
versions = client.search_model_versions(f"name='{MODEL_NAME}'")
latest = max(int(v.version) for v in versions)
promote, reason = True, "first version"
try:
    prod = client.get_model_version_by_alias(MODEL_NAME, "prod")
    prod_model = mlflow.pyfunc.load_model(f"models:/{MODEL_NAME}@prod")
    try:
        pv = prod_model.predict(Xval.copy())
        prod_pred = pv["route"].map(cls_to_idx).values if isinstance(pv, pd.DataFrame) else np.asarray(pv)
        prod_dual = float(precision_recall_fscore_support(
            yval, prod_pred, labels=[cls_to_idx["dual-review"]], average=None, zero_division=0)[1][0])
    except Exception as e:  # older @prod (different features) — can't compare like for like
        print(f"@prod v{prod.version} not comparable ({e}); promoting the new schema")
        prod_dual = -1.0
    if new_dual + 1e-9 < prod_dual:
        promote, reason = False, f"dual-review recall {new_dual:.3f} < @prod {prod_dual:.3f}"
    elif new_reversed > 0:
        promote, reason = False, f"would still auto-clear {new_reversed} human-reversed documents"
    else:
        reason = f"dual-review recall {new_dual:.3f} >= @prod {prod_dual:.3f}, no reversed auto-clears"
except Exception:
    pass  # no @prod yet

if promote:
    client.set_registered_model_alias(MODEL_NAME, "prod", latest)
prod_version = int(client.get_model_version_by_alias(MODEL_NAME, "prod").version)
with mlflow.start_run(run_id=run_id):
    mlflow.set_tags({"promoted": str(promote), "promotion_reason": reason, "prod_version": str(prod_version)})
print(f"promote={promote} ({reason}); @prod = v{prod_version}")

# COMMAND ----------

# MAGIC %md
# MAGIC ## Serve @prod on a scale-to-zero Model Serving endpoint (real-time triage)

# COMMAND ----------

from databricks.sdk import WorkspaceClient
from databricks.sdk.service.serving import EndpointCoreConfigInput, ServedEntityInput

w = WorkspaceClient()
served = [ServedEntityInput(entity_name=MODEL_NAME, entity_version=str(prod_version),
                            workload_size="Small", scale_to_zero_enabled=True)]
existing = {e.name for e in w.serving_endpoints.list()}
if ENDPOINT in existing:
    cur = w.serving_endpoints.get(ENDPOINT)
    cur_versions = [e.entity_version for e in (cur.config.served_entities or [])] if cur.config else []
    if str(prod_version) not in cur_versions:
        w.serving_endpoints.update_config_and_wait(name=ENDPOINT, served_entities=served)
        print(f"endpoint {ENDPOINT} → v{prod_version}")
    else:
        print(f"endpoint {ENDPOINT} already serving v{prod_version}")
else:
    w.serving_endpoints.create_and_wait(name=ENDPOINT, config=EndpointCoreConfigInput(name=ENDPOINT, served_entities=served))
    print(f"created endpoint {ENDPOINT} serving v{prod_version}")

if APP_SP:
    from databricks.sdk.service.serving import ServingEndpointAccessControlRequest, ServingEndpointPermissionLevel

    ep = w.serving_endpoints.get(ENDPOINT)
    w.serving_endpoints.update_permissions(ep.id, access_control_list=[
        ServingEndpointAccessControlRequest(service_principal_name=APP_SP,
                                            permission_level=ServingEndpointPermissionLevel.CAN_QUERY)])
    spark.sql(f"GRANT MODIFY, SELECT ON TABLE {LABELS_TABLE} TO `{APP_SP}`")
    print(f"granted {APP_SP} CAN_QUERY on {ENDPOINT} + MODIFY on {LABELS_TABLE}")

# COMMAND ----------

# MAGIC %md
# MAGIC ## Batch-score every pipeline asset → predictions table

# COMMAND ----------

score = seed.copy()
for c in FEATURES:
    score[c] = pd.to_numeric(score[c], errors="coerce").fillna(0)
prod_model = mlflow.pyfunc.load_model(f"models:/{MODEL_NAME}@prod")
pred = prod_model.predict(score[FEATURES])
out = pd.DataFrame({
    "asset_id": score["asset_id"], "predicted_route": pred["route"], "route_confidence": pred["confidence"],
    "tier": score["confidentiality_tier"].astype(int), "entity_count": score["entity_count"].astype(int),
})
out_sdf = spark.createDataFrame(out).withColumn("predicted_at", __import__("pyspark").sql.functions.current_timestamp())
out_sdf.write.mode("overwrite").option("overwriteSchema", "true").saveAsTable(PRED_TABLE)
dist = out["predicted_route"].value_counts().to_dict()
print(f"scored {len(out)} assets → {PRED_TABLE}: {dist}")

dbutils.notebook.exit(json.dumps(dict(
    model_version=latest, prod_version=prod_version, promoted=promote, reason=reason,
    accuracy=round(float(acc), 3), dual_review_recall=round(new_dual, 3),
    n_human_labels=int(len(human)), endpoint=ENDPOINT,
    n_clear_pass=int(dist.get("clear-pass", 0)), n_human_review=int(dist.get("human-review", 0)),
    n_dual_review=int(dist.get("dual-review", 0)))))
