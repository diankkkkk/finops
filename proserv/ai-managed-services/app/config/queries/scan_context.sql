-- Scan clock + portfolio scope for headers, periods and "as of" labels.
-- @param catalog STRING = solution_builder
-- @param schema STRING = demo_managed_services_incident_cockpit_d849bb
SELECT
  -- ISO-8601 built without ":mm"/":ss" in a literal (the AppKit type generator reads those as named params).
  concat(date_format(m.as_of_ts, "yyyy-MM-dd'T'HH"), ':', date_format(m.as_of_ts, 'mm'), ':', date_format(m.as_of_ts, 'ss'), 'Z') AS as_of_ts,
  m.current_quarter,
  weekofyear(m.as_of_ts)                              AS week_of_year,
  date_format(m.migration_go_live_date, 'yyyy-MM-dd') AS migration_go_live_date,
  (SELECT COUNT(*) FROM IDENTIFIER(:catalog || '.' || :schema || '.silver_client')) AS clients,
  (SELECT COUNT(DISTINCT practice) FROM IDENTIFIER(:catalog || '.' || :schema || '.silver_client')) AS practices,
  (SELECT COUNT(DISTINCT domain) FROM IDENTIFIER(:catalog || '.' || :schema || '.silver_incidents')) AS domains,
  (SELECT label FROM IDENTIFIER(:catalog || '.' || :schema || '.silver_focus_segment')) AS focus_segment
FROM IDENTIFIER(:catalog || '.' || :schema || '.silver_scan_metadata') m
