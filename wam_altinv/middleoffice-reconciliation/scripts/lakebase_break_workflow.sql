-- Case-workflow store for the break detail's workflow strip (Lakebase Postgres).
-- The table lands in the first schema on the search path. On Lakebase Autoscaling the
-- app runs this itself in its own schema, which its role owns. On a provisioned
-- instance bootstrap runs it into public, then gives the app's service principal a
-- Postgres role plus USAGE on public and SELECT, INSERT, UPDATE, DELETE on this table.
-- One row per trade and check; the app reads only rows touched on the current ET day,
-- because trade ids replay daily.
CREATE TABLE IF NOT EXISTS break_workflow (
  trade_id        text        NOT NULL,
  domain          text        NOT NULL,
  status          text        NOT NULL DEFAULT 'open'
                  CHECK (status IN ('open', 'investigating', 'actioned', 're-matched', 'closed')),
  owner           text,
  priority        text,
  resolution_note text,
  status_history  jsonb,
  created_at      timestamptz DEFAULT now(),
  updated_at      timestamptz DEFAULT now(),
  PRIMARY KEY (trade_id, domain)
);
