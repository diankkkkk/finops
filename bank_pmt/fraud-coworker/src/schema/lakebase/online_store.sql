-- Lakebase online store (FR-10), database fraud_online on branch production.
-- Card features are batch-seeded at gate 1 (feature_source = 'batch_seed'); F4 RTM will write
-- 'rtm' rows through src/features/online_writer.py once the Confluent keys exist.
CREATE SCHEMA IF NOT EXISTS features;
CREATE SCHEMA IF NOT EXISTS routing;

CREATE TABLE IF NOT EXISTS features.card_features (
    pan_record_id BIGINT PRIMARY KEY,
    txn_count_10m INTEGER NOT NULL,
    txn_count_1h INTEGER NOT NULL,
    txn_count_24h INTEGER NOT NULL,
    amount_sum_24h DOUBLE PRECISION NOT NULL,
    distinct_mcc_24h INTEGER NOT NULL,
    xb_travel_count_30d INTEGER NOT NULL,
    avg_amount_30d DOUBLE PRECISION NOT NULL,
    seconds_since_last_txn DOUBLE PRECISION NOT NULL,
    new_device_7d INTEGER NOT NULL,
    tz_offset_h INTEGER NOT NULL,
    last_txn_ts TIMESTAMPTZ,
    device_first_seen_ts TIMESTAMPTZ,
    feature_ts TIMESTAMPTZ NOT NULL,
    feature_source TEXT NOT NULL CHECK (feature_source IN ('batch_seed', 'rtm'))
);
-- Gate 2 (Genie P2): added in place, so the table and its SELECT grant to the scoring SP survive.
ALTER TABLE features.card_features ADD COLUMN IF NOT EXISTS device_first_seen_ts TIMESTAMPTZ;
COMMENT ON COLUMN features.card_features.device_first_seen_ts IS
    'First authorization on this card from the device of its latest authorization (NULL: no device). The endpoint derives new_device_7d from it at request time.';
COMMENT ON TABLE features.card_features IS
    'Card-level model features (src/features/definitions.py CARD_STATE) as of feature_ts. batch_seed rows are a snapshot of history, not real-time.';

CREATE TABLE IF NOT EXISTS features.vendor_signals (
    cardholder_account_id BIGINT PRIMARY KEY,
    tenure_days INTEGER NOT NULL,
    account_tier_ord INTEGER NOT NULL,
    plaid_signal DOUBLE PRECISION NOT NULL,
    plaid_link_age_days INTEGER NOT NULL,
    ews_signal DOUBLE PRECISION NOT NULL,
    ews_account_age_days INTEGER NOT NULL,
    signal_ts TIMESTAMPTZ NOT NULL
);
COMMENT ON TABLE features.vendor_signals IS
    'Per-account inputs as of signal_ts. plaid_signal and ews_signal are SIMULATED, not vendor output.';

CREATE TABLE IF NOT EXISTS routing.segment_routing_active (
    segment_code TEXT PRIMARY KEY,
    deciding_source TEXT NOT NULL,
    decline_threshold DOUBLE PRECISION NOT NULL,
    review_threshold DOUBLE PRECISION NOT NULL,
    static_rules JSONB NOT NULL,
    fraud_rule_id BIGINT NOT NULL,
    rule_version_id BIGINT NOT NULL,
    version_number TEXT NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL
);
COMMENT ON TABLE routing.segment_routing_active IS
    'Active routing row per segment (fraud.rule_version). Gate 1 seeds version 1 only.';
