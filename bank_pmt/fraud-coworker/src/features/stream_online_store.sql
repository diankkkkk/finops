-- F4 online store change (prd_f4.md Data model): features.card_features gains ingested_ts, the
-- Lakebase server clock at the moment a row is written. Idempotent; run after online_store.sql.
--
-- The native postgresql sink upserts only the columns the stream sends, so the server stamps
-- ingested_ts in a row trigger. clock_timestamp(), not now(): now() is the transaction start,
-- and one sink transaction holds up to batchsize rows, so now() would understate T6.
-- The trigger also fires for the batch seed's COPY, so every row carries ingested_ts.
ALTER TABLE features.card_features ADD COLUMN IF NOT EXISTS ingested_ts TIMESTAMPTZ;

CREATE OR REPLACE FUNCTION features.stamp_ingested_ts() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    NEW.ingested_ts := clock_timestamp();
    RETURN NEW;
END
$$;

DROP TRIGGER IF EXISTS card_features_ingested_ts ON features.card_features;
CREATE TRIGGER card_features_ingested_ts BEFORE INSERT OR UPDATE ON features.card_features
    FOR EACH ROW EXECUTE FUNCTION features.stamp_ingested_ts();

UPDATE features.card_features SET ingested_ts = clock_timestamp() WHERE ingested_ts IS NULL;
ALTER TABLE features.card_features ALTER COLUMN ingested_ts SET NOT NULL;

-- Hot-key upserts leave a dead tuple per write; vacuum without waiting for 20% of the table.
ALTER TABLE features.card_features SET (
    autovacuum_vacuum_scale_factor = 0,
    autovacuum_vacuum_threshold = 2000,
    autovacuum_vacuum_cost_delay = 0
);

COMMENT ON COLUMN features.card_features.ingested_ts IS
    'Lakebase server clock (clock_timestamp) when the row was written; T6 measures ingested_ts minus the event time.';
