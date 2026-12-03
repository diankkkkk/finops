"""MLflow pyfunc wrapper — the serving contract for the Risk Engine.

Wraps any :class:`RiskScorer` so it can be registered in Unity Catalog and served on a Model Serving
endpoint. Because the wrapper depends only on the scorer interface, the SAME serving path carries the
v0 deterministic champion and a future ML challenger — champion/challenger promotion is a UC model
alias change, not a code change.

Input/output are plain records: the online caller sends ONLY a feature vector (a RiskFeatures row);
the AMLA RTS decomposition comes back. The scoring CONFIG the model uses — the risk-factor version,
inter-category-weights version, controls-quality baseline + version — is BAKED INTO the served model
at registration, not passed per call. A served model version *is* a pinned config: the caller should
not have to know or resend ``risk_factors_version=2026.07-v1``; the endpoint already is that version.
This keeps the online contract minimal (feature vector only) and identical to what the batch path
scores with, and it is why a config re-tune is a re-registration, not a change to every caller.

The feature EXTRACTION (Spark, governed tables) happens before the call; the endpoint scores an
already-assembled feature vector — keeping the served artifact pure and dependency-light.
"""
from __future__ import annotations

from dataclasses import asdict
from decimal import Decimal

import mlflow.pyfunc

from .core.schemas import RiskFeatures
from .core.scorer import RiskScorer


class RiskScorerServingModel(mlflow.pyfunc.PythonModel):
    """Serve a RiskScorer with its config baked in. Each input record is ONLY a RiskFeatures dict;
    the pinned config (``risk_factors_version``, ``risk_category_weights_version``,
    ``controls_quality`` + version) is captured at construction from the config the scorer was built
    with, so the online caller never supplies it."""

    def __init__(self, scorer: RiskScorer, *, risk_factors_version: str,
                 risk_category_weights_version: str, controls_quality, controls_quality_version: str,
                 controls_quality_components=()):
        self._scorer = scorer
        self._cfg = {
            "risk_factors_version": risk_factors_version,
            "risk_category_weights_version": risk_category_weights_version,
            "controls_quality": Decimal(str(controls_quality)),
            "controls_quality_version": controls_quality_version,
        }
        self._controls_quality_components = tuple(controls_quality_components)

    def predict(self, context, model_input, params=None):  # noqa: ARG002 - mlflow signature
        records = model_input.to_dict("records") if hasattr(model_input, "to_dict") else model_input
        out = []
        for rec in records:
            rec = dict(rec)  # copy — never mutate the caller's row
            # config is NOT taken from the input — it is the baked-in pinned config for this model
            rec.pop("risk_factors_version", None)
            rec.pop("risk_category_weights_version", None)
            rec.pop("controls_quality", None)
            rec.pop("controls_quality_version", None)
            if rec.get("product_risk_input") is not None:
                rec["product_risk_input"] = Decimal(str(rec["product_risk_input"]))
            features = RiskFeatures(**rec)
            result = self._scorer.score(features, **self._cfg)
            out.append(
                {
                    "customer_id": features.customer_id,
                    "inherent_risk": float(result.inherent_risk),
                    "controls_quality": float(result.controls_quality),
                    "residual_risk": float(result.residual_risk),
                    "risk_score": float(result.risk_score),
                    "risk_classification": result.risk_classification,
                    "score_completeness": float(result.score_completeness),
                    "scoring_model_version": result.scoring_model_version,
                    "risk_factors_version": result.risk_factors_version,
                    "risk_category_weights_version": result.risk_category_weights_version,
                    "controls_quality_version": result.controls_quality_version,
                    "controls_quality_components": [
                        {"control_domain": domain, "score": float(score), "weight": float(weight)}
                        for domain, score, weight in self._controls_quality_components
                    ],
                    "country_risk_id": result.country_risk_id,
                    "category_scores": {
                        c: {
                            "score": float(cs.score),
                            "contributions": [asdict(fc) | {"factor_weight": float(fc.factor_weight)}
                                              for fc in cs.contributions],
                        }
                        for c, cs in result.category_scores.items()
                    },
                    "category_weights": {
                        category: float(weight)
                        for category, weight in result.category_weights.items()
                    },
                }
            )
        return out
