"""The feature-extraction SQL — one query per customer set, explicit columns only (rule 3).

Geography (residence/creation → tier) comes from silver + the current country-risk view and is
always present after seed+config. The customer/product/channel signals come from gold tables a
MODULE fills when it runs (``screening_checks``, ``beneficial_owners``, ``customer_relationships``,
``customer_profiles``); LEFT JOINs mean that before those modules run the corresponding factors are
simply absent (NULL) and the scorer renormalizes over what is present — the score gets richer as the
suite operates, it does not fail for lack of them. The one hard input is the residence-country tier
(fail-closed if missing — see the scorer).

All reads are current-state: gold event/scd2 tables are reduced to the latest row per customer here,
so the engine scores against the customer's current picture (perpetual-KYC diffs the prior profile,
it does not reconstruct history by timestamp).
"""
from __future__ import annotations

from agent_framework.schema import fq

# One feature row per customer. `{catalog}` and an optional `{where}` (e.g. a customer_id filter or
# segment filter) are substituted by extract.py. Column names below are the RiskFeatures fields.
FEATURE_QUERY = """
WITH geo AS (
  SELECT c.customer_id,
         c.segment,
         c.customer_type,
         COALESCE(i.country_of_residence, e.country_of_creation) AS country_of_residence,
         i.nationalities                                          AS nationalities,
         concat(coalesce(e.nominee_shareholders, array()),
                coalesce(e.nominee_directors, array()))           AS nominee_names
  FROM {fq(catalog, 'silver', 'customers')} c
  LEFT JOIN {fq(catalog, 'silver', 'customers_individuals')}   i USING (customer_id)
  LEFT JOIN {fq(catalog, 'silver', 'customers_legal_entities')} e USING (customer_id)
),
-- latest customer-level screening result per list_type (module output; empty before screening runs)
scr AS (
  SELECT customer_id, list_type, match_status, match_score,
         ROW_NUMBER() OVER (PARTITION BY customer_id, list_type ORDER BY screened_at DESC) AS rn
  FROM {fq(catalog, 'gold', 'screening_checks')}
  WHERE customer_id IS NOT NULL
),
scr_pep       AS (SELECT customer_id, match_status FROM scr WHERE list_type='pep'          AND rn=1),
scr_sanctions AS (SELECT customer_id, match_status FROM scr WHERE list_type='sanctions'    AND rn=1),
scr_media     AS (SELECT customer_id, COUNT(*) AS hits FROM {fq(catalog, 'gold', 'screening_checks')}
                  WHERE list_type='adverse_media' AND match_status='hit' AND customer_id IS NOT NULL
                  GROUP BY customer_id),
-- ownership opacity for legal entities: latest BO stake spread + nominee presence
bo AS (
  SELECT legal_entity_customer_id AS customer_id,
         COUNT(*)                        AS bo_count,
         MAX(CASE WHEN control_type='indirect' THEN 1 ELSE 0 END) AS has_indirect
  FROM (SELECT legal_entity_customer_id, beneficial_owner_id, control_type,
               ROW_NUMBER() OVER (PARTITION BY beneficial_owner_id ORDER BY effective_from DESC) AS rn
        FROM {fq(catalog, 'gold', 'beneficial_owners')})
  WHERE rn=1
  GROUP BY legal_entity_customer_id
),
rel AS (
  SELECT customer_id_1 AS customer_id,
         MAX(CASE WHEN relationship_type='correspondent'                THEN 1 ELSE 0 END) AS is_correspondent,
         MAX(CASE WHEN relationship_type IN ('pep_family','close_associate') THEN 1 ELSE 0 END) AS is_pep_linked
  FROM {fq(catalog, 'gold', 'customer_relationships')}
  WHERE relationship_status='active'
  GROUP BY customer_id_1
),
prof AS (
  SELECT customer_id, intended_purpose, expected_transaction_pattern,
         ROW_NUMBER() OVER (PARTITION BY customer_id ORDER BY declared_at DESC) AS rn
  FROM {fq(catalog, 'gold', 'customer_profiles')}
)
SELECT
  g.customer_id,
  g.segment,
  g.customer_type,
  g.country_of_residence,
  g.nationalities,
  cr.risk_level                            AS country_risk_level,
  cr.country_risk_id                       AS country_risk_id,
  g.nominee_names,
  bo.bo_count,
  bo.has_indirect,
  scr_pep.match_status                     AS pep_match_status,
  rel.is_pep_linked,
  scr_sanctions.match_status               AS sanctions_match_status,
  COALESCE(scr_media.hits, 0)              AS adverse_media_count,
  rel.is_correspondent,
  p.intended_purpose,
  p.expected_transaction_pattern
FROM geo g
LEFT JOIN {fq(catalog, 'reference', 'v_country_risk_current')} cr ON cr.country_code = g.country_of_residence
LEFT JOIN scr_pep        ON scr_pep.customer_id        = g.customer_id
LEFT JOIN scr_sanctions  ON scr_sanctions.customer_id  = g.customer_id
LEFT JOIN scr_media      ON scr_media.customer_id      = g.customer_id
LEFT JOIN bo             ON bo.customer_id             = g.customer_id
LEFT JOIN rel            ON rel.customer_id            = g.customer_id
LEFT JOIN (SELECT * FROM prof WHERE rn=1) p ON p.customer_id = g.customer_id
{where}
"""
