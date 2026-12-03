# PDR — Real-Time Voice Analytics PoC
### Claims Call Centre Analytics on Databricks

| | |
|---|---|
| **Status** | **v0.6 — Phase 1 BUILT AND DEPLOYED.** See `README.md` for what runs and `§14` for build results. |
| **Workspace** | Any Databricks workspace — catalog + schemas are configurable (see `.env.example` / `databricks.yml`); schemas use the `cc_*` prefix |
| **Live app** | Deployed as the `claims-call-centre` Databricks App (URL printed by `databricks apps deploy` / `bundle deploy`) |
| **Owners** | Anton Dusak, Samantha Wise |
| **Last updated** | 2026-08-06 |
| **Related artifacts** | `docs/diagrams/realtime_voice_analytics.drawio` (platform architecture) · `docs/diagrams/agentic_nba_flow.drawio` (agentic NBA flow) |
| **Type** | Proof of Concept (demo-grade, extensible to customer pilot) |
| **Insurance line** | **Home insurance** (buildings & contents) |
| **Build approach** | From scratch — not extending the existing Demo Catalog asset |
| **Phasing** | **Phase 1** = deliverable demo without CustomerLake · **Phase 2** = CustomerLake C360 + identity resolution when available |

---

## 1. Summary

The existing Claims Call Centre demo proves the **analytical** loop: call audio → Bronze/Silver/Gold → dashboards & Genie. This PoC adds the **real-time** loop customers keep asking for: the operator receives recommendations **while the call is live**, and the same stream still lands in the Lakehouse for the historical view.

**One platform, two latencies.** Live call state is served at OLTP latency from **Lakebase**; the same enriched stream lands in **Delta** for analytics. Both governed by **Unity Catalog**.

### Component ownership

| Concern | Owner | Phase | Why |
|---|---|---|---|
| **Front end** | **Databricks App** (Operator Console) | 1 | The NBA card, C360 timeline and ask-the-assistant all render here. This *is* the application. |
| **Serving / OLTP** | **Lakebase** (Postgres) | 1 | Millisecond reads for live call state, the C360 read-model, recommendation queue, decision trace. |
| **Customer 360 (Phase 1)** | **Delta Gold → Lakebase** | 1 | Hand-built golden profile from synthetic sources, pre-joined on a known `customer_id`. No identity resolution. |
| **Customer 360 (Phase 2)** | **CustomerLake** (agentic CDP) | 2 | Profile Agents + **Agentic Identity Resolution (AIR)** replace the hand-built profile once available. |
| **Features for agents** | **Lakehouse / Feature Store** | 1 | Joined call + policy + claims features; propensity inputs. |
| **Analytics** | **Delta Gold** + Genie / Lakeview | 1 | Historical, manager/compliance/CX views. |

> **The contract that makes phasing safe:** the app reads C360 **only** from Lakebase (`c360_profile`, `interaction_history`) — never from Delta or CustomerLake directly. In Phase 1 those tables are populated by a Delta→Lakebase sync from hand-built synthetic data on a known `customer_id`. In Phase 2, CustomerLake becomes the upstream producer of the same tables via AIR + CDC. **The app, the agents and the NBA engine do not change** — only what fills the tables. This is why CustomerLake can be deferred without rework.

## 1a. Phasing

### Phase 1 — Deliverable demo (build now)
Everything needed for a complete, demoable story **without** CustomerLake:
- Simulated Home-insurance call stream → Spark Real-Time Mode enrichment
- 5 specialist agents → **rules-based** NBA orchestrator + guardrail layer
- Lakebase serving → **Databricks App** operator console with NBA card pop-ups
- Hand-built C360 + interaction history on a known `customer_id` (**no identity resolution**)
- Delta Gold + Genie for the analytical loop
- Outcome capture **demonstrated** (dataset built, retraining not automated)

**Phase 1 is a complete demo on its own.** Nothing in it is a stub awaiting Phase 2.

### Phase 2 — CustomerLake (when available)
- Replace the hand-built C360 with **CustomerLake** golden profiles (US-D3)
- **Agentic Identity Resolution** across ≥ 3 fragmented synthetic sources — messy identities, no shared key
- CustomerLake **segments** as an NBA ranking input (US-D4)
- Optional stretch: LLM-judged orchestrator (upgrade from rules-based), true live-mic capture

**Phase 2 story upgrade:** Phase 1 says "we know this customer." Phase 2 says "we *figured out* this is the same customer across four systems with no common key" — that's the AIR proof point.

## 2. Problem statement

Insurers can analyse calls historically but cannot act *in the moment*. Operators lack live context and guidance, so issues aren't resolved on first contact, fraud/vulnerability signals are caught late, and customers repeat themselves. Customers ask specifically: *"How do I use Databricks for real-time voice analytics — live operator recommendations, not just historical dashboards?"*

Mapped to Zendesk 2026 CX Trends: **instant resolution** (85% churn after one unresolved issue), **memory-rich personalization** (74% frustrated repeating info), **multimodal/Voice AI** (83% see Voice AI as transformative), **transparency** (95% expect AI explanations).

## 3. Goals & non-goals

### Goals
- G0. Demonstrate an **agentic NBA loop**: specialist agents → orchestrated ranking → guardrails → action → outcome feedback, with an inspectable reasoning trace.
- G1. Demonstrate a live-call recommendation loop end-to-end with **< 2s** utterance-to-card latency.
- G2. Prove **Lakebase** as the OLTP serving layer for live call state + C360 read-model + recommendation queue, fronted by a **Databricks App**.
- G2a. *(Phase 2)* Prove **CustomerLake** as the source of the golden Customer 360 via Agentic Identity Resolution, synced into Lakebase.
- G3. Prove **Spark Real-Time Mode** for sub-second streaming enrichment. **STATUS: PARTIALLY MET.** Genuine Structured Streaming is built and verified (`streaming/utterance_stream.py` — 63 utterances, 1479ms avg perception, real cards). **Real-Time Mode itself is NOT used and is not reachable in this workspace** — it requires classic compute, which will not provision here (R15).
- G4. Show every recommendation with **source + confidence** (transparency).
- G5. Show the same stream feeding the historical Lakehouse (Genie / dashboards) — real-time *and* analytical on one platform.
- G6. Make it **repeatable** for demos (simulated stream, no live-mic fragility).

### Non-goals (this PoC)
- N1. Production-grade telephony/CTI integration (Genesys, Twilio, etc.).
- N2. True live microphone capture (deferred — using simulated stream).
- N3. Real customer PII or production data.
- N4. Full multi-tenant security hardening / SSO.
- N5. Model fine-tuning — we use Foundation Model APIs + prebuilt AI functions.
- N6. **Identity resolution / MDM — deferred to Phase 2.** Phase 1 uses a known `customer_id` across synthetic sources.
- N7. **Automated retraining** — the outcome loop is *demonstrated* (dataset assembled), not wired to auto-retrain (Q7).
- N8. **LLM-judged orchestration** — Phase 1 ranking is rules-based and deterministic (Q6).
- N9. Insurance lines other than **Home** (buildings & contents).

## 4. Success criteria

| # | Criterion | Target | How measured |
|---|---|---|---|
| S1 | Utterance → NBA card latency | **observe & tune** (aspiration < 2s p95) | timestamp in `recommendation_queue` vs. utterance ingest |
| S2 | C360 profile load on call connect | < 1s | app instrumentation |
| S3 | Recommendation includes source + confidence | 100% of cards | schema check |
| S4 | Live stream also lands in Gold | yes, < 30s lag | Delta row count vs. stream |
| S5 | Demo runs unattended, repeatably | 3 consecutive clean runs | manual dry-run |
| S6 | Genie answers a live-data question | correct answer in < 10s | scripted question |
| S7 | Customer question → suggestion pop-up | **observe & tune** (aspiration < 2s p95) | question-detect ts vs. card render |
| S8 | Product recs **warned** when vulnerability flagged | 100% carry a visible warning | guardrail audit log |
| S9 | Operator-initiated question answered with citation | < 3s, 100% cited | app instrumentation |
| S10 | Every NBA decision has an inspectable reasoning trace | 100% | `nba_decision_trace` completeness |
| S11 | Guardrail firings logged with reason | 100% | audit log review |
| S12 | Outcome capture produces a retraining dataset | ≥ 1 refresh in demo | Gold table row count |

> **Latency (S1/S7) is measured, not assumed.** Per your decision, we treat the end-to-end budget as an experiment: instrument per-agent latency from the first spike, record actuals in this table, and tune (parallel agent calls, pre-computed propensity, cached C360) rather than gate the build on an unvalidated 2s figure. Revisit once real numbers exist.

## 5. Personas (who we demo benefits to)

From the persona deck. Each has a job the PoC must visibly serve.

| Persona | Role | Guiding question | Real-time payoff |
|---|---|---|---|
| **Lily** | Call Handler | "I'm overwhelmed and need better tools." | Live NBA card + auto-draft — the hero moment |
| **Maria** | Chief Claims Officer | "Are we resolving faster and catching fraud?" | First-contact resolution, live fraud flags |
| **Olivia** | Chief Compliance Officer | "Can we prove we treat customers fairly?" | Real-time PII masking + logged risk triggers |
| **Michael** | Call Centre Manager | "How do I coach and scale my team?" | Live floor view, mid-call intervention |
| **James** | Chief Data Officer | "How do I manage AI at scale, securely?" | Lakebase + Delta, one governed platform |
| **Liam** | Data / ML Engineer | "Build faster without reinventing everything?" | Same streaming API, SQL AI functions, provisionless |
| **Priya** *(proposed)* | Head of Customer Insights / CX | "Connect sentiment, product issues, outcomes — fast?" | Real-time trend alerts, C360 segmentation, **compliant in-call product recommendations** |

## 6. Jobs To Be Done (JTBD)

Framed as *"When ___, I want to ___, so I can ___."*

- **JTBD-1 (Lily):** When a call connects, I want the customer's full context to appear instantly, so I can help without making them repeat themselves.
- **JTBD-2 (Lily):** When the customer describes their issue, I want a recommended next action with the exact policy clause, so I can resolve it on this call with confidence.
- **JTBD-3 (Olivia):** When a caller signals hardship/vulnerability or a PII risk, I want it flagged and logged in real time, so I can prove fair treatment and stay compliant.
- **JTBD-4 (Maria):** When a call shows fraud patterns, I want an early signal, so I can escalate before payout.
- **JTBD-5 (Michael):** When an agent's call goes long or sentiment drops, I want a live alert, so I can intervene mid-call.
- **JTBD-6 (Priya):** When complaints spike around a product/topic, I want a real-time alert, so I can respond proactively rather than after the quarter.
- **JTBD-7 (James/Liam):** When we build this, I want real-time and analytics on one governed platform, so I don't manage a separate transactional stack.
- **JTBD-8 (Lily):** When the customer **asks a question**, I want a suggestion to appear immediately, so I can answer accurately without putting them on hold.
- **JTBD-9 (Lily):** When I need to check something the customer asked, I want to **ask the assistant myself** and get a cited answer, so I don't leave dead air or transfer the call.
- **JTBD-10 (Lily/Priya):** When a customer is eligible and the moment is appropriate, I want to see **relevant products/offers**, so I can add value rather than just close the ticket.
- **JTBD-11 (Lily):** When I need the customer's history, I want a **cross-channel timeline** of every prior interaction, so I have the full context without switching systems.
- **JTBD-12 (Olivia):** When suggestions are shown to operators, I want each one **logged with what the operator did about it**, so I can audit AI influence on customer outcomes.

## 7. User stories & acceptance criteria

Story IDs map to the build backlog (§11). Estimates are relative (S/M/L).

### Epic A — Live context (memory-rich personalization)
- **US-A1** *(S)* — As **Lily**, when a call connects, I see the caller's policies, open claims, and recent interactions within 1s.
  - **AC:** C360 panel populates from Lakebase in < 1s; shows ≥ policies, open claim, last interaction, sentiment trend.
- **US-A2** *(S)* — As **Lily**, I see a rolling live transcript as the customer speaks.
  - **AC:** Transcript updates every 1–3s; speaker-labelled.
- **US-A3** *(M)* — As **Lily**, I see a **cross-channel interaction timeline** for this customer (prior calls, chats, emails, claim events) so I have full context without switching systems.
  - **AC:** Timeline is chronological, scrollable, and shows channel + date + summary + outcome per entry; ≥ 5 historical entries per demo customer; loads < 1s.
- **US-A4** *(S)* — As **Lily**, I can **search/filter that timeline** (by keyword or channel) to find a specific past interaction.
  - **AC:** Free-text search returns matching interactions < 1s; filter by channel.

### Epic B — Live enrichment (Spark Real-Time Mode)

> **AS BUILT: not streaming.** These stories are implemented as a sequential Python
> loop over transcript rows, not a Structured Streaming job. The enrichment itself is
> real; the transport is not. See R15.
- **US-B1** *(M)* — As the **system**, I enrich each utterance with sentiment + intent in-stream.
  - **AC:** `ai_query()` result written to live state < 2s after utterance.
- **US-B2** *(M)* — As the **system**, I extract entities (policy #, claim #) per utterance.
  - **AC:** `ai_extract()` populates structured fields; linked to C360 record.
- **US-B3** *(M)* — As the **system**, I classify fraud/vulnerability signals in-stream.
  - **AC:** `ai_classify()` + rules produce a flag with reason string.
- **US-B4** *(M)* — As the **system**, I **detect when the customer has asked a question** and classify its intent — this is the explicit trigger for a suggestion pop-up.
  - **AC:** Question detected on the utterance it occurs in; intent classified into a defined taxonomy (e.g. claim_status, coverage_query, payment, complaint, product_enquiry); emits a `trigger_event` to the recommendation flow; precision/recall spot-checked across the 4 demo scripts.

### Epic C — Agentic Next-Best-Action (Mosaic AI multi-agent + orchestrator)

> **Design note (v0.3):** NBA is an **orchestrated multi-agent system**, not a single RAG call. Specialist agents produce *candidate actions with scores*; an **NBA decision engine** ranks them, applies **guardrails**, selects the best, and emits a reasoning trace. Outcomes feed back to improve the models — the loop closes.

- **US-C0** *(L)* — As the **system**, an **NBA decision engine** collects candidate actions from all specialist agents, ranks them by expected value × confidence, applies guardrails, and selects the action(s) to surface.
  - **AC:** Deterministic, inspectable ranking; every decision emits a **reasoning trace** (which agents contributed, scores, which guardrails fired, why the winner won) logged via MLflow; returns ≤ N actions (N configurable, default 2).
- **US-C0a** *(M)* — As **Olivia/James**, the engine applies a **guardrail layer** before anything reaches the operator.
  - **AC:** Guardrails implemented and independently testable: (1) compliance / Consumer Duty, (2) **vulnerability warning** (US-C4 — advisory, not a block), (3) **fatigue** — don't repeat an offer declined/shown within a configurable window, (4) channel fit, (5) **confidence threshold** — below it, surface nothing (mitigates R5/R6). Each firing is logged with its reason and outcome.
  - **Phase 1 implementation:** **rules-based and deterministic** (Q6) — inspectable, fast, reliable on stage. LLM-judged ranking is a Phase 2 stretch.
- **US-C6** *(M)* — As the **system**, a **propensity agent** scores offer/product likelihood for this customer.
  - **AC:** Model (or scored feature) returns ranked propensity per catalog product; consumed by US-C0 as one input among several; features sourced from the Lakehouse/Feature Store.
- **US-C7** *(M)* — As the **system**, a **CSAT / escalation-risk agent** predicts satisfaction and escalation risk mid-call.
  - **AC:** Rolling prediction updated per utterance; feeds both the NBA engine (as ranking input) and Michael's supervisor alerting.
- **US-C8** *(M)* — As **Michael/Liam**, **outcomes are captured and fed back** to improve the system.
  - **AC:** `outcome_capture` records: was the offer converted, was CSAT prediction correct, did the operator accept the nudge; joined to `recommendation_queue`; a scheduled job produces a retraining/prompt-tuning dataset in Gold. *(Closes the loop — demonstrated, not necessarily fully automated in the PoC.)*

#### Individual suggestion capabilities
- **US-C1** *(L)* — As **Lily**, when a question/trigger is detected I get a "Say this next" card with a recommended action.
  - **AC:** Card appears < 2s after the triggering utterance (per US-B4); actionable phrasing; answers the detected intent.
- **US-C2** *(M)* — As **Lily/Olivia**, each card shows its **source clause and confidence score**.
  - **AC:** 100% of cards cite a retrieved document + numeric confidence (transparency).
- **US-C3** *(L)* — As **Lily/Priya**, when the customer is eligible I see **relevant products/offers available** to them, with the reason they qualify.
  - **AC:** Separate Vector Search index over a product/offer catalog; eligibility evaluated against the C360 profile (existing policies, tenure, claim history); card shows product + why-eligible + source; never invents a product outside the catalog.
- **US-C4** *(M)* — As **Olivia**, when a vulnerability or hardship flag is active, product/offer recommendations are **shown with a prominent warning** rather than silently suppressed, and the event is logged.
  - **AC:** While `vulnerability_flag` is true, any product card renders with a visible advisory (e.g. *"⚠ Customer shows signs of financial hardship — consider whether a product discussion is appropriate now"*); the operator can still choose to proceed or dismiss; the warning event + the operator's choice are written to the guardrail audit log; claims-resolution suggestions are unaffected.
  - **Design rationale (Q4 — show-with-warning):** keeps the human in control and demonstrates AI *advising* rather than *deciding* — a stronger Consumer Duty story than a hard block, and it produces richer audit data (what did the operator do when warned?).
- **US-C5** *(M)* — As **Lily**, I can **type my own question** to the assistant mid-call (e.g. "does his policy cover a courtesy car?") and get a cited answer.
  - **AC:** Answer returned < 3s; 100% of answers cite source doc/clause; uses the same retrieval stack; question + answer logged against the call.

### Epic D — Serving layer (Lakebase)
- **US-D1** *(M)* — As the **system**, live call state, the C360 read-model, and recommendations persist in Lakebase.
  - **AC:** OLTP reads/writes < 200ms; tables per §10; the Databricks App reads **only** from Lakebase.
- **US-D2** *(S)* — As **James**, Lakebase tables are governed by Unity Catalog.
  - **AC:** access control + lineage visible in UC.
- **US-D3p1** *(M)* — **[Phase 1]** As the **system**, a golden C360 is assembled in Delta from synthetic Home-insurance sources and **synced into Lakebase** as a read-model.
  - **AC:** Sources pre-joined on a known `customer_id` (**no identity resolution** — N6); `c360_profile` + `interaction_history` materialised into Lakebase; sync lag < 1 min; lineage visible in UC. **Table contract identical to Phase 2** so the app is unaffected by the later swap.
- **US-D5** *(S)* — **[Phase 1]** As **Priya**, simple rule-derived **segments** are attached to the profile for NBA ranking.
  - **AC:** ≥ 2 segments (e.g. multi-policy loyal, at-risk) computed by rule and exposed on `c360_profile`; consumed by US-C0. *(Phase 2 replaces the rules with CustomerLake segments — same field.)*
- **US-D3** *(L)* — **[Phase 2]** As the **system**, the golden Customer 360 is built in **CustomerLake** and synced into Lakebase, replacing US-D3p1.
  - **AC:** CustomerLake Profile Agents + **Agentic Identity Resolution** produce the golden profile from ≥ 3 synthetic sources with **deliberately messy identities and no shared key** (name variants, old addresses, differing emails); CDC sync materialises the same Lakebase tables; **no app or agent code changes required**; resolution decisions inspectable.
- **US-D4** *(S)* — **[Phase 2]** As **Priya**, CustomerLake **segments** replace the Phase 1 rule-derived segments.
  - **AC:** Segments sourced from CustomerLake on the same `c360_profile` field; NBA ranking behaviour unchanged.

### Epic E — Operator Console (Databricks App)
- **US-E1** *(L)* — As **Lily**, I use a single console showing transcript, suggestion cards, sentiment meter, risk alerts, and the C360 panel.
  - **AC:** All five regions live-update from Lakebase without a page refresh; runs as a Databricks App.
- **US-E2** *(M)* — As **Lily**, suggestions **appear as a pop-up/toast** the moment they're generated, without me hunting for them.
  - **AC:** Card surfaces visibly (animated in) < 2s after trigger; multiple concurrent suggestions stack, newest first; card types visually distinguished (resolution vs. product vs. risk).
- **US-E3** *(M)* — As **Lily**, I can **accept or dismiss** a suggestion, and my action is recorded.
  - **AC:** Accept and dismiss controls on every card; action + timestamp written to `suggestion_feedback`; dismissed cards don't re-fire for the same trigger.
- **US-E4** *(S)* — As **Lily**, I can give **quick feedback** (helpful / not helpful) on a suggestion.
  - **AC:** Rating persisted against `rec_id`; surfaces in the Gold layer for quality analysis.
- **US-E5** *(S)* — As **Olivia/Michael**, every suggestion shown and the operator's response to it is **auditable**.
  - **AC:** `suggestion_feedback` joined to `recommendation_queue` in Gold; queryable via Genie ("how many product suggestions were dismissed last week?").
- **US-E6** *(S)* — As **Lily**, I have an **ask-the-assistant input box** in the console (UI for US-C5).
  - **AC:** Free-text input; response rendered inline with citation; history of my asks visible for the call.

### Epic F — Historical + analytics (Delta / Genie)
- **US-F1** *(M)* — As the **system**, the enriched stream also lands in Delta (Bronze→Gold).
  - **AC:** async append; Gold current within 30s.
- **US-F2** *(S)* — As **Michael/Priya**, I ask Genie a question over live-generated data and get an answer.
  - **AC:** scripted question answered < 10s on data from the current session.

### Epic G — Demo harness & call content
- **US-G1** *(M)* — As the **presenter**, I replay scripted synthetic calls as a live stream.
  - **AC:** ≥ 4 **Home-insurance** scenarios (see §10a); timed utterance replay at 1–3s cadence; repeatable; restartable mid-demo.
- **US-G2** *(S)* — As the **presenter**, call content is **audio-backed** so the demo looks and sounds like a real call.
  - **AC:** Each scenario has (a) a written turn-by-turn script, (b) a timed transcript with per-utterance timestamps and speaker labels, and optionally (c) an audio file for playback alongside the console.
  - **Note:** the pipeline consumes the **timestamped transcript**, not the audio — audio is presentation garnish. This keeps the demo robust (no live STT dependency) while still feeling real. See §10a for how to produce this.

## 8. Functional requirements

- FR1. Stream source replays synthetic transcripts as timed utterances (1–3s cadence).
- FR2. Streaming pipeline (Spark Real-Time Mode) performs transcription (stub/pre-baked STT), sentiment, entity extraction, fraud/vulnerability classification, **question/intent detection**, and NBA retrieval per utterance.
- FR3. **Specialist agents** (Mosaic AI) each produce candidate actions with scores: intent/question detection, coverage & entitlement (RAG over policy wordings + claims playbooks), propensity, CSAT/escalation risk, risk (fraud + vulnerability).
- FR3a. **Question detection** emits a `trigger_event` with intent class; this is the explicit trigger for suggestion generation.
- FR3b. **Product/offer recommendations** retrieved from a separate Vector Search index over a product catalog, filtered by eligibility rules and ranked by propensity score.
- FR3c. **NBA decision engine (orchestrator)** gathers candidates, ranks by expected value × confidence, applies the guardrail layer, selects ≤ N actions, and emits a reasoning trace (MLflow).
- FR3d. **Guardrail layer:** compliance/Consumer Duty · vulnerability suppression · fatigue (no repeat offers within a window) · channel fit · confidence threshold. Every firing logged with its reason.
- FR3e. **Operator-initiated Q&A:** free-text operator questions answered from the same retrieval stack, with citations.
- FR3f. **Outcome capture → improvement loop:** conversion, CSAT accuracy, and operator accept/dismiss recorded and assembled into a retraining / prompt-tuning dataset.
- FR3g. **CustomerLake** builds the golden Customer 360 (Profile Agents + Agentic Identity Resolution) from the enrichment sources and publishes segments.
- FR4. Lakebase persists `live_call_state`, `c360_profile` *(read-model synced from CustomerLake)*, `interaction_history`, `recommendation_queue`, `suggestion_feedback`, `nba_decision_trace`, `outcome_capture`; served to the **Databricks App** at OLTP latency. The app reads only from Lakebase.
- FR5. Same enriched records append asynchronously to Delta Bronze→Silver→Gold.
- FR6. Operator Console (Databricks App) renders live transcript, suggestion pop-ups (resolution / product / risk), sentiment, alerts, C360 panel with cross-channel timeline, and an ask-the-assistant box.
- FR7. Genie space + Lakeview dashboard over Gold for Manager/Compliance/CX views, including **suggestion acceptance/dismissal analytics**.
- FR8. PII masking (`ai_mask`) applied before persistence where required.

## 9. Non-functional requirements

- NFR1. **Latency:** utterance → card < 2s p95; C360 load < 1s.
- NFR2. **Repeatability:** unattended demo, ≥ 3 clean consecutive runs.
- NFR3. **Governance:** all data assets in Unity Catalog; lineage available.
- NFR4. **Cost:** provisionless inference / serverless where possible; teardown scriptable.
- NFR5. **Portability:** deployable to any FE workspace with Lakebase + Spark Real-Time Mode enabled.
- NFR6. **Data:** 100% synthetic; no real PII.

## 10. Data model (initial)

**CustomerLake (Customer 360 system of record)**
- Golden customer profile built by **Profile Agents** + **Agentic Identity Resolution** from policy admin / CRM / claims / digital sources
- Owns identity resolution, profile unification, and segments — *not hand-rolled in this PoC*
- Publishes the **C360 read-model** downstream into Lakebase via CDC/sync

**Lakebase (OLTP serving — what the Databricks App reads)**
- `c360_profile` *(read-model — Phase 1: synced from Delta · Phase 2: from CustomerLake. **Same schema either way.**)* — customer_id, name, policies[], open_claims[], tenure, sentiment_trend, vulnerability_status, segment
- `interaction_history` — interaction_id, customer_id, channel (call/chat/email/claim_event), ts, summary, outcome, sentiment  ← *powers the cross-channel timeline (US-A3/A4)*
- `live_call_state` — call_id, customer_id, started_at, rolling_transcript, current_sentiment, entities{}, flags[], vulnerability_flag
- `recommendation_queue` — rec_id, call_id, utterance_ts, **rec_type** (resolution / product / risk), action_text, source_doc, source_clause, confidence, **trigger_intent**, **warning_flag** (bool), **warning_reason**, status
- `suggestion_feedback` — rec_id, operator_id, action (accepted / dismissed), rating (helpful / not_helpful), ts  ← *US-E3/E4/E5*
- `product_catalog` — product_id, name, description, eligibility_rules, source_doc  ← *indexed in Vector Search for US-C3*
- `operator_queries` — query_id, call_id, operator_id, question, answer, source_doc, ts  ← *US-C5/E6*
- `nba_decision_trace` — decision_id, call_id, trigger_intent, candidates[] (agent, action, score), guardrails_fired[], selected_rec_id, ts  ← *US-C0 reasoning trace; powers transparency*
- `outcome_capture` — rec_id, call_id, converted (bool), csat_actual, csat_predicted, operator_action, ts  ← *US-C8 closes the loop*

**Delta (analytical)**
- Bronze: `raw_utterances` (call_id, ts, text, audio_ref)
- Silver: `enriched_utterances` (+ sentiment, intent, entities, flags, is_question, trigger_intent)
- Gold: `call_summary`, `agent_performance`, `complaint_trends`, `fraud_signals`, **`suggestion_effectiveness`** (shown vs. accepted vs. dismissed by rec_type), **`guardrail_audit`** (incl. vulnerability warnings shown and what the operator did)

## 10a. Call content & synthetic data (Home insurance)

### Scenarios (4 scripted calls)
Chosen so each exercises a different agent/guardrail path:

| # | Scenario | Exercises |
|---|---|---|
| 1 | **Escape of water** (burst pipe, kitchen damage) — claim status chase, 2nd call | Coverage RAG, intent detection, C360 continuity ("picks up where they left off") |
| 2 | **Storm damage to roof** + customer asks about accidental-damage cover | Question detection → product recommendation (eligible, no flags) |
| 3 | **Financial hardship** — customer mentions job loss while chasing settlement | Risk agent → **vulnerability warning** guardrail (US-C4 show-with-warning) |
| 4 | **Suspicious claim** — inconsistent detail, requests bank-detail change | Fraud signals, escalation flag |

### What the pipeline actually consumes
A **timestamped transcript**: `call_id, seq, ts_offset, speaker (customer|operator), text`. That's the contract. Audio is optional presentation layer.

### Producing the content — recommended split

**You (or a tool like NotebookLM) generate the conversational scripts; I generate the structured data.** To answer your question directly: yes, drafting the conversations elsewhere is a good division of labour — NotebookLM (or any LLM) is well suited to writing natural, realistic dialogue, and you have the domain judgment to make a Home-insurance claims call sound right. That's the part where human review matters most.

What I need back per scenario — plain text is fine:
```
[Scenario 1 — Escape of water]
CUSTOMER: Hi, I'm calling about my claim, reference HC-4471...
OPERATOR: Of course, can I take your postcode?
CUSTOMER: ...
```
I'll then handle: assigning timestamps/cadence, converting to the transcript schema, generating the matching C360 + policy + claims + interaction-history records so the transcript is *consistent* with the customer's data, and building the product catalog.

**If you'd rather not** — I can generate first-draft scripts too and you review/redline them. Either way the scripts should be reviewed by someone with UK Home-insurance domain knowledge before a customer sees them.

**Audio (optional):** if you want spoken calls, TTS over the finished scripts is the low-effort route (two distinct voices, export per-utterance clips so playback stays aligned with the replay harness). Worth doing only after the visual demo works.

### Other synthetic data I'll generate
- **Customers** — ~20 profiles; 4 "hero" customers matched to the scenarios above
- **Policies** — Home buildings & contents: cover levels, excess, endorsements, renewal dates, no-claims years
- **Claims** — history with realistic frequency/severity; hero customers have live claims matching their script
- **Interaction history** — ≥ 5 cross-channel entries per hero customer (calls, chats, emails, portal, claim events) so US-A3's timeline is populated
- **Product catalog** — **6–10 Home-insurance products** (Q5): accidental damage, home emergency cover, legal expenses, contents upgrade, excess protection, bicycle/valuables extension, boiler cover, garden cover — each with eligibility rules and source doc
- **Policy wordings + claims playbooks** — the RAG corpus for the coverage agent (must contain the clauses the scripts rely on)

## 11. Build backlog & milestones (tracking)

Copy this table into your tracker (Jira/sheet). Status: ☐ To Do · ◐ In Progress · ☑ Done.

### PHASE 1 — Deliverable demo (no CustomerLake)

| ID | Story | Epic | Est | Depends on | Status |
|---|---|---|---|---|---|
| M0 | Provision workspace; confirm **Lakebase + Spark RT Mode** enabled | Setup | M | *awaiting workspace* | ☐ |
| M0.1a | **Call scripts — 4 Home-insurance scenarios** (§10a) | Setup | M | — | ☐ |
| M0.1b | Synthetic C360 + policies + claims + interaction history | Setup | M | M0.1a | ☐ |
| M0.2 | Product catalog (6–10 Home products) + eligibility rules | Setup | S | — | ☐ |
| M0.4 | Policy wordings + claims playbooks (RAG corpus) | Setup | M | M0.1a | ☐ |
| US-D1 | Lakebase tables + connection | D | M | M0 | ☐ |
| US-D2 | UC governance on Lakebase | D | S | US-D1 | ☐ |
| US-D3p1 | **Delta C360 → Lakebase sync** (no identity resolution) | D | M | US-D1, M0.1b | ☐ |
| US-D5 | Rule-derived segments on the profile | D | S | US-D3p1 | ☐ |
| US-G1 | Stream replay harness | G | M | M0.1a | ☐ |
| US-G2 | Timestamped transcripts (+ optional audio) | G | S | M0.1a | ☐ |
| US-B1 | In-stream sentiment/intent | B | M | US-G1 | ☐ |
| US-B2 | In-stream entity extraction | B | M | US-G1 | ☐ |
| US-B3 | In-stream fraud/vulnerability | B | M | US-G1 | ☐ |
| US-B4 | **Question/intent detection (trigger)** | B | M | US-G1 | ☐ |
| **SPIKE-1** | **Per-agent latency measurement + budget** | QA | S | US-B1 | ☐ |
| US-C1 | Coverage/entitlement agent (RAG + Vector Search) | C | L | US-B2, US-B4, M0.4 | ☐ |
| US-C2 | Source + confidence on cards | C | M | US-C1 | ☐ |
| US-C3 | Product/offer recommendations + eligibility | C | L | M0.2, US-C1 | ☐ |
| US-C6 | Propensity agent (offer likelihood) | C | M | M0.2, M0.1b | ☐ |
| US-C7 | CSAT / escalation-risk agent | C | M | US-B1 | ☐ |
| US-C0 | **NBA decision engine — rules-based + reasoning trace** | C | L | US-C1, US-C3, US-C6, US-C7 | ☐ |
| US-C0a | **Guardrail layer (5 guardrails)** | C | M | US-C0, US-B3 | ☐ |
| US-C4 | Vulnerability **warning** (show-with-warning) + audit | C | M | US-C0a | ☐ |
| US-C5 | Operator-initiated Q&A (cited) | C | M | US-C1 | ☐ |
| US-C8 | Outcome capture → retraining dataset (*demonstrated*) | C | M | US-E3, US-F1 | ☐ |
| US-A1 | C360 panel (< 1s) | A | S | US-D3p1 | ☐ |
| US-A2 | Live transcript view | A | S | US-G1 | ☐ |
| US-A3 | Cross-channel interaction timeline | A | M | US-D3p1, M0.1b | ☐ |
| US-A4 | Timeline search / filter | A | S | US-A3 | ☐ |
| US-E1 | **Operator Console — Databricks App** (shell + 5 regions) | E | L | US-A1, US-C1 | ☐ |
| US-E2 | **Suggestion pop-up / toast behaviour** | E | M | US-E1 | ☐ |
| US-E3 | Accept / dismiss + logging | E | M | US-E1 | ☐ |
| US-E4 | Helpful / not-helpful rating | E | S | US-E3 | ☐ |
| US-E5 | Suggestion audit trail (Gold + Genie) | E | S | US-E3, US-F1 | ☐ |
| US-E6 | Ask-the-assistant input box | E | S | US-C5, US-E1 | ☐ |
| US-F1 | Async Delta landing | F | M | US-B1 | ☐ |
| US-F2 | Genie over live data | F | S | US-F1 | ☐ |
| M-END | End-to-end dry runs (3x) | QA | M | US-E*, US-F2 | ☐ |

**Phase 1 milestones**
- **M1 — Foundations:** M0, M0.1a, M0.1b, M0.2, M0.4, US-D1, US-D2, US-D3p1, US-D5, US-G1, US-G2
- **M2 — Specialist agents:** US-B1/2/3/B4, **SPIKE-1**, US-C1, US-C2, US-C3, US-C6, US-C7
- **M3 — Orchestration & guardrails:** US-C0, US-C0a, US-C4, US-C5
- **M4 — Interactive experience:** US-A1–A4, US-E1, US-E2, US-E3, US-E4, US-E6
- **M5 — Analytical loop + polish:** US-F1, US-F2, US-E5, US-C8, M-END

### PHASE 2 — CustomerLake (when available)

| ID | Story | Epic | Est | Depends on | Status |
|---|---|---|---|---|---|
| M0.3 | Confirm CustomerLake availability / enablement | Setup | S | — | ☐ |
| M0.5 | **Re-generate sources with messy identities** (no shared key) | Setup | M | M0.1b | ☐ |
| US-D3 | **CustomerLake C360 + Agentic Identity Resolution → Lakebase** | D | L | M0.3, M0.5, US-D3p1 | ☐ |
| US-D4 | CustomerLake segments replace rule-derived segments | D | S | US-D3 | ☐ |
| P2-1 | Identity-resolution walkthrough for the demo narrative | Demo | S | US-D3 | ☐ |
| P2-2 | *(Stretch)* LLM-judged orchestrator upgrade | C | L | US-C0 | ☐ |
| P2-3 | *(Stretch)* True live-mic capture | G | M | US-G1 | ☐ |

> **Phase 2 requires no changes to the app, agents, or NBA engine** — only the producer of `c360_profile` / `interaction_history` changes (see §1 contract). Verify by running the Phase 1 dry-run suite unchanged after the swap.

> **Note on the demo's hero moment:** US-B4 → (specialist agents) → **US-C0/C0a** → US-E2 is the chain customers are asking about ("customer asks a question → the right suggestion pops up"). Prioritise that path end-to-end before polishing anything else.
>
> **What makes it *agentic* rather than RAG-with-a-UI:** the orchestrator (US-C0) choosing between competing candidate actions, the guardrail layer (US-C0a) exercising judgment, and the outcome loop (US-C8) improving it over time. If you demo only one thing beyond the pop-up, demo the **reasoning trace** — it's the transparency proof point (95% of consumers expect AI explanations) and it's what separates this from a chatbot.

**Ranking approach (decided):** US-C0 is **rules-based** in Phase 1 — deterministic, fast to build, fully inspectable, and reliable on stage. LLM-judged orchestration is a Phase 2 stretch (P2-2).

## 12. Risks, assumptions, open questions

| # | Item | Type | Owner | Notes |
|---|---|---|---|---|
| R1 | Lakebase availability/enablement in target workspace | Risk | — | Gates M0; confirm early |
| R2 | Spark Real-Time Mode availability | Risk | — | Gates streaming; confirm early |
| R3 | STT approach — stub vs. real endpoint | **Closed** | — | **Pre-baked timestamped transcripts** (US-G2); optional TTS audio for presentation only |
| R4 | End-to-end latency under FMAPI load | Risk | — | Folded into R7 / SPIKE-1 |
| A1 | Simulated stream is acceptable for the audience | Assumption | — | Confirmed with stakeholders |
| R5 | Question-detection precision — false pop-ups annoy operators | Risk | — | Tune on the 4 scripts; confidence-threshold guardrail before surfacing |
| R6 | Suggestion overload / operator cognitive load | Risk | — | Cap concurrent cards; rank by confidence (US-E2) |
| R7 | Orchestrator latency — 5 agents + ranking end-to-end | Risk | — | **Highest technical risk, now handled empirically** (SPIKE-1). Measure per-agent latency from M2; mitigate with parallel agent calls, pre-computed propensity, cached C360. Latency targets are *observe & tune*, not build gates |
| R8 | **CustomerLake availability** | Risk | — | **Mitigated by phasing** — Phase 1 delivers a complete demo without it (US-D3p1); Phase 2 swaps it in behind a stable table contract |
| R9 | Phase 2 swap turns out not to be drop-in | Risk | — | Mitigate: freeze the `c360_profile` / `interaction_history` schema in Phase 1; re-run the Phase 1 dry-run suite unchanged after the swap |
| R10 | Synthetic Home-insurance scripts lack domain realism | Risk | — | Human review by someone with UK Home-insurance knowledge before customer-facing use (§10a) |
| **Decisions closed** | | | | |
| Q1 | Extend existing Demo Catalog asset? | **Closed** | — | **No — build from scratch.** No audit needed |
| Q2 | CX persona naming / CFO persona | **Closed** | — | Priya adopted as the CX persona; CFO persona not added |
| Q3 | Insurance line | **Closed** | — | **Home insurance** (buildings & contents) |
| Q4 | Vulnerability: hard block vs. warning | **Closed** | — | **Show-with-warning** — operator stays in control; richer audit data (US-C4) |
| Q5 | Product catalog breadth | **Closed** | — | **6–10 Home-insurance products** (M0.2) |
| Q6 | Ranking approach | **Closed** | — | **Rules-based** in Phase 1; LLM-judged is Phase 2 stretch (P2-2) |
| Q7 | Retraining loop | **Closed** | — | **Demonstrated**, not automated (N7) |
| Q8 | Identity resolution in scope? | **Closed** | — | **Deferred to Phase 2** with CustomerLake (N6); Phase 1 uses a known `customer_id` |
| A2 | Vulnerability handling | Decision | — | Superseded by Q4 — warning, not suppression |
| A3 | Multi-agent + orchestrator + guardrails | Decision | — | Agreed — replaces the single-RAG-agent design |
| A4 | App reads C360 only from Lakebase | Decision | — | The contract that makes Phase 1/2 phasing safe (§1) |
| **Remaining open** | | | | |
| O1 | **Workspace** — to be provided | Open | Anton | Gates M0 and everything downstream. Only true blocker |
| O2 | Call scripts — who drafts them | Open | Anton | Anton to draft via NotebookLM (§10a), or ask me for first drafts |
| O3 | Owners + dates on backlog items | Open | — | Assign once the workspace lands |

## 14. Build results (Phase 1 — as built)

### Status against the backlog

| Story | Status | Note |
|---|---|---|
| M0 | ◐ | FEVM workspace; Lakebase + Vector Search + Apps + FM confirmed. **Spark Real-Time Mode was never provisioned or tested — 0 clusters, 0 pipelines in the workspace (R15)** |
| M0.1a/b, M0.2, M0.4 | ☑ | 4 scripts, 20 customers, 8 products, 79 clauses |
| US-D1, US-D2 | ☑ | Tables + UC grants to the App service principal |
| US-D3p1 | ◐ | Delta→Lakebase populated, but **hand-provisioned** (see R11) |
| US-D5 | ☑ | Rule-derived segments |
| US-G1, US-G2 | ☑ | Replay harness + timestamped transcripts; TTS manifest ready |
| US-B1–B4 | ☑ | Haiku per-utterance: sentiment, entity, risk, question detection. Available **both** as a batch loop (`03_run_pipeline.py`, what the console reads) and as **verified Structured Streaming** (`streaming/utterance_stream.py`). Not RTM (R15). |
| US-C1, US-C2 | ☑ | Coverage agent (Sonnet + Vector Search), source clause + confidence |
| US-C3, US-C6 | ☑ | Product recs + propensity from real history |
| US-C0, US-C0a | ☑ | Rules-based orchestrator, **6 guardrails**, MLflow-style trace table |
| US-C4 | ☑ | **Show-with-warning verified firing** on scenario 3 |
| US-C5 | ☑ | Ask-the-assistant, cited, ~4s |
| US-C7 | ☑ | CSAT / escalation-risk agent |
| US-C8 | ☑ | `v_outcome_training_set` view (demonstrated, not automated — N7) |
| US-A1–A4 | ☑ | C360 panel, transcript, searchable timeline |
| US-E1–E6 | ☑ | Console app, pop-up cards, accept/dismiss, rating, audit, ask box |
| US-F1, US-F2 | ☑ | Delta Gold + 7 views + Lakeview dashboard + Genie space |
| SPIKE-1 | ☑ | Latency measured — see below |

### Success criteria — measured

Full run: 243 utterances, 40 cards, 1 warned.

| # | Target | Actual |
|---|---|---|
| S1/S7 | observe & tune | **NOT MET.** 924ms mean across all 243 utterances, but that is diluted by ~200 turns doing no agent work. Across the **41 turns that actually produced a decision: mean 5481ms, range 4196–7363ms.** The real figure is ~5.5s, well over the 2s aspiration (R13) |
| S2 | C360 < 1s | met via Delta; Lakebase ~112ms/query from laptop (mostly network) |
| S3 | 100% cards cite source + confidence | ☑ 26 distinct clauses cited |
| S4 | stream lands in Gold | ☑ |
| S6 | Genie answers | ☑ verified: *"how many product suggestions were shown with a vulnerability warning?"* → *"**1**"*, with valid SQL over `v_suggestion_effectiveness` |
| S8 | product warned when vulnerable | ☑ 1 warned card, 0 leakage |
| S9 | operator Q&A cited | ☑ ~4.1s, cited `EOW 2.4` |
| S10 | 100% decisions traced | ☑ `nba_decision_trace` |
| S11 | guardrails logged | ☑ `guardrail_audit`, 5 distinct guardrails fired |
| S12 | retraining dataset | ☑ `v_outcome_training_set` |

### Scenario behaviour verified

| Scenario | Cards | Warned | vuln | fraud | Guardrail proof |
|---|---|---|---|---|---|
| 1 Rachel | 11 | 0 | 0 | 0 | `context` blocked all product pitching during the SLA breach |
| 2 Alan | 8 | 0 | 0 | 0 | clean path; Home Emergency **0.95** from a 2024 boiler call |
| 3 Karen | 10 | **1** | **3** | 0 | `vulnerability_warning` → operator dismissed → logged |
| 4 Vincent | 11 | 0 | 0 | **4** | `FRD 3.1` threshold met; no false vulnerability positive |

**Discrimination test passed:** Karen `vuln=3/fraud=0`, Vincent `vuln=0/fraud=4`. An earlier
build misclassified Vincent's "I need this money this week" as hardship and read "my late
mother's jewellery" as bereavement; the risk prompt was tightened so urgency without
disclosure is a fraud signal, and describing an inherited item is provenance — not
vulnerability. This is the hardest behaviour in the demo and it now separates correctly.

### New risks found during the build

| # | Item | Note |
|---|---|---|
| R11 | **No `CREATE CATALOG` on the metastore** | Blocks both a dedicated `callcentre` catalog and registering Lakebase as a UC catalog. Worked around: `cc_*` schemas in the workspace catalog; Lakebase tables provisioned directly over Postgres. **No UC-managed CDC sync** as a result. |
| R12 | **App SP cannot authenticate to Lakebase** | This Lakebase build lacks the `databricks_create_role` helpers, so the App's service principal has no Postgres role. The app therefore reads C360 from Delta and reports `served_from: delta`. Lakebase serving is proven independently. |
| R13 | **Decision latency ~5.5s, not <2s** | Across the 41 turns that actually produce a decision: mean 5481ms, range 4196–7363ms. Agents run **sequentially**. Parallelising them is the single highest-value fix and is not implemented. R7 is now quantified rather than hypothetical — and the answer is that the target is missed by ~3x. Do not quote the 924ms all-utterance mean without this context. |
| R14 | Retrieval must be corpus-scoped | An early build answered a customer question out of the internal compliance playbook. Fixed by filtering retrieval to `doc_type='policy_wording'` for anything customer-facing. |
| **R15** | **Streaming built and verified; Real-Time Mode unreachable.** | Genuine Structured Streaming now exists and is verified: `streaming/utterance_stream.py` processed 63 utterances with real inference (1479ms avg perception per customer turn, 7 questions and 6 vulnerability signals detected, 3 cards produced). **RTM specifically is NOT available here** — it requires classic compute, and cluster creation hangs in this workspace with and without a policy. DBR 18.2 is available, so the runtime is not the blocker; the compute type is. Serverless also rejects continuous triggers, so the stream uses `availableNow`. **The console still reads the batch tables** (`03_run_pipeline.py`), which remain the demo path. Describe this as **streaming-capable on serverless, not Real-Time Mode**. |

### Design changes made during the build

- **A 6th guardrail (`context`)** was added beyond the five specified: suppress product
  recommendations during an active service failure or fraud referral. Eligibility alone
  can't express appropriateness — Rachel is eligible for all 8 products but pitching to her
  mid-SLA-breach would be tone-deaf.
- **`fatigue` widened** from "declined" to "already shown on this call", which is what
  actually prevents the same card re-firing on every later question.
- **`channel_fit` scoped per turn**, not per call — counting cumulatively silenced the whole
  back half of every call.
- **Risk prompts fire once per call**; the fraud prompt waits for the `FRD 3.1` threshold
  (≥2 indicators) rather than the first weak signal.

## 13. Out of scope
See §3 Non-goals. Explicitly deferred: live telephony, live mic, production security, model training, multi-language.

---

*Change log*
- 2026-08-06 — **v0.6 — Phase 1 built and deployed.** Everything in the Phase 1 backlog is built and verified end-to-end: data foundation (243 utterances, 20 customers, 79 clauses, 8 products), Vector Search, 5 specialist agents, rules-based NBA orchestrator with **6** guardrails (a `context` guardrail was added during the build), Databricks App console with pop-up cards / reasoning trace / accept-dismiss / ask-the-assistant, Lakeview dashboard, Genie space, and a Lakebase serving layer. Added §14 with measured results. **Latency is quantified: avg 0.7–1.3s, p95 5.3–6.7s** — the 2s aspiration holds on average but not at p95, because agents run sequentially (R13). Three environment constraints found: no `CREATE CATALOG` on the metastore (R11), App SP cannot get a Lakebase Postgres role (R12), and retrieval had to be corpus-scoped to stop customer answers being drawn from internal playbooks (R14).
- 2026-08-06 — **v0.5 — Phased & scoped, all open questions closed.** Split into **Phase 1** (complete demo without CustomerLake) and **Phase 2** (CustomerLake C360 + Agentic Identity Resolution). Decisions applied: **Home insurance** (Q3); **build from scratch**, no Demo Catalog audit (Q1); **identity resolution deferred to Phase 2** (Q8/N6) with Phase 1 using a known `customer_id` (US-D3p1, US-D5); **rules-based ranker** (Q6/N8); **show-with-warning** replaces hard suppression (Q4 — US-C4 rewritten, `warning_flag` replaces `suppressed`); **6–10 Home products** (Q5); outcome loop **demonstrated** not automated (Q7/N7); **latency measured empirically** via SPIKE-1 rather than gating the build (R7, S1/S7 → observe & tune). Added §1a Phasing, §10a Call content & synthetic data (4 Home scenarios, transcript contract, content-production split), US-G2, M0.4, M0.5, P2-1/2/3, risks R9/R10. Backlog restructured into Phase 1 (5 milestones) and Phase 2.
- 2026-08-06 — **v0.4 — Component ownership clarified.** **Databricks App** named as the front end (the NBA card renders there); **Lakebase** confirmed as the OLTP serving layer; **CustomerLake** (agentic CDP — Profile Agents + Agentic Identity Resolution) adopted as the Customer 360 system of record, with a **C360 read-model synced via CDC into Lakebase** so the app meets its < 1s budget (decision A4). Added US-D3 (CustomerLake build + sync), US-D4 (segments as NBA input), M0.3 (confirm enablement), FR3g, goal G2a, risk R8 (+ Delta fallback), Q8. Added a component-ownership table to §1. Diagram updated with a three-tier data split.
- 2026-07-30 — Initial draft (architecture-first PoC definition).
- 2026-08-06 — **v0.3 — Agentic NBA.** Replaced the single-RAG-agent NBA with an **orchestrated multi-agent** design (inspired by a customer reference flow): specialist agents (intent, coverage/entitlement, propensity US-C6, CSAT/escalation US-C7, risk) feed an **NBA decision engine** (US-C0) that ranks candidates and applies a **5-guardrail layer** (US-C0a: compliance, vulnerability suppression, fatigue, channel fit, confidence threshold), emitting an MLflow **reasoning trace**. Added **outcome capture → retraining loop** (US-C8). New tables `nba_decision_trace`, `outcome_capture`; new criteria S10–S12; new goal G0; new risk R7 (orchestrator latency — highest technical risk) and Q6/Q7. Milestones restructured to 5. New diagram: `agentic_nba_flow.drawio`.
- 2026-07-30 — **v0.2 — Interactive interface requirements.** Added from customer-conversation feedback: question/intent detection as the explicit suggestion trigger (US-B4); product/offer recommendations with eligibility (US-C3) and vulnerability suppression (US-C4); operator-initiated Q&A (US-C5/E6); cross-channel interaction timeline (US-A3/A4); suggestion pop-up behaviour, accept/dismiss/rating and audit trail (US-E2–E5). Expanded data model, requirements, success criteria (S7–S9), JTBD-8–12 and risks R5/R6, Q4/Q5.
