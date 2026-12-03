"""Named SELECTs for the KYC batch/headless path — governed tables → the decision inputs.

The batch onboarding pass (orchestration/onboard_all) assembles a :class:`CaseEvidence` per prospect
from these queries. All reads are of governed tables; a prospect with no screening/ownership rows
yet simply yields absent inputs (LEFT JOIN → NULL), which the decision treats fail-closed (never as
a pass). These are plain SQL strings run by ``extract.py``; the agent path uses the UC functions
instead (this is the headless twin).

Boundary: the risk classification is NOT read here — it comes from the Risk Engine via
``risk_engine_client.py`` (v_customers_current / the endpoint), kept as its own step so the KYC↔Risk seam is
explicit.
"""
from __future__ import annotations

from agent_framework.schema import fq

# Prospects to onboard: customers whose CDD has not completed yet (no complete cdd_records row).
# ``customer_status = 'prospect'`` is the onboarding population; we also re-drive any customer with
# no cdd_records row at all (idempotent — a completed onboard is skipped).
PROSPECTS_QUERY = """
SELECT c.customer_id, c.customer_type, c.segment
FROM {fq(catalog, 'silver', 'customers')} c
LEFT JOIN (
    SELECT customer_id, max(CASE WHEN cdd_status = 'complete' THEN 1 ELSE 0 END) AS done
    FROM {fq(catalog, 'gold', 'cdd_records')} GROUP BY customer_id
) d ON c.customer_id = d.customer_id
WHERE coalesce(d.done, 0) = 0
"""

# One prospect's identity + screening + ownership signals, assembled from the rows KYC has written
# for it so far (documents/identity_verifications/screening_checks/beneficial_owners). This is the
# read-back the batch decision pass uses AFTER the tool/feature pass has populated those tables.
CUSTOMER_SIGNALS_QUERY = """
WITH idv AS (
    SELECT customer_id,
           max(CASE WHEN verification_outcome = 'verified' THEN 1 ELSE 0 END) AS id_verified,
           count(*) AS id_attempts
    FROM {fq(catalog, 'gold', 'customer_identity_verifications')}
    WHERE customer_id = '{customer_id}' GROUP BY customer_id
),
screens AS (
    SELECT customer_id, list_type, match_status, matched_entry_id
    FROM {fq(catalog, 'gold', 'screening_checks')}
    WHERE customer_id = '{customer_id}' AND transaction_id IS NULL
),
bo AS (
    SELECT legal_entity_customer_id AS customer_id, count(*) AS bo_count
    FROM {fq(catalog, 'gold', 'beneficial_owners')}
    WHERE legal_entity_customer_id = '{customer_id}' AND effective_to IS NULL
    GROUP BY legal_entity_customer_id
)
SELECT
    c.customer_id, c.customer_type, c.segment,
    coalesce(idv.id_verified, 0) AS id_verified,
    coalesce(idv.id_attempts, 0) AS id_attempts,
    coalesce(bo.bo_count, 0) AS bo_count
FROM {fq(catalog, 'silver', 'customers')} c
LEFT JOIN idv ON c.customer_id = idv.customer_id
LEFT JOIN bo  ON c.customer_id = bo.customer_id
WHERE c.customer_id = '{customer_id}'
"""

# The screening hits for a prospect (one row per check) — mapped to ScreenHit by extract.py.
# match_score carries the sanctions exact-active signal (1.0 = confirmed exact+active = reject).
SCREENS_QUERY = """
SELECT list_type, match_status, matched_entry_id, match_score
FROM {fq(catalog, 'gold', 'screening_checks')}
WHERE customer_id = '{customer_id}' AND transaction_id IS NULL
"""
