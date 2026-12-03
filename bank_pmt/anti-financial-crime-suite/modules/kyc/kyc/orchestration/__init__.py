"""KYC orchestration — the headless batch onboarding pipeline (Spark glue).

``batch_onboard`` onboards the whole prospect population set-based: a handful of SQL passes
(screen+write → identity → profile → ownership → gate+persist) rather than a query-per-customer.
It reuses the unit-tested pure gate (``gate.apply_gate``) on one aggregated row per prospect,
and reads the Risk Engine tier via ``risk_engine_client``. This is the Spark-bound layer; the pure decision
core and fail-closed persist do the actual work.
"""
