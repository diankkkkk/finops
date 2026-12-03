"""Candidate scores live apart from the champion's (docs/RETRAIN-PLAN.md, D2).

The app, the source matrix and T4 read the issuer rows of fraud.score_event. A model that has not
passed the gates is scored into fraud_ml.candidate_score_event instead: the same columns, one set of rows
per model_version. Only promote_candidate moves a version into fraud.score_event.
"""
from src.common import config

CHAMPION, CANDIDATE = "champion", "candidate"
TARGETS = (CHAMPION, CANDIDATE)
SCORE_EVENT = ("fraud", "score_event")
SCORE_EVENT_EXT = ("idm_ext", "score_event_ext")
CANDIDATE_TABLE = ("fraud_ml", "candidate_score_event")
# Every table a batch_score run may change, per target. Anything else is refused before it runs.
WRITES = {CHAMPION: (SCORE_EVENT, SCORE_EVENT_EXT), CANDIDATE: (CANDIDATE_TABLE,)}
# The candidate is judged on what T4 reads; the train window would only be in-sample.
CANDIDATE_SPLITS = ("validation", "test")
COMMENT = ("Issuer in-house scores from candidate model versions (not champion), one row set per model_version. "
           "Same columns as fraud.score_event. Read by T4 --candidate-version; never shown in the demo.")


def ddl(catalog):
    """Statements with {t} for the candidate table. Idempotent: create_tables and batch_score --target candidate run them."""
    return [f"CREATE TABLE IF NOT EXISTS {{t}} LIKE {config.table(catalog, *SCORE_EVENT)}",
            f"COMMENT ON TABLE {{t}} IS '{COMMENT}'"]


def version_where(version):
    return f"model_version = '{int(version)}'"
