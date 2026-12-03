# Master Plan 4.0 — DAIS Facelift & Quant-Validated Demo

**Created:** 2026-06-12
**Driven by:** the "Sanity check — Quant Demo for DAIS" session (Michael + Paul + Talia/Stonewall + **Zachary Visaggi, a real quant** — UBS Treasury → Citadel) plus Michael's post-meeting notes.
**Builds on:** 2.0 talk-track layer (P0–P4 done; P5 gate pending) and 3.0 realism/charts layer (V0+V1 done; V2/V3/V4/V5 pending). This plan **absorbs and re-sequences** the remaining 2.0/3.0 work under one DAIS-ready banner.

---

## 1. What we heard (the signal)

The quant validated the *core problem* hard ("super applicable to pretty much any quant job… one of the more frustrating parts") but the session surfaced a handful of recurring, high-leverage gaps. These are the things that, if we don't fix them, the demo gets misread.

- **CONTEXT is the crux — and it's the #1 misread.** Zachary's first instinct was "are you guys using some LLM embedded in this?" — i.e. he assumed it was generic AI, not *his* data. Talia: "we need to show that we have the context." The Goldman EVP (Ingrid) thought we were selling a plug-and-play solution or shipping code. **The demo must make it unmistakable that every agent output is grounded in the customer's own governed data + their own injected context (markdown/PRDs/strategy docs), not public LLM knowledge.** Franklin Templeton's "secret sauce" is the model for this.
- **"We don't change your secret sauce — we make it easier to test & compare."** The Goldman head of Quant pushback was "why would we change anything, we've done great for 20 years." The strategies and models are **the customer's inputs**; Databricks runs them at scale, tracks fit, and lets them compare. The talk track and UI must say this explicitly, especially on the Alt-Signal Engine.
- **A Genie moment, embedded in the app (Michael's #1 post-meeting note).** Don't switch out of the app UI. Show that we *understand the data* and that an analyst can ask **ad-hoc questions on their own data**, with full SQL transparency. Genie does two jobs the quant explicitly wants: (1) interpret what happened, and (2) **point you to further data/investigation** ("which datasets would give me this indicator?").
- **"You chose this layout — you have the flexibility to design your own."** Zachary's closing point: open with a higher-level framing that says *this is the problem, these were the options, and we chose to assemble it in these four stages.* That single reframe kills the "plug-and-play / you're shipping me a finished product" misconception.
- **Quants hate Excel; they want the query, not the export.** The single-pane-of-glass with drivers pre-wired (one click vs. opening Jupyter and copy-pasting IDs across dashboards) resonated strongly. The hidden requirement is **transparency** — surface the SQL/code under every panel so it's replicable in a notebook.
- **Datasets = discoverability + access, not data resale.** "We're not selling data — we catalog the datasets an institution already uses and make them discoverable + requestable." Show *which datasets you have access to* and a request-access affordance.
- **Configurability / repeatability is the practitioner's real question** ("what it can do vs. how to get it to do what I want"). A **live** reconfiguration on stage is too risky (Michael + Talia agree), but it's the perfect future hook for **Genie Code**. Handle as a short recorded clip + framing, not live app code.
- **Portfolio Construction needs a cleanup** — "they're not making an index." Drop the index-replication framing; recast as a natural-language, question-driven rebalance.

## 2. Design principles for 4.0

1. **Show, don't tell, that it's THEIR data + THEIR context.** Grounding/citations/provenance visible on every agent output.
2. **Frame the workflow as a choice, not a product.** "We assembled these stages; you can assemble yours."
3. **One embedded Genie moment** proving ad-hoc, governed, transparent self-serve — no UI switch.
4. **Transparency by default** — the SQL/code is always one click away.
5. **Realism bar holds** (from 2.0 §3c): numbers reconcile across screens, real instruments/mechanics, honest provenance.
6. **Stage-reliable** — the embedded Genie space is pre-provisioned; live LLM moments stay limited to the proven ones (MAS chat), everything else cache-first.

---

## 3. Phases

> Sequencing favors story leverage and de-risking the new (Genie embed, framing), then finishes the facelift, then hardens. Build → demo → proceed at each phase boundary.

### Phase F1 — Framing & Context layer *(the crux; highest narrative ROI)*
The reframe that makes everyone read the demo correctly.
- **Intro/landing framing.** A top-of-home "How this is built" framing: the problem statement, *"these were the options, we chose to assemble it as these four stages, you have the flexibility to design your own."* Positions the 4 tabs as a designed workflow, not a shipped product.
- **"Your data, your context" call-out** — a reusable, visible component on each agent output that surfaces *exactly which governed tables + context docs (markdown/PRD/strategy notes)* fed the answer. Reinforces "grounded in your data, not a generic LLM." (Research citations already exist — generalize the pattern to AltSig provenance + Sentinel.)
- **"Your models, your secret sauce" call-out** on the Alt-Signal Engine: the strategies/models are customer inputs; Databricks runs + compares them at scale and tracks fit — it does not change the algorithm.
- *Open decision A (see §4): exact placement/visual of the context call-out.*

### Phase F2 — Embedded Genie moment *(Michael's #1 ask; de-risk early)*
Proves understanding-of-data + ad-hoc self-serve, in-app.
- In the **AltSig → Datasets tab**, multi-select two champion alt-datasets that fit the Boeing arc, then a **"Create Genie Room"** CTA.
- That spawns a new **"Genie Rooms" tab** embedding `GenieChat` (AppKit) pointed at a **pre-provisioned backend Genie space** (alias-mapped) — so it's instant and stage-reliable, no live space creation.
- Run a short scripted **ad-hoc exploration** on the two datasets, showing intelligent charting + **full SQL transparency** under the hood.
- Surface **access/permissions** ("datasets you have access to" + a request-access affordance) per the "discoverability, not resale" message.
- *Stretch:* a discovery prompt ("which datasets would give me this indicator?") that points the analyst to further data — Genie's second job.
- *Open decision B (see §4): is the embedded Genie live or cache-first for stage?*

### Phase F3 — Finish the facelift (real charts) *(absorbs 3.0 V2/V3/V4)*
Replace remaining CSS-div bars / static tiles with the proven `client/src/charts/` module.
- **S1 Research** (3.0 V2): spread/covenant/tone charts, doc viewer with highlighted passage, Draft-Comms AgentRun, peer compare.
- **S2 Sentinel** (3.0 V3): drift-band time-series, MAS-streamed cascade, green-card drill-in, real compliance PDF.
- **S4 Construction** (3.0 V4): stress tornado, 3-option radar, active-weight bars (overlaps F4).
- Build Radar/GroupedBars/Tornado wrappers as these screens consume them (deferred in V0).

### Phase F4 — Portfolio Construction cleanup
"They're not making an index" — recast S4.
- Drop / de-emphasize the **Index Replication** tab.
- Recast the supervisor-agent input as a **natural-language question** ("rebalance Boeing with a peer") → define constraints → solve within the bond universe → validate on prior stress scenarios (COVID, 2022 rate shock) → explain the strategy → draft a **PM memo / client one-pager**.
- Reuse the existing P4 `gold_rebalance_*` data + optimizer (Option 2 solved).

### Phase F5 — Configurability story *(asset, not live app code; deferrable)*
The practitioner's "how repeatable is it?" question.
- A short recorded **Genie Code "reconfigure without writing code"** clip + talk-track framing ("you don't need an eng team for this").
- **Not** a live on-stage reconfig (too risky). Best reserved for exec meetings rather than main stage; flag at the F6 run-of-show.

### Phase F6 — DAIS hardening & gate *(merges 2.0 P5 + 3.0 V5)*
- **Transparency sweep:** surface SQL/code under panels (the "quants hate Excel, give me the query" requirement).
- Per-panel analyst captions, drill-in + dead-button sweep, Liveness ledger refresh.
- **Realism re-audit** against the 2.0 §3c bar; numbers reconcile across all screens.
- **DAIS run-of-show** doc + dry run.
- Redeploy (`cd app && databricks bundle deploy -p state-street-demo && databricks apps deploy fi-research-intel -p state-street-demo`).

---

## 4. Decisions (locked 2026-06-12)

- **A — Context call-out form → LOCKED: expandable "what fed this" panel.** A collapsible panel under each agent output listing the exact governed tables + context docs (markdown/PRD) + citations. Reuses the Research citation pattern.
- **B — Embedded Genie: live vs. cache-first → DEFERRED.** Make the real Genie call work first (F2); decide caching after. Default leaning stays cache-first for main stage per the E2/D5 liveness rule.
- **C — F3 facelift scope → LOCKED: S2 + S4 first** (the bookends of the Boeing arc), then S1 if time allows.
- **D — Venue → LOCKED: main stage.** Favors a bulletproof/cache-first path and a tight scripted run-of-show; the F5 reconfig clip is likely cut from the main-stage cut (kept as exec-meeting material).

---

## 5. Mapping to prior plans

- **2.0:** P0–P4 done. P5 acceptance/realism gate → folded into **F6**.
- **3.0:** V0+V1 done. V2→**F3 (S1)**, V3→**F3 (S2)**, V4→**F3 (S4)+F4**, V5 polish→**F6**.
- **New in 4.0:** F1 (framing + context call-outs), F2 (embedded Genie room), F4 (S4 cleanup), F5 (configurability asset).

Related memory: [[fi-demo-master-plan-3]] [[fi-demo-master-plan-2]] [[fi-demo-app-buildout]] [[fi-demo-agent-buildout]].
