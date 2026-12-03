# Business value

**One line:** A live insurance claims call-centre console on Databricks that turns each
spoken utterance into Customer 360 context, real-time sentiment, and cited, guardrailed
next-best-action for the handler — while the same data feeds Genie and dashboards for
supervisors.

> For the end-to-end storyline (a call start to finish, by persona), see
> **[the story](docs/NARRATIVE.md)**.

## The problem

Contact centres lose time and trust to three things: customers repeating themselves,
handlers hunting for policy answers mid-call, and compliance risk when AI suggestions
aren't explainable or safe. Analytics usually arrives a week late, in a separate system.

## What this demonstrates

A single governed platform that does the real-time *and* the analytical loop at once:

- **Instant context** — identity is verified on the call, then the full Customer 360 and
  cross-channel journey appear. The "it already knows me" moment. *(74% of customers are
  frustrated by repeating themselves.)*
- **Live assistance** — specialist agents enrich every utterance; a rules-based engine
  surfaces one cited next-best-action card with a confidence score and a "Why?" trace.
- **Governed by design** — six guardrails (confidence, compliance, vulnerability advisory,
  context, fatigue, channel-fit) decide what the handler may see; every decision is logged.
  *(95% of consumers expect AI decisions to be explainable — here each one is.)*
- **Real-time analytics** — the same enriched stream lands in the lakehouse, so supervisors
  ask Genie in plain English and read Lakeview dashboards seconds later.

## Who it serves (personas)

| Persona | Value |
|---|---|
| **Call handler** | Less after-call work, faster first-contact resolution, answers cited not guessed |
| **Call-centre manager** | Live ops view: volume, sentiment, complaint flags, team performance |
| **Compliance officer** | Consumer-Duty evidence: vulnerability flags with PII masked by `ai_mask`, guardrail audit |
| **Customer insights / CX** | Sentiment ↔ product issues ↔ outcomes on one stream |
| **CDO** | One governed platform (Lakehouse → Lakebase serving, Unity Catalog lineage) |
| **Data / ML engineer** | Prebuilt agents, provisionless Foundation Model APIs, `ai_*` SQL functions |

## Mapped to Zendesk CX 2026 trends

Instant resolution · memory-rich personalization · multimodal (voice→text via
`ai_transcribe`) · promptable analytics (Genie) · AI transparency (reasoning trace +
guardrail audit).

## Measured outcomes (demo scale)

4 scenarios · 243 utterances · 18 cited action cards · vulnerability advisory shown and
logged once · fraud signals clustered to a referral — with scenario 1 correctly showing
**no** product pitch during a service failure (the context guardrail working).
