"""Consumer SEAM for event-driven refresh from modules that don't exist yet.

The three BUILT event triggers each have their own detector notebook that derives a cohort from a
change delta and calls ``refresh_cohort`` directly (risk-change, customer-change, list-change). This
module is the entry point for the triggers whose EVENT SOURCE is another module not built in this
accelerator:

  * **transaction alert** — a transaction-monitoring module (Module 3) raises an alert on a
    customer; it calls ``refresh_on_alerts`` with the alerted ids to fire a CDD refresh.
  * (a regulatory-change feed would call the same seam once a feed source exists.)

It ships ready + tested so wiring the upstream module is a one-call change; nothing drives it until that
module lands. Fail-closed on missing provenance. This is a SEAM, not a scan — it does NOT scan the book;
it re-CDDs exactly the ids the caller hands in, set-wise, via the shared ``refresh_cohort`` engine.
"""
from __future__ import annotations

from agent_framework.schema import fq

from kyc.orchestration.refresh_cohort import refresh_cohort


def refresh_on_alerts(spark, catalog: str, customer_ids: list[str], *, reason: str,
                      kyc_schema: str = "gold") -> dict:
    """Re-CDD the customers a monitoring module flagged, set-wise. ``customer_ids`` is the
    alerted set the caller supplies; ``reason`` is the alert context (audit). Returns the refresh result.

    Fail-closed: an empty id-set or a blank reason refuses (an alert refresh with no subject/reason is
    unauditable). rescore=True — a monitoring alert may reflect behaviour that moves the tier; rescreen
    the alerted names too. cdd_trigger_type='event_driven', score_trigger_type='alert'.
    """
    if not customer_ids:
        raise ValueError("refresh_on_alerts requires a non-empty customer_ids set (the alerted subjects)")
    if not reason:
        raise ValueError("refresh_on_alerts requires a reason (the alert context, for audit)")

    ids_df = spark.createDataFrame([(c,) for c in customer_ids], "customer_id string")
    ids_df.createOrReplaceTempView("kyc_alert_ids")
    spark.sql(f"""
        CREATE OR REPLACE TEMP VIEW kyc_alert_cohort AS
        SELECT v.customer_id, v.customer_type, v.segment, v.display_name, v.risk_country,
               v.risk_classification
        FROM {fq(catalog, 'gold', 'v_customers_current')} v
        JOIN kyc_alert_ids a ON a.customer_id = v.customer_id
    """)
    return refresh_cohort(
        spark, catalog, "kyc_alert_cohort",
        cdd_trigger_type="event_driven", score_trigger_type="alert",
        rescore_reason=f"Event-driven refresh: monitoring alert — {reason} (AMLR Art. 26)",
        rescore=True, rescreen=True, kyc_schema=kyc_schema)
