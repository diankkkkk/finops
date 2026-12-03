# Fraud Coworker: False-Decline Desk (Banking & Payments)

## Business context (banking_payments)

Card issuers and payment processors operate in a high-stakes decisioning loop: every authorization must be approved, declined, or reviewed in milliseconds. Fraud controls protect the bank, but overly conservative controls create **false declines**—legitimate customers being declined—which directly harms:

- **Customer experience and retention** (embarrassing declines, churn, reduced card usage)
- **Revenue** (lost interchange and lifetime value)
- **Operational efficiency** (call center volume, manual review workload)
- **Risk governance** (difficulty proving why a decision was made and who changed policy)

This demo is positioned for the **Payments & Lending Fraud Prevention** sales play and focuses on a common issuer reality: the bank already buys multiple fraud scores (network + vendors + internal model), but cannot confidently determine **which score source over-declines which customer segments**, so routing bias persists.

## Customer pain (what’s broken today)

### 1) “We have multiple scores, but no governed way to compare them”
Issuers often have:
- A network-provided fraud score
- One or more third-party vendor scores
- An internal model

But they lack a single governed plane to:
- Normalize comparisons across sources
- Hold fraud catch constant while comparing false declines
- Explain segment-level tradeoffs in a way that is auditable and repeatable

### 2) “Routing changes are risky and slow”
Even when analysts suspect a better routing strategy, changing decision logic is hard because:
- Changes require coordination across fraud ops, risk, and governance
- Approvals must be controlled (four-eyes, separation of duties)
- Teams need evidence that the change improves outcomes without increasing fraud losses
- Post-change accountability is critical (who approved what, when, and based on which evidence)

### 3) “Explainability and auditability are non-negotiable”
In regulated environments, it’s not enough to say “the model said decline.” Teams need:
- Reasons for model outputs (e.g., feature contributions)
- A durable record of proposals, approvals, and resulting policy versions
- Confidence that agents/automation cannot bypass controls

## Target persona / audience

Primary personas this demo speaks to:

- **Issuer Fraud Strategy / Decisioning Lead**: owns routing logic and score vendor strategy
- **Fraud Operations Manager**: accountable for false declines, review queues, and customer impact
- **Model Risk / Governance / Compliance**: needs provable controls, approvals, and audit trails
- **Data & ML Leaders**: want a unified platform for feature engineering, training, serving, and monitoring

Secondary audiences:
- Payments product owners (interchange impact)
- Contact center / customer experience stakeholders (decline-driven calls)

## Business value (what the demo delivers)

### Concrete outcomes the demo is designed to show

1. **Reduce false declines without sacrificing fraud catch**
   - The demo’s offline evaluation gate (T4) asserts that, on a held-out test window, the issuer model reduces false declines in key “hero” segments by at least **30%** versus the baseline network score, while holding fraud catch constant (80%) across sources.
   - This is framed as a measurable, segment-specific improvement rather than a generic “model is better” claim.

2. **Make routing decisions evidence-based and segment-aware**
   - The demo compares four score sources across segments under a consistent fraud-catch constraint.
   - It demonstrates that **no single source wins everywhere**, motivating **segmented routing** rather than one-size-fits-all thresholds.

3. **Shorten time-to-change with governed workflows**
   - A portfolio-style agent drafts a routing proposal based on the comparison matrix.
   - A human approves the exact proposal (digest-bound), producing a new governed routing version.
   - The next relevant authorization reflects the updated routing recommendation.

4. **Improve governance and reduce operational risk**
   - Routing changes are protected by multiple layers (approval broker + platform permissions + online-store controls).
   - The demo explicitly tests that non-human principals (app/agent identities) cannot directly write routing.

### Where this fits in the sub-industry

In **banking payments**, fraud decisioning is a core capability and a major cost center. This demo aligns to issuer priorities such as:
- Portfolio optimization across fraud score providers
- False-decline reduction programs (especially for high-value segments)
- Model risk management and audit readiness
- Modernization of fraud decisioning infrastructure (real-time + governed analytics + AI assistance)

## Demo narrative (how the story unfolds)

This repo’s narrative is explicitly structured into four beats:

### Beat 1 — The decline (customer impact)
A legitimate, long-tenure cardholder makes a cross-border travel purchase that is declined because the **network score crosses a threshold**. Ground truth indicates the customer was good.

**Business framing:** “We’re losing good spend and damaging trust because our default score source over-declines certain segments.”

### Beat 2 — The comparison (evidence and tradeoffs)
The same authorization is evaluated across **four score sources** on one governed plane:
- Network score
- Simulated consortium score
- Simulated bureau score
- Issuer in-house model

A matrix shows false-decline rate by **source and segment**, with each source held to the same fraud catch target.

**Business framing:** “We can now quantify which source is too conservative for which customers, and where other sources are stronger.”

### Beat 3 — The proposal (AI-assisted decision support)
A portfolio agent reads the comparison results and drafts a **routing change proposal** for segments where the network score over-declines, including replayed impact over a test window.

**Important constraint:** the agent is designed to **draft only**; it does not have a write tool for routing.

**Business framing:** “Analysts get a ready-to-review change proposal grounded in governed metrics, not a black-box suggestion.”

### Beat 4 — The approval (governed change management)
A human approves the proposal in the app. The change becomes a new governed routing version, and subsequent authorizations in those segments are recommended under the new routing.

**Business framing:** “We can safely operationalize improvements with four-eyes approval and a durable audit trail.”

## Databricks products mapped to business value (as used in this repo)

This demo is implemented as an end-to-end Databricks-native pattern:

- **Unity Catalog**: governed storage and access control for the fraud data model, routing versions, proposals, and audit artifacts.
- **Databricks Model Serving (serverless)**: real-time scoring service that returns multi-source scores, reasons, and a recommendation.
- **Lakebase (online store / speed layer)**: low-latency feature and routing lookup for serving-time decisions.
- **Databricks Apps**: an interactive “false-decline desk” UI for feed triage, comparison, proposal review, and approval.
- **Databricks Jobs**: orchestration for synthetic data generation, feature pipelines, evaluation, live feed simulation, and scheduled agent runs.
- **MLflow (model lifecycle)**: model registration and promotion patterns (e.g., champion alias) used for the issuer model and scoring service packaging.
- **AI Gateway**: used for LLM calls in the agent and chat surfaces (the repo also includes a Genie integration; additional Genie-based experiences are described as built but not merged).

## What is *not* claimed by this demo (explicit limits)

The repo is clear about boundaries; these are important for customer conversations:

- **All data is synthetic**; no PAN is stored.
- **Vendor scores are simulated** and labeled neutrally; they are not real network/vendor outputs.
- **The issuer authorization host makes the final decision**; Databricks returns scores and a recommendation.
- Some advanced capabilities are described as staged/pending or “built but not merged” (e.g., additional Genie experiences). The demo’s live path focuses on the implemented beats above.

## Why this matters (executive takeaway)

This demo shows how a bank can use Databricks to move from “we think our fraud controls are too strict” to a governed, measurable, and auditable operating model:

- Identify false-decline bias by segment across multiple score sources
- Quantify tradeoffs under consistent fraud-catch constraints
- Generate and review routing changes with AI assistance
- Enforce human approval and separation of duties
- Operationalize changes safely in a real-time decisioning loop