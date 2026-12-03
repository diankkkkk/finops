# Changelog — Multi-Agent Research Assistant

Cross-version diffs and migration notes. The newest version is at the top.

---

## v2025.08 → v2026.06

**Released:** 2026-06 (notional)
**Trigger:** Agent Bricks GA + Lakeflow Declarative Pipelines GA + AI Gateway feature expansion

### What changed

| Layer | v2025.08 | v2026.06 | Why it matters |
|---|---|---|---|
| Orchestration | Hand-rolled LangChain Supervisor + Worker | **Agent Bricks** | Removes ~thousands of lines of orchestration code. Built-in tracing, evaluation, deployment patterns. |
| Ingest | Databricks Workflows | **Lakeflow Declarative Pipelines** | Declarative streaming + batch unified; cleaner pattern for ongoing document ingest. |
| Cost / usage governance | AI Gateway (initial) | AI Gateway (expanded) | Per-user monitoring, cost controls, OBO auth. Production-grade for multi-team deployments. |
| Other layers | (unchanged) | (unchanged) | UC, Delta, Vector Search, Mosaic AI Serving, Databricks Apps, MLflow all carried forward. |

### Migration notes for kits at v2025.08

- **Existing production deployments don't need to be rewritten.** The capability and the architectural physics are identical. Kits can continue to reference `v2025.08.md` as the historical record.
- **New deployments should start at v2026.06.** Especially the LangChain → Agent Bricks shift — hand-rolling Supervisor/Worker orchestration in 2026 is unnecessary complexity.
- **For inexperienced GenAI customers**: Agent Bricks is the right entry point (it absorbs much of what an SA would have had to build manually at v2025.08).
- **For experienced customers with v2025.08 deployments**: a migration to Agent Bricks is *optional* — only worth doing if the customer is hitting maintenance burden on the hand-rolled orchestration. Otherwise leave it.

### Agent-generated POV behavior

When the Current Implementation POV agent (per `design_proposal.md` §D12) generates a "today's equivalent" for a kit at `v2025.08`, it should emit:

> *"In 2025 they built this with hand-rolled LangChain Supervisor/Worker orchestration and Databricks Workflows for ingest. Today (v2026.06) the equivalent pattern uses Agent Bricks for orchestration and Lakeflow Declarative Pipelines for ingest, with expanded AI Gateway features for user-level monitoring and cost controls. The Vector Search + Mosaic AI Serving + UC + Delta Lake + Databricks Apps + MLflow components are unchanged."*
