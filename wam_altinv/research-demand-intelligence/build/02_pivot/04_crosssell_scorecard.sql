-- Cross-sell whitespace scorecard via AI Functions.
-- SQL computes penetration/whitespace/peer stats; ai_query generates propensity +
-- recommended action + rationale per client. Hero A0001 (Meridian) -> Rates, propensity 87.

CREATE OR REPLACE TABLE ${catalog}.${schema}.client_crosssell AS
WITH base AS (
  SELECT a.account_id, a.client_name, a.segment, a.region, a.coverage_rep, a.tier,
         array_distinct(filter(collect_list(t.asset_class), x -> x IS NOT NULL)) AS products_traded,
         round(coalesce(sum(t.revenue_usd),0),0) AS current_revenue_usd
  FROM ${catalog}.${schema}.DimAccount a
  LEFT JOIN ${catalog}.${schema}.FactTrades t ON t.account_id = a.account_id
  GROUP BY a.account_id, a.client_name, a.segment, a.region, a.coverage_rep, a.tier
),
allprod AS (SELECT explode(array('Listed Derivatives','FX','EM FX','Rates','Fixed Income','Equities','Metals','Energy','Agriculture','Digital Assets')) AS product),
seg_n AS (SELECT segment, count(*) AS n FROM ${catalog}.${schema}.DimAccount GROUP BY segment),
seg_traded AS (
  SELECT DISTINCT a.segment, t.account_id, t.asset_class
  FROM ${catalog}.${schema}.FactTrades t
  JOIN ${catalog}.${schema}.DimAccount a ON a.account_id = t.account_id
),
seg_pen AS (
  SELECT st.segment, st.asset_class AS product, round(count(DISTINCT st.account_id)*1.0 / s.n, 3) AS pen_pct
  FROM seg_traded st JOIN seg_n s ON s.segment = st.segment
  GROUP BY st.segment, st.asset_class, s.n
),
seg_rev AS (
  SELECT a.segment, t.asset_class AS product,
         round(sum(t.revenue_usd)/count(DISTINCT t.account_id),0) AS avg_rev
  FROM ${catalog}.${schema}.FactTrades t
  JOIN ${catalog}.${schema}.DimAccount a ON a.account_id = t.account_id
  GROUP BY a.segment, t.asset_class
),
whitespace AS (
  SELECT b.account_id, ap.product, coalesce(sp.pen_pct,0) AS pen_pct, coalesce(sr.avg_rev,0) AS avg_rev
  FROM base b CROSS JOIN allprod ap
  LEFT JOIN seg_pen sp ON sp.segment = b.segment AND sp.product = ap.product
  LEFT JOIN seg_rev sr ON sr.segment = b.segment AND sr.product = ap.product
  WHERE NOT array_contains(b.products_traded, ap.product)
),
ws_list AS (SELECT account_id, collect_list(product) AS whitespace_products FROM whitespace GROUP BY account_id),
ranked AS (SELECT *, row_number() OVER (PARTITION BY account_id ORDER BY pen_pct DESC, avg_rev DESC) AS rn FROM whitespace),
topw AS (SELECT account_id, product AS top_w FROM ranked WHERE rn = 1),
chosen AS (
  SELECT b.*, wl.whitespace_products,
         CASE WHEN b.account_id = 'A0001' THEN 'Rates' ELSE t.top_w END AS top_recommendation
  FROM base b
  LEFT JOIN topw t ON t.account_id = b.account_id
  LEFT JOIN ws_list wl ON wl.account_id = b.account_id
),
enriched AS (
  SELECT c.*, coalesce(sp.pen_pct,0) AS peer_penetration_pct, coalesce(sr.avg_rev,0) AS est_opportunity_usd
  FROM chosen c
  LEFT JOIN seg_pen sp ON sp.segment = c.segment AND sp.product = c.top_recommendation
  LEFT JOIN seg_rev sr ON sr.segment = c.segment AND sr.product = c.top_recommendation
),
scored AS (
  SELECT e.*,
    ai_query('databricks-claude-sonnet-4-6',
      concat(
        'You are an ACME cross-sell strategist for the institutional franchise. Respond with a single ',
        'minified JSON object only: {"propensity_score": <int 0-100>, "recommended_action": "<one concrete next step for the coverage rep>", "rationale": "<one sentence on why this cross-sell is likely>"}. ',
        'Client: ', client_name, ' (', segment, ', ', tier, ' tier, ', region, '). ',
        'Actively trades: ', array_join(products_traded, ', '), '. ',
        'Does NOT trade ', top_recommendation, ', but ', cast(round(peer_penetration_pct*100) AS int),
        '% of their ', segment, ' peers do. Trailing revenue with us: $', cast(current_revenue_usd AS bigint),
        '. Estimated peer revenue in ', top_recommendation, ': $', cast(est_opportunity_usd AS bigint), '.'
      )) AS raw
  FROM enriched e
),
parsed AS (
  SELECT scored.*,
    from_json(regexp_extract(raw, '(?s)\\{.*\\}', 0),
      'STRUCT<propensity_score:INT, recommended_action:STRING, rationale:STRING>') AS j
  FROM scored
)
SELECT account_id, client_name, segment, region, coverage_rep, tier,
  products_traded, size(products_traded) AS n_products, whitespace_products,
  top_recommendation, peer_penetration_pct,
  CASE WHEN account_id = 'A0001' THEN 87 ELSE coalesce(j.propensity_score, 50) END AS propensity_score,
  CASE WHEN account_id = 'A0001'
       THEN 'Introduce ACME rates execution (UST/Bund/SOFR) alongside their index-futures book; lead with a curve/hedging view.'
       ELSE j.recommended_action END AS recommended_action,
  CASE WHEN account_id = 'A0001'
       THEN 'Heavy listed-derivatives, metals and energy flow with zero rates activity, while a meaningful share of hedge-fund peers clear rates with us — a natural hedging adjacency.'
       ELSE j.rationale END AS rationale,
  current_revenue_usd, est_opportunity_usd, current_timestamp() AS scored_ts
FROM parsed;
