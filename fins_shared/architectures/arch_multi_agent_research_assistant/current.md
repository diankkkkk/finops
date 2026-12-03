# Reference Architecture — Multi-Agent Research Assistant (CURRENT)

> **Version:** `v2026.06` (live).
> **Earlier versions:** [`v2025.08.md`](./history/v2025.08.md) (Voya Neo go-live era).
> **Cross-version diffs:** [`changelog.md`](./changelog.md).
> **Maintained by:** TBD.

![Multi-Agent Research Assistant reference architecture](./diagram.png)

## Pattern

Multi-source document ingest → embedding into a vector index → Supervisor-routed multi-agent retrieval → governed model serving → chat UI. Retrieval-augmented generation with specialized worker agents per task type. Suitable for research-augmentation use cases where a chat-native assistant synthesizes answers across heterogeneous document corpora under enterprise governance.

The architectural physics: same-platform governance over data, embeddings, model serving, and UI eliminates the vendor data-egress tax. The retrieval-augmented loop is single-hop instead of a multi-vendor chain. The Supervisor/Worker pattern lets new specialized agents be added additively without rewriting orchestration.

## Current Reference Stack

| Layer | Component |
|---|---|
| Ingest | Lakeflow Declarative Pipelines |
| Document parsing | `ai_parse_document` + on-demand PDF processing pipeline |
| Storage | Delta Lake Bronze/Silver/Gold under Unity Catalog |
| Embedding + Vector index | Databricks Vector Search |
| Orchestration | **Agent Bricks** |
| Model Serving | Mosaic AI Serverless Model Serving |
| Cost / usage governance | AI Gateway (current monitoring + cost-controls features) |
| UI | Databricks Apps |
| Evaluation / tracking | MLflow + Agent Evaluation |
| Foundation Models | OpenAI / Gemini access via AI Gateway |

## When to use

**Outcome Map cells primarily served:**

- Buyside / Drive Growth / Alpha Generation & Research / **Research Automation** (primary)
- Buyside / Drive Growth / Alpha Generation & Research / Sentiment & News Analytics (variant)
- Buyside / Drive Growth / Client & Distribution / Client Portal Intelligence (variant)
- Sellside / Drive Growth / Research / Research Augmentation (variant)

**Customer signals indicating fit:**

- Existing vendor stack (Bloomberg, AlphaSense, similar) with cost / customization / data-privacy pain
- Growing volume of unstructured analyst documents (earnings transcripts, filings, broker reports, internal notes)
- Analyst workflows constrained by manual research / cross-document synthesis
- IP-sensitive prompt content (proprietary investment process, M&A workflows)

## When NOT to use

- Pure structured-data Q&A → use Genie / AI/BI instead
- Single-corpus chatbot with no synthesis requirement → simpler RAG patterns suffice
- Low-volume document workflows → orchestration complexity not justified
- Real-time market-data analytics → different streaming-first architecture

## Common Variations

| Variation | When applied |
|---|---|
| Domain-specific Worker Agents (Q&A, Comparison, Macro, Multi-Asset) | When customer's analyst questions cluster into distinct task types |
| Custom ingestion sources (BlueMatrix, proprietary research APIs) | When customer pays for vendor data feeds outside the standard public corpora |
| Role-based access via UC ACLs | When multiple analyst teams share the same assistant but need scoped document access |
| Customer-defined evaluation dimensions | When customer's quality bar requires its own eval criteria (e.g., Signal-to-Noise, Benchmark, Macro) |
| On-Behalf-Of user auth | When end-user identity must be preserved through to the model serving layer |

## Reference Diagrams

See the diagram at the top of this page (`diagram.png`).

- **Canonical "After" diagram (v2026.06):** Ingest → Delta/UC → Vector Search → Agent Bricks (Supervisor + specialized Worker Agents) → Mosaic AI Serving (with AI Gateway in front) → Databricks Apps UI
- **Style:** see [`architectures/DIAGRAM_STYLE.md`](../DIAGRAM_STYLE.md). Regenerate via `tool/velocitykit/render/diagram.py`.
- **Before-state diagram is always customer-specific** — each legacy stack differs. Each referencing kit captures its customer's specific before-state.

## Reference Kits

- *(No kits at `v2026.06` yet.)*

Kits at older versions:
- [`v2025.08`](./history/v2025.08.md#reference-kits) — Voya Equity Research + Voya Investment Analysis

## Version policy

- Date-stamped (`v2026.06`).
- Bumped when a current-stack component is materially replaced (e.g., Agent Bricks displacing LangChain orchestration).
- Minor updates (new evaluation tooling, expanded AI Gateway features) → in-place edit of `current.md` with a changelog entry.
- Major bumps: copy current.md → new `vYYYY.MM.md` snapshot, then update current.md to new content.
- Historical version files are frozen — never edited after a new version supersedes them.
