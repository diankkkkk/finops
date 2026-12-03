# AFC transaction monitoring

Relationship-level monitoring over governed `silver.transactions`. The champion is an XGBoost
classifier over five graph/behaviour features; every alert pins its model, typology and feature
snapshot and stores normalized SHAP evidence separately from the analyst disposition.

Integration is table-only: monitoring writes `gold.alerts`, `gold.monitoring_detections`, and
`gold.monitoring_alert_dispositions`; investigations consumes the escalated alert and owns the
subsequent `gold.cases` promotion.
