-- S1 ranked research briefing: watchlist (conviction, covenant z, OAS) enriched
-- with spread move (signal_features), cross-source agreement, and latest mgmt
-- tone (extracted_sentiment). One row per issuer, ranked. Boeing is #1.
WITH wl AS (
  SELECT conviction_rank, ticker, issuer_name, sector, credit_rating, conviction_score,
         oas_bps, oas_zscore_60d, covenant_zscore
  FROM state_street_demo_catalog.fi_demo.gold_daily_watchlist
  WHERE date_key = DATE '2026-06-03'
),
sf AS (
  SELECT ticker, oas_chg_7d, oas_chg_30d
  FROM state_street_demo_catalog.fi_demo.silver_signal_features_daily
  WHERE date_key = DATE '2026-06-03'
),
xs AS (
  SELECT ticker, agreement_pct, agreement_label FROM (
    SELECT ticker, agreement_pct, agreement_label,
           ROW_NUMBER() OVER (PARTITION BY ticker ORDER BY week_start DESC) rn
    FROM state_street_demo_catalog.fi_demo.silver_cross_source_agreement
  ) WHERE rn = 1
),
tn AS (
  SELECT ticker, mgmt_tone_score, doc_count FROM (
    SELECT ticker, mgmt_tone_score,
           COUNT(*) OVER (PARTITION BY ticker) AS doc_count,
           ROW_NUMBER() OVER (PARTITION BY ticker ORDER BY filed_date DESC) rn
    FROM state_street_demo_catalog.fi_demo.silver_extracted_sentiment
  ) WHERE rn = 1
)
SELECT wl.conviction_rank, wl.ticker, wl.issuer_name, wl.sector, wl.credit_rating,
       wl.conviction_score, wl.oas_bps, wl.oas_zscore_60d, wl.covenant_zscore,
       sf.oas_chg_7d, sf.oas_chg_30d,
       xs.agreement_pct, xs.agreement_label,
       tn.mgmt_tone_score, tn.doc_count
FROM wl
LEFT JOIN sf USING (ticker)
LEFT JOIN xs USING (ticker)
LEFT JOIN tn USING (ticker)
ORDER BY wl.conviction_rank
