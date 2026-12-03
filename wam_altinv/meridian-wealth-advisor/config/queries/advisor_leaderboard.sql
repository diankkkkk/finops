SELECT rank, advisor, productivity, opps_created, wallet_growth, pipeline_weighted, nba_completed
FROM {{SCHEMA_FQN}}.gold_app_advisor_leaderboard
ORDER BY rank
