"""Scoring request and response fields (PRD Design, Interface) and the MLflow signature.

The response uses nested Object and Array types. If Model Serving rejects them, JSON_STRING_FIELDS
become JSON-encoded strings with the same field names (R7); `NESTED` switches the shape.
"""
import json

REQUEST = [
    ("authorization_id", "long"), ("pan_record_id", "long"), ("cardholder_account_id", "long"),
    ("request_timestamp", "string"), ("amount_requested", "double"), ("currency_code", "string"),
    ("merchant_category_code", "string"), ("payment_channel", "string"), ("is_card_present", "boolean"),
    ("is_cross_border", "boolean"), ("card_type", "string"), ("network_di_score", "double"),
    ("network_di_reason_code", "string"),
]
REQUEST_FIELDS = [n for n, _ in REQUEST]
# Gate 2 (A19, Spencer): optional. A recorded test-window authorization sent again (the feed, detail
# rescoring, the injector) carries its authorization_id as replay_ref, and the endpoint scores it with the
# point-in-time features of that moment from features.replay_features, not the card's current online row.
# A replay_ref that does not resolve for the request's card and account is an error, never a fallback.
REPLAY_REF = "replay_ref"
REQUEST_OPTIONAL = [(REPLAY_REF, "string")]

SCORE = [("source", "string"), ("score", "double"), ("score_band", "string"), ("reason_code", "string"), ("simulated", "boolean")]
REASON = [("feature", "string"), ("value", "double"), ("contribution", "double"), ("direction", "string")]
TIMING = [("feature_lookup", "double"), ("model", "double"), ("routing", "double"), ("server_total", "double")]

RESPONSE = [
    ("authorization_id", "long"), ("segment_code", "string"), ("scores", ("array", SCORE)),
    ("inhouse_reasons", ("array", REASON)), ("inhouse_base_value", "double"), ("inhouse_margin", "double"),
    ("deciding_source", "string"), ("decline_threshold", "double"), ("review_threshold", "double"),
    ("recommendation", "string"), ("rule_version_id", "long"), ("routing_version", "string"),
    ("model_version", "string"), ("feature_set_hash", "string"), ("feature_source", "string"),
    ("feature_age_ms", "long"), ("timing_ms", ("object", TIMING)), ("disclaimer", "string"),
]
RESPONSE_FIELDS = [n for n, _ in RESPONSE]
JSON_STRING_FIELDS = ("scores", "inhouse_reasons", "timing_ms")

# Opt-in request param for the T2 additivity check (AC-18): with explain=full the response also
# carries the full TreeSHAP vector, so base + sum(all contributions) == margin is checkable on the
# endpoint. Default top5 keeps the response exactly RESPONSE_FIELDS.
EXPLAIN_PARAM, EXPLAIN_DEFAULT, EXPLAIN_FULL = "explain", "top5", "full"
FULL_CONTRIBUTIONS = "inhouse_contributions"
CONTRIBUTION = [("feature", "string"), ("contribution", "double")]

SOURCES = ("network_di", "plaid", "ews", "issuer_inhouse")
SIMULATED_SOURCES = ("network_di", "plaid", "ews")
RECOMMENDATIONS = ("approve", "decline", "review")
DIRECTIONS = ("raises_risk", "lowers_risk")
DISCLAIMER = "All vendor scores simulated. Score and recommendation only; the issuer authorization host decides."

NESTED = True


def encode(record, nested=NESTED):
    """Response record in the served shape (nested, or the R7 JSON-string fallback)."""
    if nested:
        return record
    return {k: json.dumps(v) if k in JSON_STRING_FIELDS + (FULL_CONTRIBUTIONS,) else v for k, v in record.items()}


def decode(record):
    """Inverse of encode, for clients and gate checks that accept either shape."""
    return {k: json.loads(v) if k in JSON_STRING_FIELDS + (FULL_CONTRIBUTIONS,) and isinstance(v, str) else v
            for k, v in record.items()}


def signature(nested=NESTED):
    from mlflow.models import ModelSignature
    from mlflow.types.schema import Array, ColSpec, DataType, Object, ParamSchema, ParamSpec, Property, Schema

    def dtype(t):
        if isinstance(t, tuple):
            kind, fields = t
            obj = Object([Property(n, dtype(ft)) for n, ft in fields])
            return Array(obj) if kind == "array" else obj
        return getattr(DataType, t)

    inputs = Schema([ColSpec(getattr(DataType, t), n) for n, t in REQUEST]
                    + [ColSpec(getattr(DataType, t), n, required=False) for n, t in REQUEST_OPTIONAL])
    outputs = Schema([ColSpec(dtype(t) if nested or n not in JSON_STRING_FIELDS else DataType.string, n) for n, t in RESPONSE])
    params = ParamSchema([ParamSpec(EXPLAIN_PARAM, DataType.string, EXPLAIN_DEFAULT)])
    return ModelSignature(inputs=inputs, outputs=outputs, params=params)
