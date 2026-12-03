-- Load staged draft notes + proactive alert (server-side created_ts).
INSERT OVERWRITE ${catalog}.${schema}.draft_notes
SELECT note_id, company_id, analyst_id, title, body, current_timestamp() AS created_ts
FROM read_files(
  '/Volumes/${catalog}/${schema}/filings/_staging/draft_notes.json',
  format => 'json', multiLine => false
);

INSERT OVERWRITE ${catalog}.${schema}.alerts
SELECT alert_id, demo, entity_id, entity_name, alert_type, severity, summary, payload,
       cast(confidence AS double) AS confidence, current_timestamp() AS created_ts
FROM read_files(
  '/Volumes/${catalog}/${schema}/filings/_staging/alerts.json',
  format => 'json', multiLine => false
);
