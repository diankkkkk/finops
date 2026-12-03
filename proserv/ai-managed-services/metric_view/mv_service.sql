CREATE OR REPLACE VIEW solution_builder.demo_managed_services_incident_cockpit_d849bb.mv_service
WITH METRICS LANGUAGE YAML AS $$
version: 1.1
source: solution_builder.demo_managed_services_incident_cockpit_d849bb.gold_incident_daily
comment: "Service-delivery KPIs. practice is the vertical. All rates are computed from incident-level counts (pooled), never averaged per client."
dimensions:
  - name: date
    expr: date
  - name: week
    expr: DATE_TRUNC('WEEK', date)
  - name: month
    expr: DATE_TRUNC('MONTH', date)
  - name: client_name
    expr: client_name
  - name: practice
    expr: practice
    comment: "Vertical the client belongs to; use for any vertical question"
  - name: domain
    expr: domain
    comment: "Operational service domain, not the vertical"
  - name: category
    expr: category
  - name: region
    expr: region
  - name: priority
    expr: priority
  - name: is_affected
    expr: is_affected
    comment: "Client flagged by the payments-handoff divergence signal (computed in silver_client_signal)"
measures:
  - name: incident_count
    expr: SUM(incident_count)
  - name: resolved_count
    expr: SUM(resolved_count)
  - name: payments_incidents
    expr: SUM(payments_count)
  - name: handoff_total
    expr: SUM(handoff_sum)
  - name: handoffs_per_incident
    expr: "SUM(handoff_sum) / NULLIF(SUM(incident_count), 0)"
  - name: fcr_rate
    expr: "100.0 * SUM(fcr_count) / NULLIF(SUM(resolved_count), 0)"
    comment: "First-contact resolution % of RESOLVED incidents"
  - name: avg_mttr_hours
    expr: "SUM(resolved_mttr_hours_sum) / NULLIF(SUM(resolved_count), 0)"
    comment: "Mean time to resolve, resolved incidents only"
  - name: open_backlog
    expr: SUM(open_backlog)
  - name: sla_breaches
    expr: SUM(breach_count)
  - name: sla_attainment_pct
    expr: "100.0 - 100.0 * SUM(breach_count) / NULLIF(SUM(incident_count), 0)"
  - name: credits_usd
    expr: SUM(credits_usd)
  - name: mistriage_rate
    expr: "100.0 * SUM(mistriaged_count) / NULLIF(SUM(payments_count), 0)"
    comment: "% of payments incidents mis-triaged at tier-1 intake (first queue Tier 1 - General and ≥3 handoffs)"
  - name: kb_usage_pct
    expr: "100.0 * SUM(kb_used_count) / NULLIF(SUM(incident_count), 0)"
  - name: auto_resolve_pct
    expr: "100.0 * SUM(auto_resolved_count) / NULLIF(SUM(resolved_count), 0)"
  - name: reopen_rate
    expr: "100.0 * SUM(reopened_count) / NULLIF(SUM(resolved_count), 0)"
$$
