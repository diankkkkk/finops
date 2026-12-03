-- ============================================================================
-- D10 (part 1) · gold_app_alerts + alert_citations (Screens 1 + 2).
-- Boeing-centric alerts joined to their evidence. Every citation resolves to a
-- real bronze_documents row + a page within that doc (page_no <= page_count);
-- the covenant snippets are verbatim from the synthetic 8-K [PAGE n] anchors.
-- ============================================================================

CREATE OR REPLACE TABLE {{ns}}.gold_app_alerts
COMMENT 'Credit alerts surfaced on Screens 1/2. Boeing dominates DEMO_AS_OF morning (downgrade, IG-only mandate breach, covenant trip, tone). Each alert has rationale + citations.'
AS SELECT * FROM VALUES
  ('ALERT_BA_DOWNGRADE','BA','RATING_DOWNGRADE','CRITICAL', TIMESTAMP'{{demo_as_of}} 09:02:00',
     'Boeing downgraded BBB-→BB+ (fallen angel)',
     'Principal agency cut BA to sub-investment-grade citing sustained negative FCF and covenant-headroom erosion. First IG→HY crossing for the name.'),
  ('ALERT_BA_BREACH','BA','MANDATE_BREACH','CRITICAL', TIMESTAMP'{{demo_as_of}} 11:47:00',
     'IG-only mandate breached in Active Duration IG',
     'BA fallen-angel takes 2.6% of STRAT_ACTDUR sub-IG across 3 lots, breaching the IG-only mandate. Immediate review required.'),
  ('ALERT_BA_COVENANT','BA','COVENANT_TRIP','HIGH', TIMESTAMP'{{demo_as_of}} 08:15:00',
     'Boeing leverage covenant tripped (6.1x > 6.0x)',
     'Latest 8-K reports net debt/EBITDA 6.1x vs 6.0x max permitted — a covenant breach pending lender waiver.'),
  ('ALERT_BA_TONE','BA','TONE_DETERIORATION','MEDIUM', TIMESTAMP'{{demo_as_of}} 07:40:00',
     'Boeing management tone sharply negative',
     'FM tone extraction over the latest BA filings shows decisively negative management tone vs the prior two calls.'),
  ('ALERT_INTC_DOWNGRADE','INTC','RATING_DOWNGRADE','LOW', TIMESTAMP'2024-09-16 09:00:00',
     'Intel outlook pressure (historical)',
     'Foundry losses pressured metrics in 2024 — included as watchlist context, no action.')
AS a(alert_id, ticker, alert_type, severity, alert_ts, title, rationale);

ALTER TABLE {{ns}}.gold_app_alerts ALTER COLUMN alert_type COMMENT 'RATING_DOWNGRADE / MANDATE_BREACH / COVENANT_TRIP / TONE_DETERIORATION.';

-- Citations: link to real bronze_documents (doc_id + page) -------------------
CREATE OR REPLACE TABLE {{ns}}.alert_citations
COMMENT 'Citation snippets backing each alert. Resolves to bronze_documents.doc_id + a page within page_count. Evidence spans the 8-K, 10-Q and 10-K filings; 8-K covenant/downgrade snippets are verbatim from the synthetic anchors, the 10-Q/10-K MD&A and risk-factor snippets are FM-extracted representations.'
AS
WITH refs AS (
  SELECT * FROM VALUES
    -- Fresh-escalation 8-K (demo "today") — verbatim from the synthetic anchors
    (1,'ALERT_BA_DOWNGRADE','8-K', DATE'{{demo_as_of}}', 1, 'principal rating agency has DOWNGRADED the Company''s senior unsecured rating from BBB- to BB+, removing the Company from investment-grade status (a "fallen angel")'),
    (2,'ALERT_BA_BREACH','8-K', DATE'{{demo_as_of}}', 2, 'net debt-to-EBITDA ratio reached 6.1x, exceeding the maximum permitted leverage covenant of 6.0x — this constitutes a covenant breach. The Company is in discussions with its lenders regarding a waiver'),
    (3,'ALERT_BA_TONE','8-K', DATE'{{demo_as_of}}', 3, 'Management''s tone is now decidedly negative. The downgrade to high yield is expected to increase the Company''s cost of capital and may trigger forced selling by investment-grade-only mandates'),
    -- Latest 10-Q — MD&A + risk-factor language (FM-extracted)
    (4,'ALERT_BA_TONE','10-Q', DATE'2026-04-22', 12, 'Free cash flow remained negative in the quarter as commercial-airplane working capital continued to build; net debt increased and leverage rose against the covenant threshold'),
    (5,'ALERT_BA_COVENANT','10-Q', DATE'2026-04-22', 30, 'Delays in 737 MAX and 777X certification and delivery, and any further covenant-headroom erosion, could materially affect our liquidity and access to capital'),
    -- Most recent 10-K — expanded risk-factor / liquidity disclosure (FM-extracted)
    (6,'ALERT_BA_COVENANT','10-K', DATE'2026-01-30', 18, 'A sustained inability to generate positive free cash flow, combined with reduced covenant headroom, could constrain our access to the capital markets on acceptable terms'),
    -- Prior-quarter 10-Q — early deterioration signal (FM-extracted)
    (7,'ALERT_BA_TONE','10-Q', DATE'2025-10-29', 22, 'Management noted continued free-cash-flow consumption and described the timeline to sustained positive cash generation as uncertain'),
    -- CreditWatch 8-K (Sept) — verbatim covenant headroom anchor
    (8,'ALERT_BA_COVENANT','8-K', DATE'2025-09-05', 3, 'net debt-to-EBITDA ratio of 5.8x, against a maximum permitted leverage covenant of 6.0x; headroom has compressed to approximately 0.2x, down from 0.9x — placed on CreditWatch with negative implications')
  AS r(seq, alert_id, doc_type, filed_date, page_no, snippet)
)
SELECT
  concat('CIT_', cast(r.seq AS string)) AS citation_id,
  r.alert_id, d.doc_id, d.ticker, d.doc_type, d.filed_date, d.uc_path,
  r.page_no, d.page_count, r.snippet
FROM refs r
JOIN {{ns}}.bronze_documents d
  ON d.ticker='BA' AND d.doc_type=r.doc_type AND d.filed_date=r.filed_date;

ALTER TABLE {{ns}}.alert_citations ALTER COLUMN doc_id COMMENT 'FK to bronze_documents.doc_id (resolvable).';
ALTER TABLE {{ns}}.alert_citations ALTER COLUMN page_no COMMENT 'Cited page; always <= page_count.';
