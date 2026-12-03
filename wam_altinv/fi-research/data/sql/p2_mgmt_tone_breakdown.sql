-- ============================================================================
-- P2 (Master Plan 2.0) · gold_mgmt_tone_breakdown — the "Management Tone —
-- Earnings Call" panel for Screen 1, mirroring the Goldman/FSK pattern, recast
-- for Boeing. Doc-type tabs (Earnings Call / 10-K / 10-Q / 8-K); the Earnings
-- Call tab breaks tone into Prepared Remarks / Q&A / Overall (sentiment split +
-- narrative); the filing tabs show a single document-tone summary.
--
-- PROVENANCE (Realism Bar §3c / Liveness ledger §3b): the underlying management-
-- tone DIRECTION is REAL — silver_extracted_sentiment scores BA's docs via
-- ai_query (sonnet) and they are negative / deteriorating. The pos/neutral/neg
-- SPLITS and the section narratives here are an engineered presentation over
-- those real scores (a call transcript isn't in the corpus). MSFT = neutral
-- control. delta vs the prior comparable period.
-- ============================================================================

CREATE OR REPLACE TABLE {{ns}}.gold_mgmt_tone_breakdown
COMMENT 'Screen 1 Management-Tone panel: per issuer × doc_type × section sentiment split (pos/neutral/neg) + narrative + deteriorating/stable delta. Tone direction anchored to silver_extracted_sentiment (real ai_query); splits/narratives are an engineered presentation. BA deteriorating; MSFT neutral control.'
AS
SELECT * FROM VALUES
  -- ── BA · EARNINGS CALL (hero) ──────────────────────────────────────────────
  ('BA','EARNINGS_CALL',1,'PREPARED_REMARKS',2,'Prepared Remarks',38,37,25,'Neutral','Deteriorating',
   'Management tone shifted meaningfully more negative vs the prior call — explicit acknowledgment of covenant-headroom pressure, sustained free-cash-flow burn, and 737 delivery slippage.',
   'Management opens by leaning on the record order backlog and a forward ramp to 42/month as the recovery path, lifting the prepared-remarks tone, but the optimism is heavily hedged against the FAA-imposed 38/month production cap, slower-than-planned 737 MAX deliveries, continued free-cash-flow burn, and rising leverage against a tightening covenant.',
   '2026Q1'),
  ('BA','EARNINGS_CALL',2,'QA',3,'Q&A',16,40,44,'Negative','Deteriorating',
   'Management tone shifted meaningfully more negative vs the prior call — explicit acknowledgment of covenant-headroom pressure, sustained free-cash-flow burn, and 737 delivery slippage.',
   'In Q&A management relies on hedging language ("working through it", "no firm timeline", "case by case") on 777X certification, the 737-7/-10 timeline, and supply-chain stabilization, and declines to commit to when free cash flow turns positive or deliveries normalize — the most negative segment of the call, with the constructive backlog framing falling away under analyst pressure.',
   '2026Q1'),
  ('BA','EARNINGS_CALL',3,'OVERALL',4,'Overall',28,39,33,'Neutral','Deteriorating',
   'Management tone shifted meaningfully more negative vs the prior call — explicit acknowledgment of covenant-headroom pressure, sustained free-cash-flow burn, and 737 delivery slippage.',
   'The call is weighed down by significant negative signals — a widening cash-flow deficit, leverage crossing the covenant threshold, and another quarter of delivery misses — partially offset by a record backlog and constructive long-term demand framing, but the preponderance of downward revisions and defensive acknowledgments prevents a positive-leaning tone distribution.',
   '2026Q1'),
  -- ── BA · 8-K (downgrade & covenant trip) — sections that the filing actually discloses ──
  ('BA','8-K',2,'RATING_ACTION',2,'Rating Action',4,15,81,'Negative','Deteriorating',
   'Most negative document in the trailing window — a materially distressed tone.',
   'The rating-action disclosure is the most negative passage of any Boeing filing this cycle: an explicit IG→HY downgrade to BB+ ("fallen angel"), framed around sustained negative free cash flow and weakened liquidity, with essentially no offsetting language.',
   '2026Q2'),
  ('BA','8-K',2,'COVENANT_LIQUIDITY',3,'Covenant & Liquidity',12,29,59,'Negative','Deteriorating',
   'Most negative document in the trailing window — a materially distressed tone.',
   'The covenant-and-liquidity section reports net debt/EBITDA of 6.1x against a 6.0x maximum — an outright breach pending a lender waiver — and acknowledges reduced financial flexibility, keeping the tone sharply negative.',
   '2026Q2'),
  ('BA','8-K',2,'REMEDIATION',4,'Remediation & Lender Talks',26,40,34,'Neutral','Deteriorating',
   'Most negative document in the trailing window — a materially distressed tone.',
   'The remediation paragraph is the least-negative part of the 8-K: it describes active lender-waiver discussions, available liquidity to meet near-term obligations, and management''s cost actions — procedural and forward-leaning even as the surrounding disclosure stays distressed.',
   '2026Q2'),
  ('BA','8-K',2,'OVERALL',5,'Overall',12,33,55,'Negative','Deteriorating',
   'Most negative document in the trailing window — a materially distressed tone.',
   'The latest 8-K carries the most negative tone of any Boeing filing this cycle: it discloses a rating action and covenant pressure, with the credit narrative dominated by leverage, cash burn, and delivery shortfalls and only thin offsetting framing in the remediation language.',
   '2026Q2'),
  -- ── BA · 10-Q (most recent quarter) ────────────────────────────────────────
  ('BA','10-Q',3,'MDA',2,'MD&A / Liquidity',27,43,30,'Neutral','Deteriorating',
   'Tone steady-to-negative; covenant z-score continues to fall.',
   'The MD&A reads roughly balanced: management documents continued free-cash-flow burn, rising leverage, and compressed covenant headroom, but offsets it with backlog, a planned production ramp, and an improving deliveries trajectory.',
   '2026Q1'),
  ('BA','10-Q',3,'RISK_FACTORS',3,'Risk Factors',14,37,49,'Negative','Deteriorating',
   'Tone steady-to-negative; covenant z-score continues to fall.',
   'The risk-factor section is the most negative in the filing: it sharpens conditional language around 737/777X certification timing, supply-chain stabilization, and liquidity, with more defensive framing than the prior quarter.',
   '2026Q1'),
  ('BA','10-Q',3,'LEGAL',4,'Legal & Contingencies',21,48,31,'Neutral','Deteriorating',
   'Tone steady-to-negative; covenant z-score continues to fall.',
   'Legal proceedings and contingencies read mostly procedural — ongoing matters and reserves disclosed without escalation — keeping this section neutral-leaning relative to the rest of the document.',
   '2026Q1'),
  ('BA','10-Q',3,'OVERALL',5,'Overall',23,42,35,'Neutral','Deteriorating',
   'Tone steady-to-negative; covenant z-score continues to fall.',
   'The most recent 10-Q reads neutral-to-negative overall: a roughly balanced MD&A and procedural legal section against a clearly negative risk-factor block, with a covenant z-score that has fallen for six consecutive quarters.',
   '2026Q1'),
  -- ── BA · 10-K (annual report) ──────────────────────────────────────────────
  ('BA','10-K',4,'BUSINESS_BACKLOG',2,'Business & Backlog',46,37,17,'Positive','Deteriorating',
   'Risk-factor section expanded materially around production and certification.',
   'The business overview is the most positive section of any Boeing filing this cycle: a record ~$0.5T order backlog, strong long-term demand framing, and a clear production-ramp narrative dominate, lifting the tone well into positive territory.',
   'FY2025'),
  ('BA','10-K',4,'RISK_FACTORS',3,'Risk Factors',13,34,53,'Negative','Deteriorating',
   'Risk-factor section expanded materially around production and certification.',
   'The risk-factor section is sharply negative and expands materially around 737/777X certification, fixed-price defense charges, and production stability, reading more negative than the prior 10-K.',
   'FY2025'),
  ('BA','10-K',4,'LIQUIDITY',4,'Liquidity & Capital',20,40,40,'Negative','Deteriorating',
   'Risk-factor section expanded materially around production and certification.',
   'Liquidity and capital-resources disclosure adds going-concern-adjacent caveats on covenant headroom and access to capital, tempering the otherwise procedural balance-sheet narrative.',
   'FY2025'),
  ('BA','10-K',4,'OVERALL',5,'Overall',26,39,35,'Neutral','Deteriorating',
   'Risk-factor section expanded materially around production and certification.',
   'Across the annual report the tone is genuinely split: a strongly positive business-and-backlog narrative against expanded, negative risk-factor and liquidity language — netting to a neutral overall that is still more negative than the prior 10-K.',
   'FY2025'),
  -- ── MSFT · neutral control (Earnings Call) ─────────────────────────────────
  ('MSFT','EARNINGS_CALL',1,'PREPARED_REMARKS',2,'Prepared Remarks',58,34,8,'Positive','Stable',
   'Tone stable and constructive vs the prior call.',
   'Management highlights double-digit cloud growth, expanding operating margins, and strong free cash flow, with measured commentary on AI capex — a confident, stable tone.',
   '2026Q1'),
  ('MSFT','EARNINGS_CALL',2,'QA',3,'Q&A',49,40,11,'Positive','Stable',
   'Tone stable and constructive vs the prior call.',
   'Q&A is direct and confident on capital allocation, margin trajectory, and AI monetization, with little hedging — a stable, positive-leaning tone.',
   '2026Q1'),
  ('MSFT','EARNINGS_CALL',3,'OVERALL',4,'Overall',54,37,9,'Positive','Stable',
   'Tone stable and constructive vs the prior call.',
   'Overall tone is positive and consistent with prior quarters: balance-sheet strength, durable margins, and a clear growth narrative dominate, providing a clean control against the Boeing deterioration.',
   '2026Q1')
AS t(ticker, doc_type, doc_order, section, section_order, section_label,
      pct_positive, pct_neutral, pct_negative, tone_label, delta_label,
      delta_summary, narrative, as_of_period);

ALTER TABLE {{ns}}.gold_mgmt_tone_breakdown ALTER COLUMN ticker COMMENT 'Issuer ticker — FK to dim_issuer.';
ALTER TABLE {{ns}}.gold_mgmt_tone_breakdown ALTER COLUMN doc_type COMMENT 'EARNINGS_CALL | 10-K | 10-Q | 8-K — the doc-type tabs in the panel.';
ALTER TABLE {{ns}}.gold_mgmt_tone_breakdown ALTER COLUMN section COMMENT 'PREPARED_REMARKS | QA | OVERALL. Filing tabs carry only OVERALL.';
ALTER TABLE {{ns}}.gold_mgmt_tone_breakdown ALTER COLUMN delta_label COMMENT 'Deteriorating | Stable | Improving — tone direction vs the prior comparable period (anchored to silver_extracted_sentiment).';
