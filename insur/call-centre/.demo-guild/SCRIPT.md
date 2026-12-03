# Claims Call Centre (Insurance) — Real-Time Voice Analytics + Next-Best-Action on Databricks

A reusable demo reference for the FINS Demo Guild: an **insurance claims call-centre operator console** built entirely on **Databricks**, showing how **voice-of-customer conversations** can drive **real-time agent assistance** *and* **analytics seconds later** on one governed platform.

All data in this solution is **synthetic** and the insurer is **fictional**.

---

## Demo positioning (what this is / isn’t)

### What it demonstrates (Databricks products + use cases)
- **Databricks Apps**: a lightweight operator console (web UI + API backend) that reads governed data and renders a live call experience.
- **Unity Catalog**: governance and consistent access control across raw transcripts, enriched signals, recommendations, and analytics views.
- **Foundation Model APIs (Model Serving)**: low-ops LLM inference for per-utterance classification and recommendation generation.
- **Vector Search**: grounded retrieval over policy wordings and internal playbooks to produce **cited** answers (RAG).
- **Delta Lake (Bronze/Silver/Gold)**: a lakehouse pipeline that stores raw utterances, enrichment, recommendations, and audit logs.
- **Lakeview dashboards**: supervisor/compliance/manager analytics over the same Gold layer.
- **AI/BI Genie**: natural-language Q&A over Gold analytics views.
- **Lakebase (optional)**: managed Postgres serving layer for low-latency reads (the app can fall back to Delta if Lakebase isn’t available).
- **SQL `ai_*` functions (optional showcase)**: examples include sentiment, extraction, masking, summarization, and (optionally) audio transcription.

### What it does *not* claim (be explicit)
- The primary “live call” experience is a **repeatable replay** of scripted transcripts (the AI enrichment is real; the transport is replay-driven).
- **Spark Real-Time Mode** is **not used** in this workspace context (serverless-only constraints). A **Structured Streaming variant** exists, but the console is wired to the batch/replay tables by default.
- No customer-specific integrations (telephony/CTI, CRM write-back beyond a demo-style capture) are productized here.

---

## Narrative (pain → outcome)

### Pain (call-centre reality)
- Customers repeat themselves; handlers lack immediate context.
- Handlers hunt for answers mid-call (policy PDFs, multiple systems), increasing handle time and errors.
- AI suggestions can create **compliance risk** if they’re not explainable, grounded, and auditable.
- Analytics often arrives **days later** in a separate tool, disconnected from the live interaction.

### Outcome (what the demo proves)
- **Instant context** after identity verification: Customer 360 + cross-channel history appears in the console.
- **Real-time assistance**: each customer utterance is enriched (intent, sentiment, risk signals), and the system surfaces **one next-best-action card** with:
  - **confidence**
  - **citations** (policy clause / playbook reference)
  - a **“Why?” reasoning trace** (candidates + guardrails)
- **Governed by design**: guardrails decide what can be shown; every decision is logged.
- **One platform, two latencies**: the same interaction stream powers both:
  - the operator experience (near-real-time)
  - supervisor/compliance analytics (seconds later) via Lakeview + Genie

---

## What gets deployed (conceptual inventory)

> Use placeholders like `{catalog}.{schema}` in customer-facing enablement; avoid hardcoding names.

### Data & lakehouse layers
- **Bronze**: raw utterances (scripted transcript turns with timestamps and speaker labels)
- **Silver**: enriched utterances (intent, sentiment, question detection, vulnerability/fraud signals)
- **Gold**:
  - Customer 360 read model (profile + policies + claims + interaction history)
  - recommendation queue (the cards the operator sees)
  - decision trace (reasoning + latency)
  - guardrail audit (what fired and why)
  - operator feedback (accept/dismiss)
  - analytics views for dashboards and Genie

### Retrieval (RAG)
- Clause-level chunked corpus:
  - policy wordings (coverage clauses)
  - internal playbooks (fraud indicators, vulnerability/consumer duty guidance)
- Vector Search indexes:
  - policy/playbook clause index
  - product catalog index (for eligible add-ons)

### Application & analytics
- **Databricks App**: operator console UI + API
- **Lakeview dashboard**: supervisor/compliance/manager views
- **Genie space**: natural-language Q&A over Gold views

### Optional serving layer
- **Lakebase**: Postgres read model for low-latency C360/timeline reads (with fallback to Delta if unavailable)

---

## The operator console (what to point at)

The UI is organized into three primary columns:

1. **Customer 360 (left)**
   - Starts as **Unverified caller**
   - After identity capture, reveals profile, policies, claims, and key flags

2. **Live transcript (center)**
   - Rolling transcript with speaker labels
   - Sentiment indicator + sparkline trend
   - Risk flags (vulnerability / fraud signals)

3. **Next Best Action (right)**
   - Cards appear as the call progresses
   - Each card includes type, confidence, and citation
   - “Why?” opens the reasoning trace
   - Operator can **Accept** or **Dismiss** (logged)

Also available:
- **Management view** (modal): supervisor/compliance analytics tables
- **Architecture view** (modal): clickable architecture explainer (links depend on configured workspace IDs)
- **Persona lens** (“View as”): dims/spotlights panels for different stakeholders
- **Ask the assistant**: operator-initiated Q&A with citations

---

## The four scenarios (what each proves)

These are scripted calls designed to demonstrate distinct behaviors:

1. **Service failure / SLA breach**
   - Proves: context-aware behavior (no tone-deaf selling), cited coverage answers

2. **Clean product moment**
   - Proves: eligibility + propensity grounded in Customer 360 history (not just the current call)

3. **Financial hardship disclosure (hero scenario)**
   - Proves: vulnerability detection + **show-with-warning** product advisory + audit trail  
   - Key message: **AI advises, human decides, both are logged**

4. **Fraud indicators**
   - Proves: internal fraud signals + referral logic without tipping off the customer

---

# 5-minute demo script / talk track (what to show + what to say)

## 0:00–0:30 — Set the frame (one platform, two latencies)
**Show:** App landing screen with call selector and three-column layout.

**Say:**
- “This is an insurance claims call-centre console running as a Databricks App.”
- “As the call progresses, Databricks turns each utterance into governed signals and a cited next-best-action card—while the same data lands in the lakehouse for analytics seconds later.”

**Value to emphasize:** Consolidates real-time assistance + analytics on one governed platform (Unity Catalog).

---

## 0:30–1:30 — Start Scenario 3 (the strongest compliance moment)
**Do:** Select the **hardship** scenario and press **Start call**.

**Show:** Customer 360 panel begins as **Unverified caller** with identity capture fields.

**Say:**
- “Notice we intentionally show *nothing personal* until identity verification is complete—mirrors real operations and reduces risk.”
- “As the caller provides name/postcode/address, the console confirms identity and then loads the full Customer 360.”

**Value to emphasize:** Faster resolution and better CX by eliminating repetition; governance-by-design.

---

## 1:30–2:30 — “It already knows her”: C360 + cross-channel history
**Show:** Customer 360 fills in (policies, open claim, prior interactions). Interaction history shows cross-channel timeline.

**Say:**
- “This is the ‘it already knows me’ moment: policies, open claims, and a stitched interaction timeline across channels.”
- “Handlers don’t swivel-chair between systems; the context is already here.”

**Value to emphasize:** Reduced handle time, improved first-contact resolution, consistent service.

---

## 2:30–3:30 — Vulnerability detection + guardrailed advisory (Consumer Duty proof)
**Wait for:** The customer mentions job loss / arrears.

**Show:** Vulnerability flag appears in the transcript header; a risk prompt may appear.

**Say:**
- “The system detects vulnerability signals in the conversation and flags them in real time.”
- “Now watch what happens when the customer asks a renewal/cover question—this is where compliance matters.”

**Then show:** A product suggestion appears **with an advisory warning** (show-with-warning).

**Say:**
- “The AI doesn’t silently suppress; it shows the recommendation *with a prominent warning* so the human stays in control.”
- “This is designed for auditability: we can prove what the handler was shown and what they decided.”

**Value to emphasize:** Explainable, auditable AI aligned to Consumer Duty-style requirements.

---

## 3:30–4:15 — Open “Why?” reasoning trace, then dismiss
**Do:** Click **Why?** on the card.

**Show:** Reasoning trace: candidates, scores, guardrails fired.

**Say:**
- “This is transparency: you can see what options were considered and which guardrails fired.”
- “Now I’ll dismiss it—AI advised, human decided.”

**Do:** Click **Dismiss**.

**Value to emphasize:** Human-in-the-loop with a durable audit trail.

---

## 4:15–4:45 — Management view: prove audit + analytics on the same data
**Do:** Open **Management view**.

**Show:** Guardrail audit / suggestion effectiveness / latency / call summary tables.

**Say:**
- “Seconds later, supervisors and compliance see the same events as analytics—no separate system, no ETL.”
- “Here’s the guardrail audit: it shows the warning fired and the operator action.”

**Value to emphasize:** Operational + compliance reporting from the same governed Gold layer.

---

## 4:45–5:00 — Ask-the-assistant (grounded Q&A with citations)
**Do:** In “Ask the assistant”, ask a coverage question (illustrative example):  
- “Is trace and access covered and what is the limit?”

**Show:** Answer with citations to clauses.

**Say:**
- “This is grounded Q&A: it cites the exact clause it used. The handler gets fast, reliable answers without guessing.”

**Value to emphasize:** Reduced errors, consistent answers, and defensible outcomes.

---

## Optional 60-second add-on (if you have time): Scenario 2 contrast
**Do:** Reset → run the “clean product moment” scenario briefly.

**Say:**
- “Same engine, opposite behavior: no vulnerability flags, so product recommendations can surface normally—grounded in the customer’s history.”

---

# Platform mapping (what to mention if asked “how is this built?”)

## Data + governance
- **Delta Lake** tables organized as Bronze/Silver/Gold
- **Unity Catalog** governs access and supports lineage across the pipeline

## AI enrichment + orchestration
- **Foundation Model APIs** for:
  - per-utterance classification (intent, sentiment, risk signals)
  - recommendation generation
- **Rules-based NBA decision engine**:
  - ranks candidates
  - applies guardrails (confidence, compliance, vulnerability advisory, context, fatigue, channel fit)
  - emits a reasoning trace and audit rows

## Grounding (RAG)
- **Vector Search** over clause-level chunks of policy wordings and playbooks
- Cards and answers include **citations** (document + clause)

## Serving + apps
- **Databricks Apps** hosts the operator console
- **Lakebase** can serve low-latency read models (optional; app falls back to Delta)

## Analytics
- **Lakeview** dashboards over Gold views
- **Genie** space for natural-language Q&A over the same governed data

---

# Honest limitations (say them plainly if challenged)

- **Replay-driven “live” experience**: the call is replayed from scripted transcripts for repeatability; the AI enrichment and recommendations are real.
- **Latency**: recommendation decisions can take several seconds on turns that require retrieval + generation; agents are not fully parallelized in the batch/replay pipeline.
- **Streaming variant exists**: a Structured Streaming implementation is present, but the console is not wired to it by default and continuous triggers are constrained on serverless.
- **Audio transcription is optional**: the demo ships without audio; `ai_transcribe` is showcased only if you provide synthetic audio clips and the workspace has the feature enabled.

---

# Presenter checklist (pre-demo)

- Confirm the app loads and can query the configured SQL warehouse.
- Ensure the pipeline has been run so Silver/Gold tables contain enrichment and recommendations.
- If you tuned thresholds/guardrails, run the provided health check script (functionally: it asserts each scenario still produces the intended hero moments).
- If using Lakebase, confirm it’s reachable; otherwise rely on the Delta fallback (the app indicates which source served the profile/timeline).

---

## Suggested close (10 seconds)
“Databricks is the only platform in this flow: ingestion, governance, LLM inference, retrieval, serving, apps, and BI. That’s why you can help the handler *in the moment* and still have analytics and auditability *seconds later*—without stitching together five vendors.”