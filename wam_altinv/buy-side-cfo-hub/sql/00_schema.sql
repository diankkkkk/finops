-- Buy-Side CFO Demo Hub — schema bootstrap. Idempotent. Replace {{CATALOG}}/{{SCHEMA}}.
CREATE SCHEMA IF NOT EXISTS {{CATALOG}}.{{SCHEMA}}
  COMMENT 'Buy-Side Office of the CFO — demo hub registry';
