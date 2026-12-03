# Fraud Coworker Demo (Banking Payments): Fraud False-Decline Desk

> **Synthetic data only.** This demo uses generated authorizations, cardholders, merchants, and labels. No PAN is stored and no customer data is required.

## What this demo is (in Databricks product terms)

This repo implements a **governed, case-based fraud decisioning workflow** for **banking/payments** where an issuer wants to reduce **false declines** without sacrificing fraud catch. It is built as an end-to-end Databricks reference that combines:

- **Unity Catalog** for governed data access (including on-behalf-of / OBO reads from the app)
- **Delta tables** for synthetic history, evaluation outputs, proposals, and audit trails
- **Lakebase** as an online store / speed layer for routing and feature lookup
- **Databricks Model Serving (serverless)** for real-time scoring and recommendations
- **MLflow Model Registry** for the issuer model and a scoring “service model”
- **Databricks Jobs** for data generation, feature pipelines, evaluation gates, live simulation, and an agent schedule
- **Databricks Apps** for the interactive “desk” UI (FastAPI backend + React frontend)
- **AI Gateway** for LLM calls (portfolio agent + analyst chat/case notes)
- **Genie** for an “Ask” panel backed by a governed Genie space (trusted SQL)

The demo is packaged and deployed as a **Databricks Asset Bundle** with multiple targets (e.g., a “governed” target intended to avoid broad platform-role write grants). The bundle orchestrates jobs, serving, Lakebase, and the app.

## Business narrative (pain → outcome)

### Pain (issuer fraud operations)
Issuers often **decline good customers** because:
- They rely on a **network score + static rules** that can over-penalize certain customer segments (e.g., long-tenure travelers).
- They may already buy **multiple fraud scores** (network, consortium, bureau, plus an in-house model), but lack a governed way to compare them **apples-to-apples** by segment and prove impact before changing routing.

### Outcome (what the demo proves)
- A single authorization can be evaluated across **four score sources** on one governed plane.
- A segment-by-source matrix shows **false-decline rate** while holding **fraud catch constant** (80% target in this demo).
- A portfolio agent drafts a **routing change proposal** for segments where the baseline over-declines.
- A human approver applies the change through a **four-eyes, exact-digest approval** path.
- The next authorization in those segments is recommended differently under the new routing.

## What is actually implemented (and what is not)

Implemented in this repo:
- Synthetic data generation and reproducible history
- Simulated vendor scores with documented biases + an issuer XGBoost model
- Serverless real-time scoring via Model Serving, reading routing/features from Lakebase
- A Databricks App with:
  - Authorization feed and detail
  - Source comparison and matrix
  - Proposal queue and approval flow
  - Per-user OBO reads in live mode
  - A governed MCP surface served by the app (`/mcp`) with **read + propose** tools only (no approval/write tool exposed)
- A scheduled portfolio agent (LangGraph + coworker kit) that drafts proposals and writes them to an append-only proposal store
- Governance controls around routing writes (approval broker + UC grants + Lakebase role model; some Lakebase write-hardening is described as pending in docs)
- Gate-style tests (latency, explainability, offline evaluation, refusal checks, PAN scan, run isolation)

Not implemented / explicitly stated as not live:
- Additional Genie experiences beyond the “Ask panel” are described as built but not merged (branch work is referenced in docs).
- A separate “sibling MCP app” is staged but not deployed; the MCP server runs inside the main app today.
- Some governance hardening (e.g., moving active-row upsert to approver OBO in Lakebase) is described as pending in architecture notes.

---

## 5-minute demo script / talk track (what to show, what to say)

This is a **tight, repeatable walkthrough** an SA can deliver. It assumes the demo is already deployed and running in **live mode** (not mock).

### 0:00–0:30 — Set the scene: false declines + multiple scores, no clarity
**Show:** The app landing experience (feed or home screen).

**Say:**
- “Issuers decline good customers, especially in segments where the network score and static rules are biased.”
- “Most issuers already buy multiple fraud scores, but they can’t easily prove which source over-declines which customers—so routing rarely changes.”
- “This demo shows a governed workflow: compare sources, draft a routing change, and apply it with four-eyes approval—without losing auditability.”

**Value to emphasize:**
- Databricks as the **governed decisioning plane**: data + models + approvals + audit.

---

### 0:30–1:30 — Beat 1: the decline (a good customer gets declined)
**Show:** The **authorization feed** and open a highlighted/flagged decline (the “hero” false-decline scenario).

**Say:**
- “Here’s a real-time authorization event being scored. The baseline decision declines it.”
- “Ground truth in this demo says it’s a good customer, but the network score crossed the threshold—classic false decline.”

**Point out (at a high level):**
- The app is reading governed data as the signed-in user (OBO) in live mode.
- The decision is produced by a **serverless Model Serving** scorer that returns:
  - all source scores,
  - reason codes (including explainability for the issuer model),
  - and a recommendation.

**Value to emphasize:**
- **Real-time scoring** with consistent governance and traceability.

---

### 1:30–2:30 — Beat 2: compare four score sources by segment (apples-to-apples)
**Show:** The **comparison view** (matrix / segment performance).

**Say:**
- “Instead of arguing about one score in aggregate, we compare four sources by segment.”
- “Every source is held to the same fraud catch target (80% in this demo), so the comparison is fair.”
- “You’ll see that no single source wins everywhere. The issuer model tends to reduce false declines in the hero travel segments, while another source can win in other segments.”

**Value to emphasize:**
- Databricks enables **governed evaluation** and **transparent tradeoffs**:
  - segment-level performance,
  - consistent thresholds,
  - reproducible metrics.

---

### 2:30–3:30 — Beat 3: the portfolio agent drafts a routing change proposal
**Show:** The **proposal / routing change** screen (proposal queue), and optionally trigger “Run now” if available in the UI.

**Say:**
- “Now we operationalize the insight. A portfolio agent reads the matrix through governed, read-only functions and drafts a routing change proposal.”
- “The agent can propose, but it cannot write routing. It has no write tool.”
- “The proposal includes the replayed impact over a held-out window: approvals recovered, revenue kept (illustrative), and fraud caught.”

**Value to emphasize:**
- **Agentic workflows with guardrails**:
  - read-only access for the agent,
  - proposals are append-only,
  - impact is computed and recorded, not hand-waved.

---

### 3:30–4:30 — Beat 4: four-eyes approval + governed write
**Show:** The **approval card** for the pending proposal and execute an approval (or narrate if you cannot approve in the environment).

**Say:**
- “Routing is the consequential change, so it’s guarded three ways in this reference design:
  1) an exact-digest approval broker (the approver signs exactly what will be applied),
  2) Unity Catalog permissions (only approvers can modify routing versions),
  3) Lakebase role controls for the online routing row.”
- “When I approve, the system writes a new governed routing version and records an audit trail.”

**Value to emphasize:**
- This is the core “coworker” pattern: **human-in-the-loop**, **exact approval**, **auditable change control**.

---

### 4:30–5:00 — Prove it worked: next authorization reflects the new routing
**Show:** Return to the feed and open the next relevant authorization (or use the UI action that injects/advances the next event if present).

**Say:**
- “Now the next authorization in those segments is evaluated under the new routing version.”
- “Databricks returns the scores and recommendation; the issuer host still makes the final decision—but now it has a better, governed routing policy.”

**Value to emphasize:**
- Closed-loop: **insight → proposal → approval → live decisioning**, all on Databricks with governance.

---

## Optional “if asked” pivots (quick answers)

- **Where do the numbers come from?**  
  The repo states that on-screen figures come from gate/evaluation tables and/or replay-at-render-time, not hardcoded UI values.

- **Is this real vendor data?**  
  No. Vendor scores are simulated with documented biases; the point is the workflow and governance pattern.

- **Can an external agent approve via MCP?**  
  Not in this implementation. The MCP surface intentionally exposes **read and propose** tools only; approval stays in the app via the approval broker.

- **Is the app mockable for offline demos?**  
  Yes. The app supports a mock mode backed by deterministic fixtures; live mode fails closed if dependencies are not wired.

---

## Demo flow summary (one slide worth)

1. **Feed:** see a false decline in context  
2. **Detail:** inspect multi-source scores + reasons  
3. **Comparison:** segment-by-source matrix at equal fraud catch  
4. **Proposal:** agent drafts a routing change with replayed impact  
5. **Approval:** exact-digest, four-eyes approval applies governed routing version  
6. **Back to feed:** next authorization reflects the new routing

---

## Notes on presenter safety (what not to claim)

- Do not claim PCI readiness; the repo explicitly notes Lakebase autoscaling is not PCI-live and data is synthetic.
- Do not claim SR 11-7 validation; the repo states model validation is the bank/partner’s responsibility.
- Do not claim all governance layers are fully enforced in every workspace configuration; the repo explains why a dedicated governed catalog target is used to avoid inherited platform-role grants.