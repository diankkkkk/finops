-- ── dataprovider_demo.governance.persona_watchlists (30 rows) ──
CREATE OR REPLACE TABLE dataprovider_demo.governance.persona_watchlists (
    persona_id     STRING NOT NULL,
    ticker         STRING NOT NULL,
    added_at       DATE,
    rank           INT
)
COMMENT 'Per-persona watchlist + recent-view feed. Drives the Continue-where-you-left-off rails and persona-aware ordering across /companies.';
INSERT INTO dataprovider_demo.governance.persona_watchlists (persona_id, ticker, added_at, rank) VALUES
  ('alice-acme', 'AAPL', '2026-04-12', 1),
  ('alice-acme', 'MSFT', '2026-03-10', 2),
  ('alice-acme', 'NVDA', '2026-03-20', 3),
  ('alice-acme', 'JPM', '2026-03-09', 4),
  ('alice-acme', 'JNJ', '2026-03-02', 5),
  ('alice-acme', 'XOM', '2026-03-28', 6),
  ('alice-acme', 'BLK', '2026-04-29', 7),
  ('alice-acme', 'TSLA', '2026-03-22', 8),
  ('priya-acme', 'AAPL', '2026-03-18', 1),
  ('priya-acme', 'MSFT', '2026-03-11', 2),
  ('priya-acme', 'NVDA', '2026-03-21', 3),
  ('priya-acme', 'JPM', '2026-03-11', 4),
  ('marcus-helios', 'NVDA', '2026-04-27', 1),
  ('marcus-helios', 'TSLA', '2026-04-13', 2),
  ('marcus-helios', 'AAPL', '2026-04-19', 3),
  ('marcus-helios', 'JPM', '2026-04-14', 4),
  ('marcus-helios', 'XOM', '2026-04-22', 5),
  ('marcus-helios', 'META', '2026-04-20', 6),
  ('marcus-helios', 'BLK', '2026-03-14', 7),
  ('marcus-helios', 'GS', '2026-03-23', 8),
  ('sarah-beacon', 'AAPL', '2026-04-09', 1),
  ('sarah-beacon', 'JNJ', '2026-04-09', 2),
  ('sarah-beacon', 'MSFT', '2026-03-16', 3),
  ('sarah-beacon', 'WMT', '2026-04-04', 4),
  ('sarah-beacon', 'BLK', '2026-04-18', 5),
  ('sarah-beacon', 'PG', '2026-04-09', 6),
  ('sarah-beacon', 'JPM', '2026-04-10', 7),
  ('diana-compass', 'AAPL', '2026-04-24', 1),
  ('diana-compass', 'MSFT', '2026-03-02', 2),
  ('diana-compass', 'GOOGL', '2026-03-21', 3);

