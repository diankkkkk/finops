-- Scene 2 — Payment Network: Lakebase serving schema.
-- The RTM pipeline upserts payments_live; the subject seed fills the reference tables and the
-- is_subject rows. The app derives EVERY on-screen value from these tables (no hardcoded data).
-- Database: afc_demo.

CREATE TABLE IF NOT EXISTS payments_live (
    payment_id            TEXT PRIMARY KEY,
    customer_id           TEXT,
    account_id            TEXT,          -- the subject's PERS-8841/BUS-2207/NPO-0417; NULL for book rows
    book                  TEXT,          -- Consumer Bank | Business Bank | Institutional
    rail                  TEXT,
    message_standard      TEXT,
    amount                NUMERIC(18,2),
    currency              TEXT,
    party_type            TEXT,          -- B2B | C2B | C2C (correlated to rail; drives filter consistency)
    debtor_name           TEXT,
    debtor_agent_name     TEXT,
    debtor_agent_bic      TEXT,
    debtor_routing_aba    TEXT,
    debtor_account        TEXT,
    origin_state          TEXT,
    creditor_name         TEXT,
    creditor_agent_name   TEXT,
    creditor_agent_bic    TEXT,
    creditor_routing_aba  TEXT,
    creditor_account      TEXT,
    dest_state            TEXT,
    end_to_end_id         TEXT,
    ach_sec_code          TEXT,
    fedwire_imad          TEXT,
    remittance_info       TEXT,
    event_ts              TIMESTAMPTZ,
    high_value_score      NUMERIC(5,4),
    low_value_score       NUMERIC(5,4),
    aml_score             NUMERIC(5,4),
    fraud_score           NUMERIC(5,4),
    sanctions_score       NUMERIC(5,4),
    screening_status      TEXT,
    verdict               TEXT,
    is_subject            BOOLEAN,
    screened_at           TIMESTAMPTZ
);
-- additive for an existing table
ALTER TABLE payments_live ADD COLUMN IF NOT EXISTS account_id TEXT;
ALTER TABLE payments_live ADD COLUMN IF NOT EXISTS book TEXT;
ALTER TABLE payments_live ADD COLUMN IF NOT EXISTS party_type TEXT;

CREATE INDEX IF NOT EXISTS payments_live_screened_idx ON payments_live (screened_at DESC);
CREATE INDEX IF NOT EXISTS payments_live_origin_idx   ON payments_live (origin_state);
CREATE INDEX IF NOT EXISTS payments_live_subject_idx  ON payments_live (is_subject) WHERE is_subject;

-- Subject profile: one row, drives the ribbon + the geographic side panel.
CREATE TABLE IF NOT EXISTS subject_profile (
    customer_id    TEXT PRIMARY KEY,
    name           TEXT,
    home_state     TEXT,
    home_msa       TEXT,
    designation    TEXT,          -- e.g. Southwest Border HIFCA
    residual       NUMERIC(4,2),
    band           TEXT,
    business_day   INT,
    cross_border   TEXT
);

-- Subject accounts: three books, three rulebooks — drives the intra-bank panel (joined to counts).
CREATE TABLE IF NOT EXISTS subject_accounts (
    account_id     TEXT PRIMARY KEY,
    customer_id    TEXT,
    book           TEXT,
    channel        TEXT,
    rails          TEXT,
    branch         TEXT,
    monitoring     TEXT,
    accent         TEXT
);

-- Screening thresholds per dimension — reference config, drives the "top vs threshold" table.
CREATE TABLE IF NOT EXISTS screening_thresholds (
    dimension      TEXT PRIMARY KEY,   -- high_value|low_value|aml|fraud|sanctions
    label          TEXT,
    threshold      NUMERIC(5,4),
    sort_order     INT
);

-- Real DB-side insert time (Postgres sets it at actual insert; the RTM sink's screened_at is
-- Spark's current_timestamp() which is constant across a long-running batch, so it can't order
-- the live list). Used for ordering + all "recent window" queries.
ALTER TABLE payments_live ADD COLUMN IF NOT EXISTS pg_inserted_at TIMESTAMPTZ;
ALTER TABLE payments_live ALTER COLUMN pg_inserted_at SET DEFAULT clock_timestamp();
CREATE INDEX IF NOT EXISTS payments_live_pgins_idx ON payments_live (pg_inserted_at DESC);
