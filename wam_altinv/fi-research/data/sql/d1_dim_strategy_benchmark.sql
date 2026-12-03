-- ============================================================================
-- D1 · dim_benchmark + dim_strategy
-- 5 FI strategies (locked: Active Duration, Indexing, Target Date, ESG Overlay,
-- Private Credit), each mapped to a benchmark. Exactly ONE strategy holds
-- Boeing (holds_boeing=TRUE) and carries the IG-only mandate that BA's
-- fallen-angel downgrade later breaches (Screen 2). Idempotent.
-- ============================================================================

CREATE OR REPLACE TABLE {{ns}}.dim_benchmark
COMMENT 'Benchmark reference set for the FI strategy book, with duration/spread targets.'
AS
SELECT * FROM VALUES
  ('BENCH_AGG','Bloomberg US Aggregate Bond Index','Broad IG', 6.10, 38.0),
  ('BENCH_IGC','Bloomberg US IG Corporate Index','IG Credit', 6.80, 95.0),
  ('BENCH_TD', 'Custom 2030 Target-Date Glidepath','Target Date', 5.40, 70.0),
  ('BENCH_ESG','Bloomberg MSCI US IG ESG Index','ESG IG', 6.60, 88.0),
  ('BENCH_PC', 'Morningstar LSTA US Leveraged Loan Index','Private Credit/HY', 2.30, 480.0)
AS b(benchmark_id, benchmark_name, benchmark_type, duration_target_yrs, oas_target_bps);

ALTER TABLE {{ns}}.dim_benchmark ALTER COLUMN benchmark_id COMMENT 'Benchmark id — PK, referenced by dim_strategy.benchmark_id.';
ALTER TABLE {{ns}}.dim_benchmark ALTER COLUMN duration_target_yrs COMMENT 'Benchmark effective duration target (years).';
ALTER TABLE {{ns}}.dim_benchmark ALTER COLUMN oas_target_bps COMMENT 'Benchmark option-adjusted spread target (bps).';

CREATE OR REPLACE TABLE {{ns}}.dim_strategy
COMMENT 'The 5 FI strategies/mandates monitored on Screen 2. Exactly one (Active Duration IG) holds Boeing and carries the IG-only mandate that BA breaches.'
AS
SELECT * FROM VALUES
  ('STRAT_ACTDUR','Active Duration IG','Active Duration','BENCH_IGC', 4250.0,
     'Active IG corporate credit with duration tilts vs Bloomberg US IG Corp. IG-ONLY mandate (no sub-IG holdings).', true),
  ('STRAT_INDEX','Core Aggregate Index','Indexing','BENCH_AGG', 6100.0,
     'Low-tracking-error replication of the Bloomberg US Aggregate.', false),
  ('STRAT_TGTDATE','2030 Target Date','Target Date','BENCH_TD', 2300.0,
     'Glidepath de-risking toward 2030; blended IG duration profile.', false),
  ('STRAT_ESG','ESG Overlay IG','ESG Overlay','BENCH_ESG', 1875.0,
     'IG credit with MSCI ESG screens and carbon-intensity caps.', false),
  ('STRAT_PC','Private Credit Income','Private Credit','BENCH_PC', 1420.0,
     'BDC / direct-lending income sleeve benchmarked to leveraged loans.', false)
AS s(strategy_id, strategy_name, strategy_type, benchmark_id, aum_musd, mandate_summary, holds_boeing);

ALTER TABLE {{ns}}.dim_strategy ALTER COLUMN strategy_id COMMENT 'Strategy id — PK.';
ALTER TABLE {{ns}}.dim_strategy ALTER COLUMN benchmark_id COMMENT 'FK to dim_benchmark.';
ALTER TABLE {{ns}}.dim_strategy ALTER COLUMN aum_musd COMMENT 'Assets under management (USD millions).';
ALTER TABLE {{ns}}.dim_strategy ALTER COLUMN holds_boeing COMMENT 'TRUE for the single strategy holding Boeing; its IG-only mandate is breached by BA fallen-angel (Screen 2).';
