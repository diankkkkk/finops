"""R3 spike model: from inside a serving container, can the passthrough identity mint a Lakebase
Autoscaling database credential and query Postgres? Returns diagnostics only (env var NAMES,
never values; booleans and error class/messages; no tokens)."""
import os
import time
import traceback

import mlflow
import pandas as pd


class Probe(mlflow.pyfunc.PythonModel):
    def predict(self, context, model_input, params=None):
        out = {"env_names": ",".join(sorted(k for k in os.environ if k.startswith(("DATABRICKS", "LAKEBASE", "PG"))))}
        endpoint = os.environ.get("LAKEBASE_ENDPOINT", "")
        try:
            from databricks.sdk import WorkspaceClient
            w = WorkspaceClient()
            out["auth_type"] = str(w.config.auth_type)
            me = w.current_user.me()
            out["identity"] = me.user_name or me.application_id or ""
            out["identity_is_sp"] = bool(me.application_id and not me.user_name)
        except Exception as e:  # noqa: BLE001
            out["sdk_error"] = f"{type(e).__name__}: {str(e)[:300]}"
            return pd.DataFrame([out])
        try:
            t0 = time.perf_counter()
            token = w.postgres.generate_database_credential(endpoint=endpoint).token
            out["credential_ok"], out["credential_ms"] = bool(token), round((time.perf_counter() - t0) * 1000, 1)
        except Exception as e:  # noqa: BLE001
            out["credential_error"] = f"{type(e).__name__}: {str(e)[:300]}"
            return pd.DataFrame([out])
        try:
            import psycopg
            t0 = time.perf_counter()
            with psycopg.connect(host=os.environ["LAKEBASE_HOST"], dbname=os.environ.get("LAKEBASE_DATABASE", "fraud_online"),
                                 user=out["identity"], password=token, sslmode="require", connect_timeout=15) as conn:
                out["connect_ms"] = round((time.perf_counter() - t0) * 1000, 1)
                t0 = time.perf_counter()
                out["select_1"] = conn.execute("SELECT 1").fetchone()[0]
                out["query_ms"] = round((time.perf_counter() - t0) * 1000, 2)
        except Exception as e:  # noqa: BLE001
            out["pg_error"] = f"{type(e).__name__}: {str(e)[:300]}"
            out["pg_trace_tail"] = traceback.format_exc()[-300:]
        return pd.DataFrame([out])


mlflow.models.set_model(Probe())
