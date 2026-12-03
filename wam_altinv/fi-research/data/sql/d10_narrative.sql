-- ============================================================================
-- D10 (part 2) · app_morning_briefings + escalation_memos + app_client_communications
-- The human-readable surfaces. Briefing LEADS with Boeing, dated DEMO_AS_OF.
-- Escalation memo names BA, the breached IG-only constraint, and a concrete
-- trim/reallocate action, with lineage to gold_strategy_drift. Client comm is
-- drafted for the compliance maker-checker view.
-- ============================================================================

CREATE OR REPLACE TABLE {{ns}}.app_morning_briefings
COMMENT 'Morning briefing sections for Screen 1, dated DEMO_AS_OF. Section 1 leads with Boeing (the top-ranked credit).'
AS SELECT * FROM VALUES
  ('BRIEF_{{demo_as_of}}', TIMESTAMP'{{demo_as_of}} 06:30:00', 1, 'Top Credit Alert — Boeing (BA)', 'BA',
     '**Boeing (BA) is the #1 credit this morning.** Overnight the agency cut BA BBB-→BB+ (fallen angel). Spread +110bps across the deterioration window, covenant headroom now negative (6.1x vs 6.0x), management tone decisively negative. Portfolio exposure flagged below.'),
  ('BRIEF_{{demo_as_of}}', TIMESTAMP'{{demo_as_of}} 06:30:00', 2, 'Portfolio Impact — Active Duration IG', 'BA',
     'BA fallen-angel breaches the **IG-only mandate** in Active Duration IG: 2.6% / $109.4M sub-IG across 3 lots. RAG → RED at 11:47. See escalation memo ESC_BA_{{demo_as_of}}.'),
  ('BRIEF_{{demo_as_of}}', TIMESTAMP'{{demo_as_of}} 06:30:00', 3, 'Other Credit Events', NULL,
     'No other IG names crossed thresholds. MSFT and the broader watchlist stable. Intel remains on watch (historical).'),
  ('BRIEF_{{demo_as_of}}', TIMESTAMP'{{demo_as_of}} 06:30:00', 4, 'Earnings & Tone Highlights', 'BA',
     'FM tone extraction: BA decisively negative across the last two filings; rest of book neutral-to-positive.'),
  ('BRIEF_{{demo_as_of}}', TIMESTAMP'{{demo_as_of}} 06:30:00', 5, 'AI Signal Summary', 'BA',
     'AltSig watchlist ranks BA #1 on conviction; the alert fired 53 days ahead of the spread peak (90% of the move captured).'),
  ('BRIEF_{{demo_as_of}}', TIMESTAMP'{{demo_as_of}} 06:30:00', 6, 'Recommended Actions', 'BA',
     'Trim/reallocate BA to restore IG-only compliance; review Active Duration IG tracking error (74bps > 60 cap).')
AS b(briefing_id, generated_at, section_order, section_title, lead_ticker, body_md);

ALTER TABLE {{ns}}.app_morning_briefings ALTER COLUMN section_order COMMENT 'Section ordering; section 1 is the lead (Boeing).';
ALTER TABLE {{ns}}.app_morning_briefings ALTER COLUMN lead_ticker COMMENT 'Primary issuer for the section (BA for the Boeing-led sections).';

CREATE OR REPLACE TABLE {{ns}}.escalation_memos
COMMENT 'Pre-drafted escalation memos for Screen 2. The BA memo names the breached IG-only constraint, a concrete trim/reallocate action, and lineage to gold_strategy_drift.'
AS SELECT * FROM VALUES
  ('ESC_BA_{{demo_as_of}}', 'BA', 'STRAT_ACTDUR',
     'Escalation: Boeing fallen-angel — IG-only mandate breach (Active Duration IG)',
     array('PM — Active Duration IG','Head of Credit Research','Compliance'),
     'IG_ONLY',
     'Trim/reallocate Boeing: reduce the 2.6% sub-IG BA position (3 lots, $109.4M) to 0% to restore IG-only compliance; reinvest in IG names within the duration band.',
     'CRITICAL', 'DRIFT_ACTDUR_IGONLY', TIMESTAMP'{{demo_as_of}} 11:50:00',
     '**Subject:** Boeing (BA) fallen-angel — IG-only mandate breach.\n\n**What happened:** BA downgraded BBB-→BB+ on {{demo_as_of}}, taking 2.6% of Active Duration IG ($109.4M across 3 lots) sub-investment-grade. This breaches the IG-only mandate (constraint IG_ONLY) as of 11:47.\n\n**Recommended action:** Trim/reallocate BA to 0% sub-IG; reinvest within the IG universe and duration band (+/-0.30y).\n\n**Lineage:** gold_strategy_drift / DRIFT_ACTDUR_IGONLY; alerts ALERT_BA_DOWNGRADE, ALERT_BA_BREACH.')
AS e(memo_id, ticker, strategy_id, subject, recipients, breached_constraint, recommended_action, severity, lineage_ref, drafted_ts, body_md);

ALTER TABLE {{ns}}.escalation_memos ALTER COLUMN breached_constraint COMMENT 'Constraint type breached (IG_ONLY).';
ALTER TABLE {{ns}}.escalation_memos ALTER COLUMN lineage_ref COMMENT 'FK to gold_strategy_drift.drift_id for the breach evidence.';

CREATE OR REPLACE TABLE {{ns}}.app_client_communications
COMMENT 'AI-drafted client communications referencing the BA action, for the compliance maker-checker (approval) view on Screen 2.'
AS SELECT * FROM VALUES
  ('COMM_BA_{{demo_as_of}}', 'Active Duration IG — institutional mandate',
     'Portfolio update: reduction of Boeing exposure',
     'We are writing to notify you of an action in your Active Duration IG mandate. Following Boeing''s downgrade to sub-investment-grade, we are trimming the position to maintain your investment-grade-only guideline. The reallocation preserves the portfolio''s duration and tracking-error profile.',
     'Trim/reallocate BA to restore IG-only compliance', 'PENDING_APPROVAL',
     'Portfolio Manager', 'Compliance Officer', TIMESTAMP'{{demo_as_of}} 12:05:00')
AS c(comm_id, client_account, subject, body_md, references_action, status, maker, checker, drafted_ts);

ALTER TABLE {{ns}}.app_client_communications ALTER COLUMN status COMMENT 'Maker-checker status (DRAFT / PENDING_APPROVAL / APPROVED).';
