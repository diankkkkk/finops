# Claims Call Centre (Insurance) — Business Value

## Executive summary (what this demo is)
This demo shows how an insurer can run **real-time call handling assistance** and **near-real-time analytics** on a single Databricks platform.

As a claims call progresses, a live operator console turns each utterance into:
- **Verified Customer 360 context** (only revealed after identity checks),
- **Sentiment + intent + risk signals** (vulnerability and fraud indicators),
- **Cited, guardrailed next-best-action (NBA) cards** for the handler, with an inspectable “Why?” reasoning trace.

At the same time, the same enriched data lands in the **lakehouse** for supervisors and compliance to query with **AI/BI Genie** and monitor via **Lakeview dashboards**.

All data is **synthetic** and the insurer is **fictional**.

---

## Business context (insurance call centre / claims operations)
### The customer pain this addresses
Insurance contact centres—especially claims—struggle with three recurring problems:

1. **Customers repeat themselves**
   - Context is fragmented across claims systems, policy documents, CRM notes, and prior interactions (calls, emails, portal activity).
   - Handlers waste time reconstructing history while the customer waits.

2. **Handlers hunt for answers mid-call**
   - Coverage questions (“am I covered?”, “what’s the limit?”, “what happens next?”) force handlers to search policy wording or rely on memory.
   - This increases handle time and creates inconsistency and errors.

3. **Compliance and conduct risk with AI**
   - If AI suggestions are not grounded, explainable, and auditable, they create regulatory exposure—especially around **vulnerability** (e.g., financial hardship) and **fraud handling** (signals must not be disclosed to the customer).

4. **Analytics arrives too late**
   - Traditional speech analytics and QA processes often operate on a delay (days/weeks), and in separate tools from where work happens.
   - Supervisors and compliance teams can’t act quickly on emerging issues.

### Where this fits in the sub-industry
This is targeted at **P&C / general insurance**, specifically **home insurance claims** contact centres. The patterns generalize to other lines (motor, travel, health claims) where:
- policy interpretation matters,
- vulnerability and fraud signals must be handled carefully,
- operational oversight and auditability are critical.

---

## Target personas (who benefits)
This demo is designed to “land” with a whole room, not just one stakeholder:

- **Call handler / claims agent**
  - Needs fast, accurate answers and less after-call work.
- **Call centre manager / operations lead**
  - Needs live visibility into call drivers, sentiment, escalations, and agent performance.
- **Compliance / conduct risk**
  - Needs evidence of fair treatment (e.g., vulnerability handling) and an audit trail of AI influence.
- **Customer insights / CX**
  - Wants to connect sentiment and topics to outcomes quickly.
- **Chief Data Officer / platform owner**
  - Wants one governed platform rather than multiple point solutions and data silos.
- **Data / ML engineer**
  - Wants a repeatable, governed pattern for RAG + agents + analytics without bespoke infrastructure.

---

## The demo narrative (how the story unfolds)
### “One platform, two latencies”
The narrative is intentionally built around a single operational moment (a call) and two consumption paths:

1. **In-the-moment assistance (operator console)**
   - A **Databricks App** provides the handler UI: Customer 360, transcript, sentiment, risk flags, and NBA cards.
   - NBA cards include **confidence**, **citations**, and a **reasoning trace** (“Why?”).

2. **Seconds-later analytics (supervisor + compliance)**
   - The same enriched data is written to **Delta tables** and exposed through:
     - **Lakeview dashboards** for operational monitoring
     - **AI/BI Genie** for natural-language Q&A over governed data

### The “it already knows me” moment (identity gating)
A key narrative beat is that the console starts with an **unverified caller** state. Only after the caller provides identity factors (e.g., name/postcode/address) does the console reveal the full Customer 360 and interaction history. This mirrors real-world controls and makes the reveal meaningful.

### Four scenarios, each proving a different business point
The demo includes four scripted home-insurance calls, each designed to demonstrate a distinct operational/compliance outcome:

1. **Service failure / SLA breach**
   - Shows continuity and empathy support, and demonstrates that the system can suppress inappropriate product pitching during a service failure.

2. **Coverage + appropriate product moment**
   - Shows a product recommendation grounded in the customer’s prior history (not just the current call), demonstrating personalization and relevance.

3. **Financial hardship disclosure (vulnerability)**
   - The system flags vulnerability and applies a **show-with-warning** approach for any product suggestion:
     - AI advises caution visibly,
     - the handler decides,
     - the decision is logged for audit.

4. **Fraud indicators**
   - Fraud signals accumulate internally and guide the handler procedurally.
   - The customer must not be able to detect that a fraud signal fired; the demo reflects this principle.

---

## Business value (what changes for the insurer)
### 1) Faster, more consistent resolution
- Handlers get **cited answers** (grounded in policy wording / playbooks) rather than improvising.
- Reduces time spent searching documents and reduces variability between agents.

**Concrete demo outcome:** action cards cite specific clauses and provide a confidence score, reinforcing “not invented” guidance.

### 2) Reduced repeat contacts and improved customer experience
- Customer 360 and cross-channel history appear immediately after verification.
- The handler can acknowledge prior interactions and avoid re-asking questions.

**Concrete demo outcome:** the interaction timeline shows prior calls/emails/portal events stitched into a single journey.

### 3) Compliance-by-design for regulated interactions
- The NBA engine applies explicit **guardrails** (e.g., confidence thresholds, vulnerability advisory, context suppression).
- Every decision is logged, including guardrail firings and operator actions (accept/dismiss).

**Concrete demo outcome:** vulnerability warnings are visible and auditable, supporting Consumer Duty-style evidence.

### 4) Earlier risk detection without operational disruption
- Vulnerability and fraud signals are detected from the transcript and surfaced as internal guidance.
- Fraud handling is procedural and non-accusatory; vulnerability handling prioritizes support actions.

**Concrete demo outcome:** fraud indicators cluster to a referral threshold; vulnerability triggers support guidance and warning behavior.

### 5) Operational insight in seconds, not weeks
- Supervisors can query what just happened using **Genie** and monitor trends in **Lakeview**.
- This closes the loop between frontline operations and analytics without exporting data to separate tools.

**Concrete demo outcome:** dashboards and Genie operate over the same Gold-layer views used for reporting and audit.

---

## Databricks products showcased (and why they matter)
This solution is described in Databricks-native building blocks:

- **Databricks Apps**
  - Hosts the operator console (web UI + API backend) as a governed application.

- **Unity Catalog**
  - Governs the lakehouse tables and supports end-to-end control and auditability.
  - (The demo emphasizes governance; it does not introduce custom governance features beyond what’s implemented.)

- **Delta Lake (Bronze/Silver/Gold pattern)**
  - Bronze: raw utterances
  - Silver: enriched utterances (intent/sentiment/risk)
  - Gold: recommendation queue, decision trace, guardrail audit, and analytics views

- **Foundation Model APIs (served models)**
  - Used for per-utterance enrichment and for higher-reasoning tasks (e.g., coverage Q&A and NBA wording).

- **Vector Search**
  - Provides grounded retrieval over policy wordings and internal playbooks, enabling clause-level citations.

- **AI/BI Genie**
  - Enables natural-language questions over curated analytics views.

- **Lakeview dashboards**
  - Provides supervisor/compliance/manager views over the same governed data.

- **Lakebase (optional)**
  - Demonstrates an OLTP serving layer for low-latency reads (with fallback to lakehouse reads if unavailable).
  - Important note: the repo explicitly calls this optional and documents constraints; it is not required for the demo to run.

---

## What this demo is *not* (explicit limitations)
To keep this reference reusable and honest:

- **Not live telephony integration**: calls are replayed from scripted transcripts for repeatability.
- **Not guaranteed sub-2s end-to-end decision latency**: the repo documents that agent calls are sequential and can take several seconds; parallelization is identified as a future optimization and is **not implemented**.
- **Not dependent on real audio**: audio is optional; the repo includes a manifest and a path to demonstrate transcription via SQL, but ships with no audio clips.
- **Not CustomerLake-based identity resolution**: the repo describes CustomerLake as a Phase 2 concept; it is not implemented here.

---

## The concrete outcome (demo-scale proof points)
At demo scale, the solution demonstrates:
- Multiple calls replayed end-to-end with per-utterance enrichment
- A controlled number of NBA cards (tuned to avoid noise)
- At least one scenario where a **vulnerability advisory** is shown and logged
- At least one scenario where **fraud indicators** accumulate into an internal referral signal
- Supervisor/compliance visibility via dashboards and Genie over the same governed data

---

## Why this matters now (positioning)
Insurance leaders are being pushed to improve:
- **speed and quality of claims handling**,  
- **customer experience**,  
- **regulatory defensibility**, and  
- **operational efficiency**,  

while also reducing vendor sprawl.

This demo positions Databricks as the platform where:
- real-time assistance,
- governed AI,
- and analytics

run together on one foundation—without stitching multiple systems into a fragile pipeline.