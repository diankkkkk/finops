"""Explicit-column Spark extraction for a governed relationship window."""
from __future__ import annotations

TRANSACTIONS_QUERY = """
SELECT transaction_id, customer_id, counterparty_customer_id, amount, transaction_type, event_ts
FROM {catalog}.silver.transactions
WHERE event_ts >= :observation_started_at AND event_ts <= :observation_ended_at
  AND (customer_id IN (:customer_1, :customer_2, :customer_3)
       OR counterparty_customer_id IN (:customer_1, :customer_2, :customer_3))
ORDER BY event_ts, transaction_id
"""
