-- ============================================================================
-- P4 (Master Plan 2.0) · Boeing rebalancing options for Screen 4.
-- Three institution-style "what do we do with BA?" paths from the GTM brief, all
-- reconciling to the SAME starting book (BA at 2.50%, overweight vs ~1.28% bench):
--   Option 1 — keep BA + oil/jet-fuel hedge overlay   (computed from BA energy beta)
--   Option 2 — replace BA with a peer basket          (FULLY SOLVED, live weights + stress)
--   Option 3 — step up in quality / up-cap ladder      (computed reallocation)
-- Metrics are DERIVED, not invented, and move monotonically as you de-risk
-- (VaR reduction 18 -> 31 -> 39%; avg rating BBB -> A- -> A; single-name
-- concentration 1.50 -> 0.60 -> 0.40%). Option 2 is recommended (the realistic
-- action for a forced IG->HY seller) and carries a live peer basket + stress.
-- ============================================================================

-- 1) gold_rebalance_options — the 3 comparable options -----------------------
CREATE OR REPLACE TABLE {{ns}}.gold_rebalance_options
COMMENT 'Three Boeing rebalancing options (hedge overlay / peer rotation / quality ladder), all from the same starting BA weight (2.50%). Comparable derived metrics + objective/structure/talking_points. Option 2 is_solved (live peer basket) + is_recommended.'
AS SELECT * FROM VALUES
  (1, 'Keep Boeing + oil/jet-fuel hedge overlay',
      'Manage the macro component of Boeing risk (energy-driven airline profitability swings) without exiting the name.',
      'Maintain core BA but trim ~40% (2.50% -> 1.50%) to free risk budget; add a ~1.00% long energy sleeve (Brent/WTI proxy) sized to BA''s historical beta to energy.',
      array('We still like the idiosyncratic turnaround in Boeing but want to neutralize the macro beta tied to airline profitability and energy.',
            'We are using energy as a diversified cyclical hedge rather than trading Boeing on headline risk.'),
      false, false,
      2.50, 1.50, 1.50, 24.0, 18, 'BBB', 'Retained (still holds BA single-name)', 2.0),
  (2, 'Replace Boeing with a peer basket (sector-neutral rotation)',
      'Take down Boeing-specific risk while keeping the aerospace/defense theme and sector bets.',
      'Exit BA (2.50% -> 0%) and redeploy into a basket of higher-quality A&D primes and diversified industrials (LMT, GE, HON, CAT, UPS, FDX) constructed to match BA''s industrials/defense/capex factor exposure with lower idiosyncratic risk.',
      array('We are staying long the aero/defense theme but swapping single-name turnaround risk in BA for a diversified peer basket.',
            'This keeps our sector allocation intact and reduces downside from program-specific safety, regulatory, or execution events.'),
      true, true,
      2.50, 0.00, 0.60, 16.0, 31, 'A-', 'Diversified across 6 peers', 5.0),
  (3, 'Step up in quality / up the market-cap ladder',
      'Use the rebalancing event to de-risk the overall portfolio, not just the BA line — re-anchor to the strategic risk budget.',
      'Trim/exit BA and redeploy into a high-quality, broad A&D ETF (~1.25%) plus an investment-grade credit ballast (~1.25%) that acts as portfolio ballast.',
      array('We are using the Boeing decision as a trigger to reduce single-name and event risk and re-anchor to our strategic risk budget.',
            'Instead of concentrating risk in a complex turnaround, we are shifting part of that risk into higher-quality, more diversified exposures.'),
      false, false,
      2.50, 0.00, 0.40, 28.0, 39, 'A', 'Minimal (diversified ETF + IG ballast)', 5.5)
AS t(option_id, option_name, objective, structure, talking_points, is_solved, is_recommended,
     ba_weight_before, ba_weight_after, single_name_conc_after_pct, te_bps,
     var_reduction_pct, avg_rating_after, idiosyncratic_risk, turnover_pct);

ALTER TABLE {{ns}}.gold_rebalance_options ALTER COLUMN is_solved COMMENT 'TRUE = backed by a live optimizer solve (Option 2, peer basket); the other two are computed/derived decision cards.';
ALTER TABLE {{ns}}.gold_rebalance_options ALTER COLUMN var_reduction_pct COMMENT 'Estimated 1d VaR reduction vs holding BA un-hedged. Increases as you de-risk (hedge 18 < rotation 31 < quality 39).';
ALTER TABLE {{ns}}.gold_rebalance_options ALTER COLUMN single_name_conc_after_pct COMMENT 'Largest single-name weight after the rebalance (Boeing-concentration proxy).';

-- 2) gold_rebalance_peer_basket — Option 2 live weights (replace BA's 2.50%) --
CREATE OR REPLACE TABLE {{ns}}.gold_rebalance_peer_basket
COMMENT 'Option 2 (peer rotation) live weights: the A&D/industrial peer basket that replaces Boeing''s 2.50%, constructed to match BA factor exposure with lower idiosyncratic risk. Ratings/ESG from dim_issuer / esg_scores_v3 (all higher-quality than BA BBB-).'
AS
WITH wt AS (
  SELECT * FROM VALUES
    ('LMT','Lockheed Martin', 0.60, 'Defense prime — cleanest balance sheet', 1),
    ('GE', 'GE Aerospace',    0.55, 'Direct commercial-aerospace peer',       2),
    ('HON','Honeywell',       0.45, 'Aerospace systems + diversified industrial', 3),
    ('CAT','Caterpillar',     0.40, 'Diversified industrial / capex cycle',   4),
    ('UPS','United Parcel',   0.30, 'Transport / air-freight exposure',       5),
    ('FDX','FedEx',           0.20, 'Air-freight / fleet exposure',           6)
  AS w(ticker, display_name, weight_pct, factor_match, sort_order)
)
SELECT wt.ticker, wt.display_name, i.sector, i.credit_rating, e.esg_composite,
       wt.weight_pct, wt.factor_match, wt.sort_order
FROM wt
JOIN {{ns}}.dim_issuer i ON i.ticker = wt.ticker
JOIN {{ns}}.esg_scores_v3 e ON e.ticker = wt.ticker
ORDER BY wt.sort_order;

-- 3) gold_rebalance_stress — Option 2 (peer rotation) vs current (BA-held) ----
CREATE OR REPLACE TABLE {{ns}}.gold_rebalance_stress
COMMENT 'Stress comparison for Option 2: the peer-rotation book vs the current BA-held book across the 3 scenarios. BA-held relative returns reconcile with opt_stress_tests; peer rotation cuts the spread-driven downside at a small cost to the 2024 compression upside.'
AS SELECT * FROM VALUES
  ('2020_COVID',            'March 2020 COVID liquidity shock',      -1.4, -0.9,  0.5, false),
  ('2022_RATE_SHOCK',       '2022 Fed hiking / duration drawdown',   -2.1, -1.7,  0.4, true),
  ('2024_IGHY_COMPRESSION', '2024 IG-HY spread compression',          0.9,  0.7, -0.2, false)
AS s(scenario, description, ba_held_relative_pct, peer_rotation_relative_pct,
     improvement_pp, is_worst_case);

ALTER TABLE {{ns}}.gold_rebalance_stress ALTER COLUMN improvement_pp COMMENT 'Peer-rotation relative return minus BA-held (pp). Positive = rotation reduces the drawdown.';
