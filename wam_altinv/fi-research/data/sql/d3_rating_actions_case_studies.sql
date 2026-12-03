-- ============================================================================
-- D3 · bronze_rating_actions + bronze_case_studies — hand-placed credit events.
-- Boeing arc: door-plug outlook cut (2024-Q1), CreditWatch negative (2025-Q3),
-- and the IG->HY DOWNGRADE on DEMO_AS_OF ({{demo_as_of}}) = the fresh escalation
-- that trips Screen 2's IG-only mandate breach. MSFT = affirmations (control).
-- ============================================================================

CREATE OR REPLACE TABLE {{ns}}.bronze_rating_actions
COMMENT 'Rating-agency actions (synthetic, story-engineered). BA crosses IG->HY on DEMO_AS_OF; MSFT affirmed AAA throughout (control).'
AS
SELECT * FROM VALUES
  -- ticker, action_date, agency, action_type, prior_rating, new_rating, prior_outlook, new_outlook, is_ig_to_hy, rationale
  ('BA', DATE'2024-01-08','S&P','OUTLOOK_CHANGE','BBB-','BBB-','Stable','Negative',false,
     'Alaska Airlines 737 MAX 9 door-plug blowout and subsequent FAA grounding raise quality/production and cash-flow concerns; rating affirmed, outlook to negative.'),
  ('BA', DATE'2025-09-05','S&P','WATCH_NEGATIVE','BBB-','BBB-','Negative','Negative',false,
     'Escalating production, delivery and free-cash-flow pressure; placed on CreditWatch negative pending review of leverage trajectory.'),
  ('BA', DATE'{{demo_as_of}}','S&P','DOWNGRADE','BBB-','BB+','Negative','Negative',true,
     'Downgrade to BB+ (sub-investment-grade / fallen angel): sustained negative FCF, covenant headroom erosion and weakened liquidity. Crosses IG->HY.'),
  ('MSFT',DATE'2024-06-03','S&P','AFFIRM','AAA','AAA','Stable','Stable',false,'AAA affirmed; exceptional cash generation and balance-sheet strength.'),
  ('MSFT',DATE'2025-06-02','S&P','AFFIRM','AAA','AAA','Stable','Stable',false,'AAA affirmed; outlook stable.'),
  -- a little realism filler across the book
  ('INTC',DATE'2024-09-16','S&P','DOWNGRADE','BBB+','BBB','Negative','Negative',false,'Foundry losses and elevated capex pressure credit metrics.'),
  ('T',   DATE'2024-04-22','S&P','OUTLOOK_CHANGE','BBB','BBB','Stable','Positive',false,'Debt reduction ahead of plan; outlook to positive.'),
  ('FDX', DATE'2025-02-11','S&P','AFFIRM','BBB','BBB','Stable','Stable',false,'Rating affirmed; cost program on track.'),
  ('GE',  DATE'2024-11-04','S&P','UPGRADE','BBB','BBB+','Positive','Stable',false,'GE Aerospace standalone profile strengthens post-separation.')
AS r(ticker, action_date, agency, action_type, prior_rating, new_rating, prior_outlook, new_outlook, is_ig_to_hy, rationale);

ALTER TABLE {{ns}}.bronze_rating_actions ALTER COLUMN ticker COMMENT 'Issuer ticker — FK to dim_issuer.';
ALTER TABLE {{ns}}.bronze_rating_actions ALTER COLUMN is_ig_to_hy COMMENT 'TRUE when the action crosses investment-grade -> high-yield (fallen angel). BA on {{demo_as_of}}.';

CREATE OR REPLACE TABLE {{ns}}.bronze_case_studies
COMMENT 'Registry of the engineered happy-path credit arcs (and the MSFT control), with spread-move magnitudes and windows. Drives the Screen-3 alert backtest and Screen-1 narrative.'
AS
SELECT * FROM VALUES
  ('BA_DOOR_PLUG_2024Q1','BA','Boeing door-plug / FAA grounding','door_plug',
     DATE'2024-01-05',DATE'2024-02-29', 42.0, true,
     'Alaska Airlines door-plug blowout -> FAA grounding. OAS +~42bps across the window; outlook cut to negative.'),
  ('BA_FALLEN_ANGEL_2025Q3','BA','Boeing fallen-angel pressure','fallen_angel',
     DATE'2025-09-01',DATE'2025-10-31', 110.0, true,
     'Escalating credit deterioration; OAS +~110bps across the window; placed on CreditWatch negative (still BBB-).'),
  ('BA_FRESH_ESCALATION_2026','BA','Boeing IG->HY downgrade (demo day)','fresh_escalation',
     DATE'2026-05-27',DATE'{{demo_as_of}}', 29.0, true,
     'Fresh 8-K / downgrade to BB+ on DEMO_AS_OF. Final-week spread jump; trips the IG-only mandate breach in Screen 2.'),
  ('MSFT_CONTROL','MSFT','Microsoft stable control','control',
     NULL,NULL, 0.0, false,
     'No credit events; AAA affirmed throughout. Near-flat OAS — the control name (zero alerts).')
AS c(case_id, ticker, case_name, event_type, start_date, peak_date, spread_move_bps, is_happy_path, description);

ALTER TABLE {{ns}}.bronze_case_studies ALTER COLUMN case_id COMMENT 'Case study id — PK.';
ALTER TABLE {{ns}}.bronze_case_studies ALTER COLUMN spread_move_bps COMMENT 'Engineered OAS move across the window (bps).';
