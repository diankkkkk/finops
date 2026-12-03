-- Scoring SP read grants on fraud_online (R3). The endpoint reads card features, vendor signals and the active
-- routing row; it writes nothing. ${scoring_sp} is the scoring service principal's application id (its OAuth role).
-- Re-run after any table rebuild: GRANT ... ON a table does not survive the table being dropped and recreated.
-- Applied by scripts/apply_scoring_grants.py as the project owner. One statement per line.
GRANT USAGE ON SCHEMA features TO "${scoring_sp}";
GRANT USAGE ON SCHEMA routing TO "${scoring_sp}";
GRANT SELECT ON ALL TABLES IN SCHEMA features TO "${scoring_sp}";
GRANT SELECT ON routing.segment_routing_active TO "${scoring_sp}";
