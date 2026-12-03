-- Lakebase (managed PostgreSQL) — Atlas Global Bank operational state.
-- Database: atlas_control_tower on instance cfo-treasury-tokens-db.
-- OPERATIONAL layer only ("what are we doing about it right now?") — NOT a copy of the lakehouse.

CREATE TABLE IF NOT EXISTS wallet_registry (
    wallet_id      TEXT PRIMARY KEY,
    customer_id    TEXT NOT NULL,
    wallet_address TEXT NOT NULL,
    status         TEXT NOT NULL DEFAULT 'ACTIVE',
    created_at     TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS aml_cases (
    case_id     TEXT PRIMARY KEY,
    alert_id    TEXT,
    customer_id TEXT NOT NULL,
    customer_name TEXT,
    status      TEXT NOT NULL DEFAULT 'OPEN',      -- OPEN | IN_REVIEW | ESCALATED_SAR | CLEARED
    priority    TEXT NOT NULL DEFAULT 'MEDIUM',    -- LOW | MEDIUM | HIGH | CRITICAL
    risk_score  INT,
    assigned_to TEXT,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS aml_case_notes (
    note_id    BIGSERIAL PRIMARY KEY,
    case_id    TEXT NOT NULL REFERENCES aml_cases(case_id),
    author     TEXT NOT NULL,
    note       TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS transaction_exceptions (
    exception_id   TEXT PRIMARY KEY,
    transaction_id TEXT NOT NULL,
    exception_type TEXT NOT NULL,   -- TOKEN_SETTLED_CORE_PENDING | CORE_POSTED_TOKEN_FAILED | AMOUNT_MISMATCH | DUPLICATE_PAYMENT
    amount         DOUBLE PRECISION,
    currency       TEXT,
    status         TEXT NOT NULL DEFAULT 'OPEN',   -- OPEN | INVESTIGATING | RESOLVED
    assigned_to    TEXT,
    created_at     TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS payment_instructions (
    instruction_id TEXT PRIMARY KEY,
    customer_id    TEXT NOT NULL,
    customer_name  TEXT,
    amount         DOUBLE PRECISION NOT NULL,
    currency       TEXT NOT NULL,
    rail           TEXT,                            -- TOKENIZED | SWIFT | FEDWIRE | ACH
    status         TEXT NOT NULL DEFAULT 'QUEUED',  -- QUEUED | SCREENING | SETTLING | SETTLED | EXCEPTION
    created_at     TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_cases_status ON aml_cases(status);
CREATE INDEX IF NOT EXISTS idx_notes_case ON aml_case_notes(case_id);
CREATE INDEX IF NOT EXISTS idx_exc_status ON transaction_exceptions(status);
