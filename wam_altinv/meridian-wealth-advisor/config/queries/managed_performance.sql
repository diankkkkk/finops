-- @param household_id STRING
-- light YTD/QTD performance strip for the Managed Assets drill-down (seeded 2026-07-24)
SELECT household_id, ytd_return, qtd_return, benchmark_ytd, as_of
FROM {{SCHEMA_FQN}}.gold_app_managed_performance
WHERE household_id = :household_id
