# Technical overview

A single Databricks platform runs both the **real-time** loop (operator console) and the
**analytical** loop (Genie + dashboards) over one governed set of tables.

## End-to-end flow

```
Capture → Real-time enrichment → NBA + guardrails → Customer 360 → Gold + serving → Console
                                                                              └→ Analytics
                         (Unity Catalog · Foundation Model APIs · Vector Search span all)
```

1. **Capture** — utterances land raw in Bronze Delta (`raw_utterances`).
2. **Real-time enrichment** — five specialist agents per utterance: intent+question,
   sentiment/escalation, risk (fraud + vulnerability) on **Claude Haiku**; coverage via
   **Claude Sonnet + Vector Search (RAG)**; propensity via eligibility rules. Output → Silver.
3. **NBA decision engine** — rules-based orchestrator ranks candidates and applies **six
   guardrails** (confidence, compliance, vulnerability advisory, context, fatigue,
   channel-fit), emitting a full reasoning trace. Output → Gold (`recommendation_queue`,
   `nba_decision_trace`, `guardrail_audit`).
4. **Customer 360** — golden profile + cross-channel journey stitched in Gold.
5. **Gold + serving** — business-ready Delta tables; optional **Lakebase** (managed
   Postgres) for millisecond OLTP serving.
6. **Operator console** — a **Databricks App** (FastAPI + vanilla JS).
7. **Analytics** — **AI/BI Genie** + published **Lakeview** dashboards over the same Gold data.

## Databricks platform features showcased

- **Foundation Model APIs** — Claude Haiku / Sonnet + GTE embeddings via governed Model
  Serving endpoints (`/serving-endpoints/{model}/invocations`); no infra to manage.
- **Vector Search** — delta-sync indexes over policy wordings + product catalog for grounded,
  cited retrieval.
- **SQL `ai_*` functions** — `ai_transcribe` (audio→transcript), `ai_classify`,
  `ai_analyze_sentiment`, `ai_extract`, `ai_mask` (PII redaction), `ai_summarize`.
- **Unity Catalog** — governance, lineage, and PII masking across every layer.
- **Lakebase** — managed Postgres OLTP serving on the same governed foundation.
- **AI/BI Genie + Lakeview** — plain-English Q&A and published dashboards.
- **Structured Streaming** — a genuine `readStream → foreachBatch → Delta` variant of the
  pipeline (serverless, `availableNow`).

## Repository / deployment

- **Databricks Asset Bundle** (`databricks.yml`) deploys and configures the app; everything
  workspace-specific is a bundle variable (no hardcoded paths or resource IDs).
- Idempotent setup scripts (`scripts/01…10`) build data, RAG, agents, analytics, dashboards,
  and the `ai_transcribe` showcase. See [SETUP.md](SETUP.md).
- Models and data are fully parameterised via `.env` / bundle variables and reproduce in any
  workspace. All data is synthetic.

## Known constraints

Agents run sequentially (p95 ~5–7s; parallelising is the main optimisation). Replay-driven,
not live mic (by design). CustomerLake identity resolution is Phase 2. See the PDR and the
README "Known limitations" for the full, honest list.
