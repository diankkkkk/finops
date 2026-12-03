# FI Research Intelligence Demo · Master Plan 2.0 — Talk-Track Edition

> **What this is.** v1 (`00_master_plan.md`) built the foundation: 48 Delta tables (105/105
> story-checks green), the Genie / Knowledge Assistant / MAS / dashboard agent layer, and the
> 4-screen AppKit app — **all four screens shipped Live (A0–A6 done)**. This 2.0 plan is the
> **enhancement layer** that turns a working 4-screen app into a **GTM-ready, talk-track-driven
> demo**, per the meeting notes with GTM leaders (the `STT/DAIS – FI Analytics Demo` doc:
> `Screens/Blurbs`, `Alt Data`, and `Portfolio rebalancing` tabs).
>
> Read v1 first for architecture, namespace, and the Boeing spine. This doc does **not** repeat
> them — it records what changes, the decisions locked on 2026-06-10, and the phased checklist.
>
> **Source of truth (2.0):** the **`Screens/Blurbs`** tab is the new top-level talk track; the
> `Appendix` PRDs remain the per-screen spec *except* where 2.0 decisions below override them.

---

## 1. What 2.0 changes — the thesis

The demo now **"goes talk track."** Two shifts:

1. **Re-sequence to one continuous PM journey** and choreograph the windows/handoffs to match it,
   instead of four self-contained vignettes. The arc:

   > **DRIFT** (Sentinel flags it) → **WHY** (Research Accelerator explains it — Boeing) →
   > **FORWARD RISK** (Alt Signal Engine shows it compounds) → **DECISION** (Construction Agent
   > offers what to do about Boeing).

2. **Layer in five GTM-requested components** on top of the shipped screens:

| # | Screen | 2.0 enhancement | Driven by |
|---|--------|-----------------|-----------|
| 1 | Research Accelerator | Mirror the Goldman / `awm-advisor` **"Document Delta"** deep-dive (holdings sidebar → KPI prior/current/Δ table → Management-Tone earnings-call panel → alert card w/ Draft Comms → citations), recast for **Boeing**. Wire the **drift → why** handoff. | `Screens/Blurbs` S1 note + the KKR/FSK app screenshots |
| 2 | Strategy Sentinel | **Dual breach** — keep the shipped Boeing fallen-angel credit breach **and** add the talk-track **Active Duration duration-drift** card (+0.41 yrs, Treasury rolloff, "$42M 10Y UST"). Re-lay-out the drill-down (diagnosis right, memo bottom) to match the click-through. | `Screens/Blurbs` S2 click-through |
| 3 | Alternative Signal Engine | Enhance signals with **Boeing alt data** across 6 categories (hybrid: 2–3 hero signals with real backtest lift + narrative factors for the rest). Frame as Boeing **forward, compounding** risk. | `Alt Data` tab |
| 4 | Portfolio Construction Agent | Add the **3 "what do we do with BA?" rebalancing options** (hedge overlay / peer-basket rotation / quality ladder) — hybrid: one fully solved via optimizer, two as decision cards. | `Portfolio rebalancing` tab |
| — | Cross-screen | **Window choreography** — deep-link handoff CTAs between screens so the talk track flows without manual navigation. | `Screens/Blurbs` overall |

---

## 2. Decisions locked (2026-06-10)

| # | Decision | Choice | Consequence |
|---|----------|--------|-------------|
| D1 | **Screen 2 breach** | **Both cards, distinct roles** | Keep the Boeing IG-only credit breach (v1 Option A) **and** add an Active Duration duration-drift card per the talk track — but with **non-competing roles** (see §3a): the **duration card = "autonomous ops closes a routine breach in-screen"** proof (full walkthrough, demoed first, self-contained); the **Boeing credit card = the spine launcher** that hands off to Research Accelerator. This is how a real desk's surveillance board looks on a busy morning (multiple flags) and stops the two breaches from diluting "what is this demo about?". Supersedes v1 §6 "Option A locked (duration dropped)". |
| D2 | **Screen 1 Goldman ref** | **Mirror the `awm-advisor` Document Delta pattern** | The Goldman app is `awm-advisor-demo` (KKR/FSK private-credit story). Recast its Document-Delta deep-dive for Boeing. Data **may be synthetic** (it's a scripted demo). Source repo: `github.com/Andrew-Tolbert/awm-advisor`. |
| D3 | **Alt-data depth (S3)** | **Hybrid + live forward signal** | Generate 2–3 hero alt-data signals with real lift; narrative factors for the rest. The signals run **to the demo `as_of`** so the champion model flags a **current** Boeing deterioration (forward-looking), not only the historical door-plug backtest. |
| D4 | **Rebalancing backing (S4)** | **Solve Option 2; all 3 carry real numbers** | Fully solve **Option 2 (peer-basket rotation)** via the optimizer (live weights + stress) — the most realistic desk action for a forced IG→HY seller and the most *distinct-from-v1* construction story. **Options 1 (oil hedge) & 3 (quality ladder) are not placeholder cards** — each carries **computed, internally-consistent metrics** (Option 1: hedge ratio sized off BA's energy beta + resulting VaR reduction; Option 3: a quality-ladder reallocation into A&D ETF + IG credit with the resulting risk/quality shift) so an FI PM can credibly compare all three. Only Option 2 runs the full optimizer + stress; the other two are derived, not invented. |
| D5 | **Agent liveness** | **One unmistakably-live moment, rest deliberate** | The S2 **"Ask the supervisor" MAS chat is genuinely live** (real streamed LLM reasoning) — that is the anchor agentic proof. The 4-node cascades and S4 re-solves are **pre-computed/data-driven for reliability**. Tracked in the **Liveness ledger** (§3b) so we never ship an all-scripted demo by accident, and so the presenter knows which moment to lean on when asked "is this real?". |
| D6 | **Alt-data provenance** | **Honest provenance line** | S3 shows a one-line provenance note ("representative alt-data; in production via Lakeflow Connect / Delta Sharing from your vendor feeds") + a talking point, to inoculate against the obvious quant objection without overclaiming. |

---

## 3. The talk-track spine 2.0 & window choreography

**One scripted journey, Boeing throughout.** Each screen ends with a CTA that opens the next with
the right context pre-loaded:

| Step | Screen | What the presenter shows | Handoff CTA → next |
|------|--------|--------------------------|--------------------|
| 1 | **Sentinel** | Two flags on the surveillance board. **First**, the **duration card** (routine ops): amber → drill-down (+0.41 yrs, Treasury rolloff, $42M UST fix) → approve the memo in-screen. "The desk's second monitor closed that one autonomously." **Then** the **Boeing credit card**: IG→HY breach — "this one needs a human; let's understand it." | From the **Boeing credit card**: **"Why is Boeing dragging the book? → Investigate in Research Accelerator"** (opens S1 with Boeing selected) |
| 2 | **Research Accelerator** | Boeing **Document Delta**: KPI deltas deteriorating, management tone ↓ across the last 2 calls, citations to the door-plug 8-K / 10-Q. "This is *why*." | **"Is this a forward signal? → Test in Alt Signal Engine"** (opens S3 with the Boeing alt-data hypothesis pre-filled) |
| 3 | **Alt Signal Engine** | The risk **compounds**: supplier-credit + air-travel + safety-sentiment alt signals caught the historical blowout early **and the champion is flagging a fresh deterioration *now*** (live forward signal at the demo `as_of`). Recommended config beats baseline. | **"What do we do about it? → Rebalance in Construction Agent"** (opens S4 with Boeing flagged) |
| 4 | **Construction Agent** | Three credible BA rebalancing options. Solve Option 2 (peer rotation) live (weights + stress), compare vs the hedge/quality cards. Client-ready one-pager. | (loop close) "Approved → escalation already drafted in Sentinel" |

### 3a. Screen 2 — the two cards have distinct jobs (don't compete)
The duration card and the Boeing credit card are **not** two versions of the same story; they play
different roles in the talk track, which is exactly how a real surveillance desk reads on a busy
morning:

- **Duration card = breadth / autonomous-ops proof.** Treasury rolloff → duration drift → the agents
  detect, diagnose, draft the $42M fix, PM approves — *all in-screen, no human investigation needed*.
  Demoed **first**, closed **in-screen**. It is intentionally a self-contained loop (it does **not**
  hand off — its "why" is Treasuries, not Boeing).
- **Boeing credit card = the spine launcher.** IG→HY downgrade breach. This is the one that **needs a
  human** and **launches the deep dive** — its drill-down carries the `→ why = Boeing` handoff to
  Research Accelerator. The whole DRIFT→WHY→FORWARD→DECISION arc starts here.

> Presenter beat: "The system handled the routine duration breach by itself. This second flag —
> a name you'll recognise — is the one worth our morning." Then click into Boeing.

### 3b. Liveness ledger (so we ship deliberately, not all-theater)
| Moment | Live LLM? | Why |
|--------|-----------|-----|
| S2 "Ask the supervisor" MAS chat | **● Live** | Anchor agentic proof — real streamed reasoning citing the Boeing 8-K. The "is this real?" answer. |
| S2 4-node cascades (both cards) | ○ Data-driven | Reliability/speed for the scripted beat; populated from real tables. |
| S1 FM tone/KPI extraction | ◐ Real outputs, pre-run | `ai_query`/classifier ran for real over the docs; results stored. Genuine FM provenance, not live at click-time. |
| S3 backtest grid + champion forward flag | ◐ Real MLflow runs, pre-run | Real logged runs; the "live forward signal" is the champion scoring current data, surfaced from Delta. |
| S4 optimize / re-solve / ESG re-run | ○ Pre-computed variants | Variant swap for demo reliability. |

Rule: **at least the S2 MAS chat must be live in every run.** When an audience probes authenticity,
the presenter leans on that moment + the real UC lineage/MLflow/citation provenance — and is honest
that the scripted beats are pre-computed for reliability.

**Window/layout alignment items** (per the `Screens/Blurbs` click-throughs) are tracked in the
phases — notably S2's "diagnosis on the right, pre-drafted memo at the bottom" arrangement and S4's
Solve/Validate drill-ins.

### 3c. Realism bar — what must hold up in front of a real FI desk
The story only lands if a credit PM / quant can't poke a hole in it. These are **non-negotiable
authenticity requirements**, checked in P5 alongside the story-checks. Realism beats schedule — if a
beat isn't credible, fix the data, don't ship the gloss.

- **Numbers reconcile.** Spreads (bps), durations (yrs), TE, leverage, OAS, VaR, Sharpe/turnover/IR
  must be internally consistent across screens and sit in plausible ranges for IG/HY credit. The
  duration gap's 3 Treasuries must *sum* to +0.41 yrs; the $42M UST fix must actually close it; BA's
  KPI deltas (S1) must be consistent with its spread path (S2/S3) and its optimizer treatment (S4).
- **Instruments & mechanics are real.** IG-only mandate breach on an IG→HY crossing, IPS ±0.30
  duration band, ESG decile screens, Agg replication with TE/name-cap/turnover constraints, energy-beta
  hedge sizing, peer-basket factor matching — all must reflect how the instrument/constraint actually
  works, not a hand-wave.
- **Alt-data relationships are plausible.** Each hero signal has a defensible **lead-lag and effect
  size** vs. Boeing's spread (supplier-credit/customs leads delivery slippage; air-travel demand leads
  order strength; safety-sentiment leads the door-plug shock). No signal "predicts" with implausible
  precision; lift is meaningful but not magical.
- **Timeline is coherent.** Door-plug 2024Q1 → CreditWatch 2025Q3 → IG→HY on `DEMO_AS_OF` (2026-06);
  earnings-call tone deteriorates across the *right* two calls; the S3 forward flag sits at `as_of`.
- **Provenance is honest.** Real sources (EDGAR/FRED/FOMC) carry real UC lineage; synthetic/alt-data is
  labeled as representative (D6); live vs. pre-computed is per the Liveness ledger (§3b). No overclaim.
- **The three rebalancing options are comparable.** All reconcile to the same starting BA exposure and
  report risk on the same basis, so a PM is choosing between real alternatives (§D4).

---

## 4. Phases & checklist

> Convention (inherited from v1): each `[ ]` is roughly one-prompt-sized; each phase ends with a
> **story-check** that verifies the *narrative*, not just "it rendered." Phases are independent
> except where noted — **P0 first** (it defines the handoffs the others wire into), then P1–P4 in
> any order, **P5 last**.

### Phase 0 · Talk-track spine & cross-screen choreography ✅ DONE (2026-06-10)
*App-only. Establishes the journey + navigation contract the other phases plug into.*

- [x] Define a `demoFlow` contract (`client/src/data/flow.ts`): ordered steps (Home→Sentinel→Research→AltSig→Construction→loop) + per-step target route + context payload (`{issuer:'BA', from:<screen>}`) + helpers (`stepFrom`, `buildUrl`, `flowIndex`). Single source of truth for the handoffs.
- [x] Add a **handoff CTA** component (`components/HandoffCta.tsx`) usable on every screen + the `useGoToNext`/`useHandoffContext` hooks (`lib/handoff.ts`); routes to the next screen seeding context via **URL search params** (refreshable/shareable — chose params over a global store).
- [x] Make each screen **honor inbound context**: universal `InboundContextRibbon` ("Continuing the Boeing (BA) review — arrived from …") rendered in the Layout, + Research seeds its selected issuer from `?issuer`. *(Deeper per-screen seeding — S3 hypothesis prefill, S4 Boeing flag — lands with those screens' phases P3/P4.)*
- [x] **"Guided demo" toggle** (`lib/guided.tsx` context, localStorage-persisted, default ON) in the TopBar; surfaces the sticky `GuidedFlowBar` (4 progress dots Drift→Why→Forward→Decision + caption + CTA); off = free navigation.
- [x] **Story-check:** PASS (web-devloop-tester, 2026-06-10) — Home→Sentinel→Research→AltSig→Construction→loop walks entirely off the CTAs; `?issuer=BA&from=…` carried each hop; ribbon + Boeing selection land; toggle hides/shows + persists across nav; no feature console errors.

> **Revision (2026-06-10):** per user direction the **guided-mode UI was removed** — the persistent `GuidedFlowBar` footer, the TopBar "Guided" toggle, and `lib/guided.tsx` are gone. Instead the **home grid + sidebar are reordered to the talk-track journey** (Strategy Sentinel → Research → AltSig → Construction), so the order itself conveys the narrative and the presenter navigates manually. The **handoff/context infra is kept dormant** (`data/flow.ts`, `lib/handoff.ts`, `InboundContextRibbon`, and Research's `?issuer` seeding still work) so handoffs can be re-surfaced as in-screen CTAs in later phases if wanted. Home page also compacted so all four cards fit at 1440×900.

### Phase 1 · Screen 2 — Dual breach (duration-drift + credit) ✅ DONE (2026-06-10) `[D1]`

> Built as **two selectable strategy cards**: a NEW `STRAT_DUR` "Active Duration — Govt/Rates" (the duration breach, default-selected = autonomous-ops proof) + the untouched `STRAT_ACTDUR` "Active Duration IG" Boeing credit breach (spine launcher, **live MAS chat preserved**). Generator `data/sql/p1_duration_breach.sql` (idempotent). Coherence fix: gap is 0.41y **running short** (3 USTs rolled off → cash) so the $42M 10Y UST **buy** restores it. Verified via web-devloop-tester (all checks, 0 console errors); only DURATION_BAND breached (TE/turnover within policy — confirmed by direct query).
*Data + agents + app. The talk-track click-through is the spec. Roles per §3a: **duration card =
autonomous-ops proof (demo first, closes in-screen, no handoff); Boeing credit card = spine launcher
(carries the → why handoff).** The Boeing credit card is already built in v1 — P1 is mostly the new
duration card + the handoff wiring.*

**Data**
- [ ] Generate the **duration-drift breach** on the Active Duration strategy: duration gap **+0.41 yrs vs ±0.30 threshold**; driver = **3 Treasury positions rolled off 2026-05-18** without replacement; secondary = benchmark rebalance 2026-05-15 (+0.08 yrs). New rows in `strategy_metrics_daily` / `gold_strategy_drift` + a `treasury_rolloff` position detail (extend `strategy_holdings` or new `gold_duration_breach_positions`).
- [ ] Recommended fix datum: **"Execute $42M 10Y UST purchase by EOD"** to close the gap (store as a structured recommendation, not just prose).
- [ ] Keep the Boeing IG-only credit-breach tables intact (no regression to v1 S2 data).
- [ ] Story-assert: duration gap = 0.41, threshold 0.30, 3 rolled-off lots sum to the gap, fix size ≈ $42M. Add to `data/sql/story_assertions.sql`.

**Agents**
- [ ] Second cascade path for the duration breach (Drift Monitor → Constraint Checker → Root Cause = Treasury rolloff → Escalation Drafter = $42M UST buy). Reuse the data-driven cascade pattern; optionally parameterize the MAS supervisor prompt for the duration case.

**App**
- [ ] Active Duration card → **duration-drift drill-down** (the full talk-track walkthrough): position table of the 3 rolled-off Treasuries (driving the gap), **agent diagnosis on the right** (root cause + recommended $42M fix), **constraint checklist** (IPS ±0.30 breached), **pre-drafted escalation memo at the bottom** → Approve (persists to Lakebase, reuse `escalation_approvals`). This card **does not** hand off — it closes in-screen.
- [ ] Keep the **Boeing credit-breach card** as the second flagged card; it carries the **`→ why = Boeing` handoff CTA** (from P0) out of its drill-down. Both cards drill in; both support the compliance-view re-render.
- [ ] Re-lay-out the drill-down to match the `Screens/Blurbs` arrangement (drill-down center/left, diagnosis right, memo bottom) — align both breach cards to it.
- [ ] **Story-check:** demo runs the duration card first (PM sees +0.41/±0.30, the 3 Treasuries, the $42M fix, approves the memo, all in one screen, no handoff), then the Boeing credit card whose drill-down launches the Research Accelerator handoff; compliance view re-renders for both.

### Phase 2 · Screen 1 — Boeing "Document Delta" (Goldman mirror) ✅ DONE (2026-06-10) `[D2]`
*App-heavy + light data. Mirror the `awm-advisor` KKR/FSK Document-Delta deep-dive, recast for Boeing.*

**Data (synthetic OK)**
- [x] **Key-metrics delta** `gold_issuer_kpi_delta` (`data/sql/p2_issuer_kpi_delta.sql`): YoY 2025Q1→2026Q1, FINANCIALS block (Net Debt/EBITDA, Interest Coverage, FCF Margin, Revenue Growth — from `bronze_fundamentals_quarterly`, real) + AEROSPACE_HEALTH block (Covenant Headroom [real], Commercial Deliveries, Order Backlog, Undelivered 737 Inventory — engineered, directionally consistent). value_kind-aware Δ label + severity. **Verified:** BA coverage −26.1%, FCF margin →−0.6%, covenant headroom →−0.16x (breach), deliveries −29.2%, inventory +45.3%.
- [x] **Management-tone breakdown** `gold_mgmt_tone_breakdown` (`data/sql/p2_mgmt_tone_breakdown.sql`): Prepared Remarks / Q&A / Overall pos/neutral/neg split + Boeing-specific narratives + "Deteriorating" delta, anchored to BA's real `silver_extracted_sentiment` tone (sonnet `ai_query`). Doc-type tabs EARNINGS_CALL/10-K/10-Q/8-K; MSFT neutral control. Provenance honest (real tone direction, engineered splits).
- [x] Alert-card narrative + source citations resolve to real Boeing docs via the existing `issuer_citations` query.

**App** (`ResearchAcceleratorPage.tsx` restructured; new queries `holdings`, `issuer_kpi_delta`, `mgmt_tone_breakdown`)
- [x] **Holdings sidebar** (left, persistent): search + sector filter + ranked holdings list with sector/rating tags + flagged red dot (BA) + per-issuer **Documents** list.
- [x] **Document Delta header** (issuer + sector/rating/ticker tags) + red **alert card** ("Credit Health — covenant headroom compressed" + **"Draft Comms"** → reuses the memo dialog).
- [x] **Key Metrics table** — Prior / Current / Δ, severity-coloured with up/down arrows; Financials + Aerospace/Credit-Health blocks.
- [x] **Management Tone** panel — doc-type tabs, stacked sentiment bars + narratives (Prepared Remarks / Q&A / Overall) + "↓ Deteriorating" chip + legend; 8-K tab ≈55% negative.
- [x] **Source Citations** card — doc + page + filed date, amber left-border.
- [x] Honor inbound **drift→why** context from P0 (`?issuer=BA&from=sentinel` → Boeing Document Delta + ribbon).
- [x] Existing ranked-watchlist briefing + FM-transparency preserved as the **"Watchlist briefing"** tab — no A3 regression (Boeing #1 verified).
- [x] **Story-check:** PASS (web-devloop-tester, 2026-06-10) — all 10 checks; KPI deltas deteriorating + colour-coded, tone ↓ across tabs, citations, Draft Comms dialog, holdings filters, inbound handoff lands on Boeing; **0 console errors**.

### Phase 3 · Screen 3 — Boeing alt-data signals (hybrid) ✅ DONE (2026-06-10) `[D3]`
*Data + app. Frame as Boeing forward, compounding risk (airlines finance aircraft → BA credit compounds).*

> **Built as an ablation against the certified champion** (not by rebuilding the 72-run grid) so `exp_001` / the MLflow sweep / `@Champion` stay intact. Generator `data/sql/p3_altdata.sql`; MLflow logging path `notebooks/p3_mlflow_altdata.py` (serverless, deferred like the original sweep). Verified via web-devloop-tester (all 7 checks, 0 console errors).

**Data — 3 hero signals (real lift) + narrative factors** (all in `bronze_altdata_boeing_daily` + gold tables; `data/sql/p3_altdata.sql`)
- [x] **Hero 1 — Supplier-credit / shipping & customs**: daily series leading Boeing delivery slippage ~46d (transient Gaussian bumps before door-plug + CreditWatch; logistic plateau into as_of).
- [x] **Hero 2 — Air-travel demand**: demand index, resilient with a persistent recent softening into as_of.
- [x] **Hero 3 — Safety/regulatory sentiment**: negative spikes ahead of the door-plug (2023-12) + elevated negative into as_of.
- [x] **Backtest lift** (`gold_altdata_ablation`): champion (NLP-only) 0.978 → **+all alt-data 1.104** (+0.126); lead time **12→46 days**; event-recovery **80→92%**. Built as an ablation vs `exp_001` (preserves the certified sweep). MLflow path: `notebooks/p3_mlflow_altdata.py`.
- [x] **Live forward signal** (`gold_altdata_forward_flag`): the 3 series run to as_of; the blended signal is **ELEVATED at 2026-06-03** (supplier 73, safety −0.43, air 97, z 5.76) — a fresh deterioration distinct from the 2024 event.
- [x] **Narrative factors** (`gold_altdata_categories`): the other 3 categories (order book / media-political / macro-FX-commodity) shown as **illustrative**, clearly marked, with why-it-matters.
- [x] Verified: forward flag ELEVATED at as_of; door-plug lead intact (supplier 78.5 in Nov-2023 → decays by event); ablation reconciles.

**App** (`AltSignalEnginePage.tsx` — new `BoeingAltData` section; queries `altdata_categories`/`altdata_ablation`/`altdata_forward_flag`/`altdata_signal_series`)
- [x] **Alt-data ablation table** (the on/off evaluation): champion vs +each signal vs +all; recommended row highlighted. *(Built as an ablation panel rather than mutating the 72-run grid — preserves exp_001/MLflow/@Champion; see §note.)*
- [x] **Boeing alt-data panel**: the 6 categories (3 live + 3 illustrative), each with why-it-matters; colored status badges (ELEVATED/NEGATIVE/SOFTENING) vs greyed Illustrative.
- [x] Lift + **forward-flag card** shows the alt-data contribution; the ablation **Explain** line frames forward, compounding Boeing risk + the current elevated flag.
- [x] **Provenance line `[D6]`:** "representative alt-data; in production via Lakeflow Connect / Delta Sharing" + live-vs-illustrative marking on every category.
- [x] (Inbound context: page is BA-centric; P0 handoff infra dormant.)
- [x] **Story-check:** PASS (web-devloop-tester, 2026-06-10) — +all-alt-data beats champion, lead 12→46d, forward flag ELEVATED at as_of, 6 categories live-vs-illustrative + provenance, no regression to the existing AltSig content; **0 console errors**.

### Phase 4 · Screen 4 — Boeing rebalancing options (hybrid) ✅ DONE (2026-06-10) `[D4]`
*Data + app. The 3 institution-style options from the `Portfolio rebalancing` tab. Generator `data/sql/p4_rebalance.sql`.*

**Data — Option 2 fully solved; all 3 carry real, derived numbers (no placeholders)**
- [x] **Option 2 — peer-basket rotation** solved (`gold_rebalance_peer_basket`): real A&D/industrial peers from the universe (LMT A-, GE BBB+, HON A, CAT A, UPS A-, FDX BBB) weighted to **sum to exactly 2.50%** (replacing BA), all higher-rated than BA BBB-. Stress in `gold_rebalance_stress`.
- [x] **Option 1 — oil/jet-fuel hedge overlay**: computed (trim BA 2.50→1.50, ~1.00% energy sleeve sized off BA energy beta) → VaR reduction 18%, rating BBB, idiosyncratic risk retained.
- [x] **Option 3 — quality / up-cap ladder**: computed reallocation (exit BA → A&D ETF + IG-credit ballast) → VaR reduction 39%, rating A, minimal idiosyncratic risk.
- [x] All three reconcile to the **same starting book** (BA 2.50%) and **de-risk monotonically** (VaR 18→31→39%, rating BBB→A-→A, single-name conc 1.50→0.60→0.40%). `gold_rebalance_options` (objective/structure/talking_points/metrics/is_solved/is_recommended).

**App** (`PortfolioConstructionPage.tsx` — "Rebalance Boeing" tab; queries `rebalance_options`/`rebalance_peer_basket`/`rebalance_stress`)
- [x] **"Rebalance Boeing" surface**: flagged-position banner + 3 comparable option cards (Option 2 Recommended, default-selected) → detail panel with objective/structure/talking-points/metrics; Option 2 shows **live peer-basket weights + stress comparison**; Options 1 & 3 are computed decision cards (clearly labeled).
- [x] Added as a **tab** alongside the preserved **Index Replication** stepper *(cleaner than entangling the BA decision with the index-replication problem; the v1 Solve/Validate drill-ins are intact under that tab — no A5 regression).*
- [x] (Inbound context: page BA-centric; P0 handoff infra dormant.)
- [x] **Story-check:** PASS (web-devloop-tester, 2026-06-10) — 3 options, monotonic de-risk, Option 2 live basket (=2.50%) + stress (2022 worst, rotation better), decision-card note on 1/3, talk-track close line, Index Replication no regression; **0 console errors**.

### Phase 5 · Integration, talk-track dry-run, deploy & docs
- [ ] **End-to-end dry-run** of the talk track (S2 → S1 → S3 → S4) via the P0 handoffs; fix any context-carry or layout mismatch vs `Screens/Blurbs`.
- [ ] Re-run `bash data/run_all_checks.sh` (all prior + new 2.0 story assertions) → must be green.
- [ ] Update Playwright story-checks (`app/tests/`) for the new components; run the deep-audit spec.
- [ ] `databricks bundle deploy` → redeploy `fi-research-intel`; smoke-test the deployed URL against live assets (MAS/Genie/KA still respond; new tables resolve).
- [ ] Update **`ASSETS.md`** (new tables, any new MLflow runs) and **`NEXT_STEPS.md`**; reconcile the Google doc's S2 Appendix PRD to the **dual-breach** decision (D1).
- [ ] **Realism-bar audit (§3c):** walk every screen against the authenticity checklist — numbers reconcile across screens, mechanics are real, alt-data lead-lag is plausible, timeline coheres, provenance is honest, the 3 options are comparable. Fix data where it doesn't hold; do not paper over with copy.
- [ ] **Acceptance gate (D11-2.0):** all 2.0 story-checks green + the **Realism-bar audit passed** + the full talk track runs clean on the deployed app.

---

## 5. New data assets introduced by 2.0 (summary)

| Table / asset | Phase | Purpose |
|---------------|-------|---------|
| `gold_duration_breach_positions` (or extend `strategy_holdings`) | P1 | 3 rolled-off Treasuries driving the +0.41 yr duration gap |
| duration-breach rows in `strategy_metrics_daily` / `gold_strategy_drift` + structured `$42M UST` fix | P1 | Active Duration drift card + diagnosis |
| `gold_issuer_kpi_delta` | P2 | Boeing prior/current/Δ KPI table (financials + aerospace health) |
| `gold_mgmt_tone_breakdown` (or extend `silver_extracted_sentiment`) | P2 | Prepared Remarks / Q&A / Overall tone distribution |
| `bronze_altdata_supplier_credit`, `bronze_altdata_air_travel`, `bronze_altdata_safety_sentiment` (+ features in `silver_signal_features_daily`) | P3 | 3 hero Boeing alt signals |
| alt-data lift rows in `gold_altsig_attribution_daily` + MLflow alt-data runs | P3 | Real backtest lift; recommended config catches the BA blowout |
| `gold_rebalance_options` | P4 | 3 BA rebalancing options (1 solved + 2 cards) |
| `opt_solution_variant` / `opt_stress_tests` rows for the peer-basket option | P4 | Live weights + stress for the solved option |

All land in `state_street_demo_catalog.fi_demo` (config-centralized; see `data/config.py`). Every new
table gets a row in `ASSETS.md` per the maintenance rule.

---

## 6. Resolved calls + residual risks

**Resolved (2026-06-10, editorial calls — build to these):**
- [x] **S2 two cards** → distinct roles (§3a): duration = autonomous-ops proof, Boeing credit = spine launcher. `[D1]`
- [x] **P4 solved option** → **Option 2 (peer-basket rotation)** fully solved; 1 & 3 as cards. Fallback if squeezed: solve Option 3 (reuses the Agg-replication output). `[D4]`
- [x] **Agent liveness** → S2 MAS chat is the live anchor; cascades/re-solves pre-computed. Liveness ledger §3b. `[D5]`
- [x] **Alt-data realism** → synthetic-engineered hero signals (no public alt-data at signal quality); honest provenance line carries it. `[D3]`/`[D6]`
- [x] **Branding** → stays **neutral** (no customer name), per the generalized repo.

**Residual risks to watch during build:**
- [ ] **Scope vs deadline** — P1 (duration card to parity) and P2 (full Document Delta) are the heavy lifts; protect the cut line in §7.
- [ ] **Forward-signal believability (S3)** — the current-window champion flag must be visibly distinct from the historical backtest, or the "forward" framing falls flat.
- [ ] **Handoff feel** — the cross-screen CTAs should feel like a desk workflow, not a slideshow "next" button; keep context-carry tight (P0).

---

## 7. Build order & gates

```
P0 (choreography)  ──►  P1 ∥ P2 ∥ P3 ∥ P4  ──►  P5 (integrate · dry-run · deploy · docs)
```

P0 first (defines handoffs). P1–P4 are independent and can be built in any order or in parallel —
recommended order follows the talk track for incremental demo-ability: **P1 (Sentinel) → P2
(Research) → P3 (AltSig) → P4 (Construction)**. P5 gates the release: green story-checks +
clean end-to-end talk-track run on the deployed app.

### Build priority (story-leverage order — not a deadline cut list)
Deadline is not the driver (the team owns scheduling). Build everything; this is just the order that
makes the demo coherent earliest: **P0 handoffs → P2 Document Delta (S1) → P3 forward signal (S3) →
P4 Option 2 (S4) → P1 dual breach.** Each is a full, real build — nothing here is "do it cheaply."
