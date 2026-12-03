-- Point-in-time replay features (gate 2, A19), database fraud_online on branch production.
-- One row per test-window authorization: the card and account state the batch features held at that
-- authorization (fraud_ml.auth_features), so a request sent again with replay_ref = authorization_id scores
-- exactly as it did in history. Written by src/features/sync_replay_features.py (TRUNCATE and COPY, the
-- table is never recreated, so the scoring SP's SELECT ON ALL TABLES IN SCHEMA features grant survives).
CREATE SCHEMA IF NOT EXISTS features;

CREATE TABLE IF NOT EXISTS features.replay_features (
    authorization_id BIGINT PRIMARY KEY,
    pan_record_id BIGINT NOT NULL,
    cardholder_account_id BIGINT NOT NULL,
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
    tenure_days INTEGER NOT NULL,
    account_tier_ord INTEGER NOT NULL,
    plaid_signal DOUBLE PRECISION NOT NULL,
    plaid_link_age_days INTEGER NOT NULL,
    ews_signal DOUBLE PRECISION NOT NULL,
    ews_account_age_days INTEGER NOT NULL,
    feature_ts TIMESTAMPTZ NOT NULL,
    feature_set_hash TEXT NOT NULL
);
COMMENT ON TABLE features.replay_features IS
    'Point-in-time features of recorded test-window authorizations, keyed by authorization_id (A19). As of each authorization, not real-time. plaid_signal and ews_signal are SIMULATED.';
