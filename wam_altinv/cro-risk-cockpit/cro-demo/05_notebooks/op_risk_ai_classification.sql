-- Databricks notebook source
-- MAGIC %md
-- MAGIC # Operational Risk — AI-Powered Loss Event Triage
-- MAGIC
-- MAGIC End-to-end demo of Databricks **AI Functions** + **Vector Search** for
-- MAGIC operational risk loss event classification and historical pattern matching.
-- MAGIC
-- MAGIC ## The story
-- MAGIC An incident report arrives as **narrative text** — typically dropped into the
-- MAGIC bank's incident management system, an email to risk@, or a Jira ticket.
-- MAGIC Today an op risk analyst spends ~30 minutes per event:
-- MAGIC
-- MAGIC 1. Read the description
-- MAGIC 2. Classify into one of Basel's 7 event types (judgment call)
-- MAGIC 3. Estimate severity bucket and recovery potential
-- MAGIC 4. Search through Excel logs for similar past events to inform response
-- MAGIC 5. Write structured fields into the op-risk loss database
-- MAGIC
-- MAGIC In this notebook the entire workflow collapses to **~20 lines of SQL**:
-- MAGIC
-- MAGIC - `ai_classify()` for Basel event-type and severity
-- MAGIC - `ai_extract()` for root cause + recovery estimate from the narrative
-- MAGIC - `vector_search()` for finding semantically similar historical events
-- MAGIC
-- MAGIC All three are native SQL functions backed by **Foundation Model Serving** —
-- MAGIC no Python, no separate microservice, no model deployment. Every row touched
-- MAGIC is governed by Unity Catalog and queryable in `system.access.audit`.

-- COMMAND ----------

-- MAGIC %md
-- MAGIC ## 1 · Single-incident classification (live demo)
-- MAGIC
-- MAGIC A fresh incident landed in the ops mailbox 10 minutes ago. Paste the
-- MAGIC narrative directly into a query and pull every structured field
-- MAGIC in one round-trip.

-- COMMAND ----------

WITH incident AS (
  SELECT '
    On 2026-05-12 at approximately 14:30 ET, the equity derivatives desk
    head identified that one of the junior traders (employed 8 months)
    had circumvented the pre-trade position-limit check on illiquid OTC
    structured notes by booking trades through an off-system pricing
    sheet referenced as "client accommodation pricing." The trader''s
    book showed apparent P&L of +$1.8M, but month-end mark-to-market
    revealed actual losses of $5.4M against the limits-breach exposure
    that peaked at $42M notional. Internal audit referral initiated;
    trader placed on administrative leave pending investigation. No
    client impact identified. Estimated recovery via insurance: 30-40%.
  ' AS narrative
)
SELECT
  -- Basel 7 event-type classification via AI Functions
  ai_classify(
    narrative,
    ARRAY(
      'Internal Fraud',
      'External Fraud',
      'Employment Practices & Workplace Safety',
      'Clients, Products & Business Practices',
      'Damage to Physical Assets',
      'BCP & System Failures',
      'Execution, Delivery & Process Mgmt'
    )
  ) AS basel_event_type,

  -- Severity classification
  ai_classify(
    narrative,
    ARRAY('Minor', 'Significant', 'Major', 'Catastrophic')
  ) AS severity,

  -- Status inference (open/closed/litigation/in-progress)
  ai_classify(
    narrative,
    ARRAY('Open', 'In Progress', 'Litigation', 'Closed')
  ) AS status_likely,

  -- Free-form extraction — pull narrative-embedded numbers and context
  ai_extract(
    narrative,
    ARRAY('root_cause', 'estimated_gross_loss_usd', 'recovery_potential_pct',
          'reportable_to_regulator', 'business_line')
  ) AS extracted_fields

FROM incident;

-- COMMAND ----------

-- MAGIC %md
-- MAGIC ## 2 · Semantic match against historical events
-- MAGIC
-- MAGIC The classification places the new incident in a Basel bucket — but the
-- MAGIC op risk team's real question is: **"have we seen this before?"** Vector
-- MAGIC search over the historical loss-event narratives returns the 5 most
-- MAGIC semantically similar events, ranked by cosine similarity.
-- MAGIC
-- MAGIC No keyword overlap needed — the embedding model (`databricks-gte-large-en`)
-- MAGIC understands that *"trader circumvented limit check"* matches
-- MAGIC *"position breach hidden via off-system pricing"* without sharing any words.

-- COMMAND ----------

SELECT
  event_id,
  event_date,
  business_line,
  basel_event_type,
  severity,
  CAST(net_loss_usd / 1e6 AS DECIMAL(10,2)) AS net_loss_usd_m,
  description,
  search_score
FROM VECTOR_SEARCH(
  index => 'serverless_stable_suresh_catalog.global_risk_cockpit.op_loss_events_idx',
  query => 'trader circumvented pre-trade position limit using off-system pricing on illiquid OTC derivatives',
  num_results => 5
);

-- COMMAND ----------

-- MAGIC %md
-- MAGIC ## 3 · End-to-end triage pipeline
-- MAGIC
-- MAGIC Combine classification + historical match into a single query that an
-- MAGIC analyst could run on every new incident — or wire into a Lakeflow
-- MAGIC streaming job that auto-classifies as incidents land in bronze.

-- COMMAND ----------

WITH new_incident AS (
  SELECT 'NEW-001' AS event_id,
         current_date() AS event_date,
         '
           Junior trader circumvented pre-trade limit check by booking trades
           to an off-system pricing sheet for 8 months. Estimated unauthorized
           exposure peaked at $42M before discovery via month-end recon.
           Internal audit referral pending. No client impact identified.
         ' AS description
),
classified AS (
  SELECT
    event_id,
    event_date,
    description,
    ai_classify(description, ARRAY(
      'Internal Fraud', 'External Fraud',
      'Employment Practices & Workplace Safety',
      'Clients, Products & Business Practices',
      'Damage to Physical Assets', 'BCP & System Failures',
      'Execution, Delivery & Process Mgmt'
    )) AS basel_event_type,
    ai_classify(description, ARRAY('Minor', 'Significant', 'Major', 'Catastrophic')) AS severity
  FROM new_incident
),
similar AS (
  SELECT
    new_incident.event_id AS new_event_id,
    h.event_id AS historical_event_id,
    h.event_date AS historical_date,
    h.severity AS historical_severity,
    h.basel_event_type AS historical_basel,
    CAST(h.net_loss_usd / 1e6 AS DECIMAL(10,2)) AS historical_loss_m,
    h.root_cause AS historical_root_cause,
    h.search_score
  FROM new_incident
  CROSS JOIN LATERAL (
    SELECT event_id, event_date, severity, basel_event_type,
           net_loss_usd, root_cause, search_score
    FROM VECTOR_SEARCH(
      index => 'serverless_stable_suresh_catalog.global_risk_cockpit.op_loss_events_idx',
      query => new_incident.description,
      num_results => 3
    )
  ) h
)
SELECT * FROM classified;
SELECT * FROM similar ORDER BY search_score DESC;

-- COMMAND ----------

-- MAGIC %md
-- MAGIC ## What this demo lands
-- MAGIC
-- MAGIC | Capability shown | Equivalent stack at most banks today |
-- MAGIC |---|---|
-- MAGIC | `ai_classify()` — Basel 7 + severity in 1 SQL call | Custom Python service + LLM API integration + retry/timeout/audit code |
-- MAGIC | `ai_extract()` — pull structured fields from narrative | Hand-written regex + named-entity recognition pipeline |
-- MAGIC | `VECTOR_SEARCH()` — semantic match against history | Separate vector DB (Pinecone/Weaviate) + embedding pipeline + sync job |
-- MAGIC | Unity Catalog audit trail on every call | Custom logging + retention policies + access control |
-- MAGIC | Foundation Model Serving | OpenAI account + key rotation + cost tracking |
-- MAGIC
-- MAGIC ## What this enables next
-- MAGIC
-- MAGIC - **Lakeflow streaming**: ingest incident emails → bronze → classified silver in seconds
-- MAGIC - **MLflow Trace**: every classification call traced for SR 11-7 model audit
-- MAGIC - **Mosaic AI Agent Framework**: wrap this into a triage agent that also queries
-- MAGIC   `op_risk_capital` and `key_risk_indicators` to score the new incident's
-- MAGIC   impact on the bank's quarterly capital plan

