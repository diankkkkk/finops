# Demo PRD: Fraud False-Decline Demo (issuer layer), Rev 3

> Rev 3, approved by Spencer 2026-10-26. It amends Rev 2 (gate-2 `docs/DEMO-PRD.md`, the newer copy; the pnl copy is older is replaced by this file). Rev 3 sections come first; the Rev 2 base text follows and holds wherever Rev 3 does not amend it. Each change cites the decision behind it. Voice: zero em dashes.

## What Rev 3 changes, in one table

| Area | Rev 2 | Rev 3 | Decision |
|---|---|---|---|
| Definition of done | Call-ready bar (§7) | Call-ready + kit released + FINS Demo Gateway submitted (§7a) | Spencer 10/26 |
| Lead figure on screens | Population rule in §4, but the build led with T4 | Screens lead with the §4 population: 12.2% to 6.3%, 48% fewer, catch 83.4% to 87.3%. T4 is the gate, behind Show data sources. Corrected 2026-11-16 from a live read of `fins_governed_bank` and `bank_pmt` `t4_offline_result` | Spencer 10/26 (Genie C6 kept) |
| Review band | Not stated | The proposal keeps a review band: decline 697, review 647 | Spencer 10/26 |
| T4 bar in code | 30% in §6, 20% in code | Code gates at 30% (`MAX_RATIO 0.70`) | Spencer 10/26 |
| F3 trainer | Ray-on-Databricks | AI Runtime (the champion v4 was trained there) | Best of breed, Spencer 10/26 |
| Chat tools | G3: exactly three read tools | Nine read tools, all READ, OBO, number-checked | Best of breed, Spencer 10/26 |
| Feed | FR-4: time-order replay | Time-order replay with oversampled declines, said on screen | Best of breed, Spencer 10/26 |
| "Live" | Only when `feature_source` is `rtm` | Live means live scoring: "Scored live by the endpoint, on replayed traffic." F4/T6 stay cut | Best of breed, Spencer 10/26 |
| F8 AI Gateway | Model calls through AI Gateway | A fraud-owned serving endpoint with AI Gateway usage tracking, an inference table and an agent rate limit | Spencer 10/26 |
| New features | none | F13 to F20 (kit coworker shell, agent console, budgets, override, reset, auditor, MCP, Genie close) | 10/23 to 10/26, STATUS |
| Workspace | `fevm-fraud-false-decline-demo` | Live demo on `fevm-disputes-demo`; F12 proven on a fresh FEVM AWS workspace | STATUS 10/22; Spencer 10/26 |
| Repo | `spencer-cook_data/...` | Moves to `databricks-field-eng` (Gateway precondition) | Spencer 10/26 |
| Run of show | T8: Spencer, twice | T8: Spencer with his own Approve on the final build, then Marc 10/29. Helper rehearsals are regression only | Spencer 10/26 |

## Header (changed rows)

| Field | Value |
|---|---|
| Status | Rev 3, approved by Spencer 2026-10-26. Supersedes Rev 2 where it amends it. |
| Repo | `spencer-cook_data/fraud-false-decline-demo`, moving to `databricks-field-eng` (Freshservice org migration, filed by Spencer). This file is mirrored in its `docs/`. |
| Workspace | Live demo: `fevm-disputes-demo` (CLI profile `disputes-demo`, bundle target `disputes`), app `fraud-ffd-ui`. F12 proof: a fresh FEVM AWS workspace, created after Spencer confirms the payload. |
| Kit | `databricks-field-eng/fins-coworker-kit` 1.3.0 (PRs #94 and #96), vendored as a released build. |

## 4. The hero experience (changed paragraphs)

Beats 1 to 4 are unchanged. The numbers they show change as follows.

**Population for every number on screen (binding, Genie C6, kept).** Beat 2's headline, beat 3's replay, the dock brief, the detail page's "Cases like it" and the proposal card use the three routing segments (5+ year tenure, cross-border travel, any channel, all tiers) on the 15-day test window, from `fraud_ops.t4_offline_result` segment rows. On the champion run that reads: false declines 12.2% to 6.3%, 48% fewer; fraud catch 83.4% to 87.3%; 33,669 good customers, 800 fraud (counts from the 10/26 run, not re-read on 11/16). Each row names its population and window. Corrected 2026-11-16.

**T4 is the gate, not the headline.** The tier-filtered hero cohort (12.8% to 7.9%, 38.7% fewer, 95% CI 35.5% to 41.7%, catch 83.2% to 87.5%, T4 job-226_588_016_245_831, read 2026-11-16) shows behind Show data sources, labelled "the gate". Corrected 2026-11-16. The Comparison intro no longer says "one basis"; it names the two it shows (the routing segments, and each source alone at 80% catch on validation for the matrix).

**The proposal keeps a review band.** Decline at 697, review at 647. The card prints the inputs of every ratio it states, so each figure reproduces from the printed numbers.

## 5. Functional requirements (changed and new rows)

| # | Requirement | Traces to |
|---|---|---|
| F3 | In-house model: XGBoost trained on AI Runtime, registered in Unity Catalog, TreeSHAP reasons inline. | Rev 2 F3; v4 champion (STATUS 10/23) |
| F8 | Portfolio agent (UC functions as tools) whose model calls go through a fraud-owned serving endpoint with AI Gateway usage tracking, an inference table in the fraud catalog, and a rate limit for the agent's service principal. The shared disputes and AML endpoints are not changed. | Rev 2 F8; Ron Q2 Unity AI Gateway |
| F12 | Packaged as a DAB with a `dev` target and one deploy command, proven by a recorded deploy into a fresh FEVM workspace from the org repo; README with Ed's design credit. | Rev 2 F12; FINS Demo Gateway reproducibility |
| F13 | Coworker shell from `fins-coworker-kit` (dock, waiting queue, checkpoint, record spine, dossier, identity chip), fraud as its first consumer. | Plan 10/23; kit-first 10/24 |
| F14 | Agent console in the dock: plan steps live, the number-checked answer streamed word by word (no unchecked number is shown), Tab ghost completion, history of answered turns, Advise and Draft modes, a visible error on any failed send. | Spencer 10/24 to 10/26; kit #95 |
| F15 | AI budgets: per-person tokens per UTC day (2M), the agent's per-run ceiling, request and approve with append-only events; a second approver approves every raise, and a requester can't approve their own (kit ADR 0008; self-approval turned off 2026-11-13 for coworker parity). | Spencer 10/24 to 10/25; 11/13 |
| F16 | Override with reason: an append-only record that never touches routing (kit ADR 0022). | Spencer 10/24 |
| F17 | Reset the demo: an approver's request row starts the reset job; the app SPs cannot write routing or start it. A demo tool, said so. | Spencer 10/24 |
| F18 | Auditor: a person in `fraud-demo-auditors` verifies the record under their own identity; Unity Catalog refuses their one write, on screen. | Plan 10/23 (S4) |
| F19 | MCP server: the same read tools plus two advisory drafts, no approve and no routing write, OBO. | Plan 10/23 (S5) |
| F20 | Genie close: six presenter questions answered by the Genie space under the asker's identity. | STATUS 10/24 |

**Amended stream rules.** G3 "exactly three read tools" becomes "read tools only, each READ, OBO and number-checked; today nine". FR-4 "replays test-window authorizations in time order" becomes "in time order, with declines oversampled (every fifth slot), said on screen; every rate on screen comes from the full test window".

## 6. Success criteria and gate tests (changed and new rows)

| Test | Pass when |
|---|---|
| T4 False decline is real | Unchanged rule (at least 30% lower at equal or better catch, threshold set on validation). The code bar matches: `MAX_RATIO 0.70`. Re-run on the champion after the change. |
| T5 Approval gate holds | Unchanged rule. Re-run at every deployed SHA, so "Try the write without an approval" shows a recorded result. |
| T8 Run of show | Spencer drives beats 1 to 4 and the Genie close on the final build, with his own Approve, in 6 minutes or less, without a restart; Marc Leprince repeats it on 10/29. Rehearsals approved by the rehearsal helper are regression checks, not T8. |
| T9 Gateway | The FINS Demo Gateway run on the org repo shows no red finding; yellow findings are fixed or listed with a reason. The Gateway is the source of truth. |
| T10 Kit release | The demo runs on a released `fins-coworker-kit` 1.3.0 (tag, wheel and UI tarball), not a dev build; the kit lock and certification match it. |
| T11 Fresh deploy | After the call (Spencer, 2026-10-27): T11 is the go/fins-demo migration starting Mon 11/2, which deploys from the org repo into the guild's environment. go/fins-demo gives one UC schema in a shared catalog and this demo uses seven (fraud, cardholder, transaction, ops, dispute, ml, idm_ext), so the migration includes collapsing them. A 10/27 attempt on a fresh FEVM workspace stopped at a run_as permission (servicePrincipal.user on the agent and app SPs) and was torn down; its serverless setup path is on branch g2-fresh for the migration. |

## 7a. Definition of done for 10/30 (new)

Done is all of the following, at one deployed SHA:
1. F1 to F20 as amended, with §7's cuts (F4/T6, F11 deferred) stated.
2. T2, T4, T5, T7 pass at that SHA; T1 stays a stated limit (§8).
3. T8 by Spencer, then Marc on 10/29.
4. T9 Gateway submitted with no red finding (the bar for 10/30); T10 kit released and vendored, or recorded unmet (vendored 1.3.0.dev6); T11 is after the call (the go/fins-demo migration from 11/2).
5. Every screen passes a density review against the disputes layout (screenshots at 1440 and 1920, Spencer reviews).
6. Deck, runbook, demo script and a 6-minute captioned screen-capture video match the build's figures, in the "Fraud play 10/30" Drive folder (.pptx for the deck).

Helper-approved rehearsals and green test suites are evidence toward done, not done.

## 8. Integrity requirements (changed bullets)

- Every number on screen comes from a gate table or a replay at render time and names its population and window. The lead figure is the §4 population; T4 shows as the gate.
- "Live" means live scoring: each authorization in the feed is scored by the endpoint at swipe time. The traffic is replayed from the test window, and the Feed screen says so: "Scored live by the endpoint, on replayed traffic." Features read "features from Lakebase, seeded in batch" unless `feature_source` is `rtm` (F4 is cut).
- The feed oversamples declines and says so: "Replayed in time order, with more declines than the test window has; every rate on screen comes from the full window."
- T1 is a stated limit: 322 ms p99 end to end (190 ms at the server) at 50 concurrent clients, against the 50 ms design target. Never claim the target is met.

## 9. Current status (2026-10-26)

Deployed 1216c33 on `fevm-disputes-demo`; helper rehearsal beats 1 to 4 PASS (17:04Z); T5 PASS at 21566cf; kit live PASS (deployed, partially evidenced). Update 2026-10-27: lead figures, review band, T4 30% bar, feed lines, 47x, density pass, streamed answers, T4L, and F8 (fraud-chat and fraud-agent AI Gateway services, live with inference tables) are done and verified. Open: org push (token scope), kit merge (fallback vendored dev6), fresh deploy (Wed), T8 (Spencer Wed, Marc Thu), video, Gateway submission (Wed).

## 10. Milestones (replaces the gate table rows after gate 2)

| When | Delivers | Owner |
|---|---|---|
| Mon 10/26 | Rev 3 approved; lead figures, review band, T4 bar, feed lines, 46.7x; T5 at the deployed SHA | Claude; Spencer approves Rev 3 |
| Tue 10/27 | Density pass (Spencer reviews screenshots), streamed answers, fraud-owned AI Gateway endpoint, Gateway fixes on a branch, kit PRs to Spencer | Claude; Spencer merges #94, #96 |
| Wed 10/28 | Kit 1.3.0 released and re-vendored if merged; deck, runbook and script updated; Spencer's rehearsal and the video; Gateway submission (T9, no red) | Claude, Spencer |
| Thu 10/29 | Marc's dry run; Naeem's auditor first press (Marc backup) | Marc, Naeem |
| Fri 10/30 | Live on the community call, on fevm-disputes-demo | Spencer |
| Mon 11/2 | go/fins-demo migration starts (T11) | Claude, Spencer |

---

# Rev 2 base text (holds wherever Rev 3 does not amend it)

> Product requirements for the fraud demo itself: what it is for, what it must prove, and how it is gated to the 10/30 launch. It is distinct from the Sales-Play PRD (`PRD.md`: why the field sells fraud, market, SAM, personas) and from the engineering spec (`BUILD-SPEC.md`, in the demo repo, started at gate 0: data model mapping, architecture, the design decision log, build process and plugins). Every requirement here traces to a Sales-Play PRD section. Decisions come from the 2026-10-19 grill with Spencer. Voice: zero em dashes.

## Header

| Field | Value |
|---|---|
| Artifact | Fraud false-decline demo, issuer layer |
| Owner | Spencer Cook (IC, accountable FE per `PRD.md` DoD) |
| Builder | Claude, on relentless, one run per gate. Gates are loosened checkpoints; Spencer reviews async and can send any gate back. |
| Status | Rev 2, approved by Spencer 2026-10-19. Gate 0 in progress. Rev 2 folds in the adversarial review: concrete test thresholds, generator targets, the revenue formula, compute preflight at gate 0. |
| Launch | Fri 2026-10-30, Banking & Payments community call, IC slot (15+ min) |
| Repo | `spencer-cook_data/fraud-false-decline-demo` (private, created 2026-10-19), packaged as a DAB. This file is mirrored in its `docs/`. |
| Workspace | FEVM workspace `fevm-fraud-false-decline-demo`, AWS us-west-2, created 2026-10-19, expires 2026-11-18 (extension to mid-December to be requested, Genie P4) |
| Design credit | Architecture pattern from Ed Bullen's EMEA bank-fraud demo (`ed-bullen_data/dbx-bank-fraud`, HSBC Payments). Pattern rebuilt, no code copied. |
| Sales-Play PRD | `PRD.md` (§1 false-decline economics, §3 demo-build contract, §4 phased rollout) |
| Action plan | `LAUNCH-ACTION-PLAN.md` |

## 1. Problem and context

The fraud play is PRD-complete (DoD closed 2026-10-14) and sits in Capability & Demo, but it has no demo. The Trello Sales Play components 4 (demonstrable capability), 5 (demo recording and script), 6 (pitch deck), and 8 (implementation artifact) are open. A play launched without them is a talk, not a release.

The story the demo has to carry is Jen Miller's issuer reframe from the v2 GTM review (`PRD.md` §1, deck slide 8). For an issuer, false declines cost far more than fraud: an estimated $213B globally in 2025, about 6x the $33.8B in worldwide card fraud losses, and 73% of falsely declined customers reach for another card on the spot. So the demo leads with the good customer approved, not the fraudster caught.

Ed Bullen's EMEA demo proves the real-time scoring pattern (simulator, Model Serving, Lakebase speed layer, explain agent) and opened the door at HSBC Payments. It runs on PaySim bank transfers, scores one model, and has no issuer layer. This demo rebuilds that pattern on card authorizations and adds what the issuer buys: several score sources compared on one governed plane, routing by segment, and agents over the portfolio with a human approving every change.

## 2. Goals and non-goals

**Goals.**
1. Make the false decline visible and fixable live: a good customer declined, the governed comparison that shows they should have been approved, and the approved change that approves the next one.
2. Show the issuer model shop: four score sources landed, compared on the same labeled outcomes, and served behind one endpoint (`PRD.md` §3 model-portfolio control plane).
3. Show agents over the governed portfolio with the irreversible step held by a human (`PRD.md` §3 "Agentic workflows over the portfolio").
4. Be the launch's demonstrable capability (component 4) and the base for the recording (component 5).
5. Stay integrity-correct at every on-screen claim (§8).

**Non-goals.**
1. Not a production system or a customer deployment.
2. Not the authorization edge. The demo returns a score and a recommendation; the issuer host or decisioning platform executes the decision (`PRD.md` §3 boundary).
3. Not PCI or real PAN. Synthetic, non-PAN data only.
4. Not real vendor output. Every score source is simulated.
5. Not OpenSharing cross-org delivery. That stays documented, per `PRD.md` §4.

## 3. Users and usage scenarios

- Spencer drives it on the 10/30 call: 15+ minute slot, on a rehearsed path.
- P&L and FINS SAs drive it with an issuer's fraud and card leadership after it passes the customer-safe bar (§7), using the recording and script first.
- Naeem / the demo factory can register it as a data-bank tile next to Disputes, since the data sits in the industry data model shape.
- Ed Bullen and Peter Stern see their pattern extended to card issuing, which feeds back into the FS demo catalog work.

## 4. The hero experience

Four beats, scripted in `demo-script.md` (component 5, written alongside the build):

1. **The decline.** A live authorization feed. A long-tenure premium cardholder's travel purchase is declined: the network score alone pushed it over the issuer's decline threshold (the routing table's static rules don't fire on it; data-driven per gate 1). Ground truth says it was a good customer. The screen shows the interchange and the customer at risk.
2. **The compare.** The same authorization, scored by all four sources on the governed plane. The issuer's in-house model, with TreeSHAP reasons inline, would have approved it. The comparison view shows this is a pattern, not one transaction: false-decline rate by source by segment, on labeled outcomes.
3. **The agent.** An agent watching the portfolio flags the over-declined cohort (cross-border travel, high tenure). It proposes a routing change for that segment, with the replayed impact: approvals recovered and the fraud-loss delta at the same risk appetite.
4. **The approval.** A human approves in the app. The change lands as a new governed version of the routing table, with the approval, the agent's model calls, and the data it read all attributable under one identity model. You approve; the next one is recommended for approval: one more authorization from the same segments, sent on cue and scored live by the endpoint, shows decline under version N and approve under version N+1, both real endpoint responses (Genie S10/S17, Spencer 2026-10-20). Databricks recommends; the issuer host decides.

Close on the offer, not a scaled number (Strategy v2, Spencer 2026-10-20): fewer good customers declined over the 15-day replay window (net, with the gross pair alongside, Genie S20), and revenue kept = that count x mean ticket of the recovered authorizations (one stated currency) x an assumed 2% interchange, minus the fraud-loss change. Label under the figure: "From synthetic data. Gross interchange at an assumed 2%, before rewards cost, net of the fraud-loss change shown." No annualized or per-1M-cardholder figure (dropped, Genie S14/S15). The ask: "Bring three months of your authorizations and the score columns you already buy. In two weeks we show you this matrix on your data." Lost top-of-wallet (the 73%) is named, not monetized.

Beat 2 is a matrix, not a winner (Genie N6, Spencer 2026-10-20): false-decline rate and catch by source across the segments with enough fraud, each source thresholded on validation (C14). The issuer model wins the hero segments; at least one other segment is won by another source (synthetic-identity fraud on young accounts, which the bureau score sees and the issuer's behaviour features don't). The line on screen: "No single source wins everywhere. Route by segment."

Population for every number on screen (Genie C6, Spencer 2026-10-20): the beat 2 comparison row and the beat 3 replay both use the three routing segments (5+ year tenure, cross-border travel, any channel, all tiers) on the 15-day test window, read from `fraud_ops.t4_offline_result` segment rows. T4 stays the gate on the tier-filtered hero cohort. Each row names its population and window.

## 5. Functional requirements

| # | Requirement | Traces to |
|---|---|---|
| F1 | Synthetic card authorizations in the Databricks Payments & Fintech industry data model shape, each with a ground-truth label (fraud / good), so false declines are measurable. History plus a live simulator. Non-PAN tokens. Generator targets (detail in `BUILD-SPEC.md`): ~50K cardholders, ~5M authorizations over 90 days, fraud prevalence ~0.15%, segments by tenure x channel x cross-border x MCC, and a documented bias that makes the simulated network score over-decline cross-border travel for high-tenure customers. | `PRD.md` §3 demo-build contract (synthetic non-PAN) |
| F2 | Four score sources per authorization, shown as Network score, Consortium score, Bureau score and Issuer model (neutral labels, §8). The first three are simulated columns with deliberate, documented biases by segment. The in-house model is a real trained model. A footer on every screen: "All vendor scores simulated." | `PRD.md` §1 model shop (Jen, v2 second pass) |
| F3 | In-house model: XGBoost trained on Ray-on-Databricks, registered in Unity Catalog, TreeSHAP reasons returned inline with the score. | `PRD.md` §3 demo-build contract |
| F4 | Real-time feature freshness: a Spark Real-Time Mode pipeline computes velocity and behavior features from the stream and writes them to a Lakebase online store. | `PRD.md` §3 reference architecture |
| F5 | One synchronous scoring endpoint on Model Serving: feature lookup, the four scores, and a segment routing table that picks the deciding source and threshold per segment. Returns score, recommendation, and reasons. | `PRD.md` §3 sub-50ms scoring call; segment-aware routing |
| F6 | Live app (FastAPI + React on Databricks Apps, Ed's pattern): authorization feed, transaction detail with all four scores and reasons, and the source-by-segment comparison view. | Ed's Point 4 pattern; `PRD.md` §3 model-comparison-by-source |
| F7 | Model comparison on labeled outcomes with MLflow evaluation: false-decline rate, fraud catch, and approval rate by source by segment, refreshed on a schedule. | `PRD.md` §3 model portfolio |
| F8 | Portfolio agent (Agent Framework, model calls through AI Gateway, UC functions as tools) that detects an over-declined cohort and drafts a routing change with replayed impact. | `PRD.md` §3 agentic workflows |
| F9 | Human approval in the app before any routing change applies. Approval writes a new version of the routing table. The agent cannot apply a change itself. Governance reuses the Disputes kit pattern (OBO, HITL gate, AI Gateway logging). | `PRD.md` §3 "irreversible calls stay with your people" |
| F10 | Rules replay: rerun the last N days of authorizations under the proposed rule or routing set and report approvals recovered and fraud-loss delta. | `PRD.md` §3 rules optimization (2.40 #1, Marc 8/20) |
| F11 | Explain on demand: a generated summary per flagged transaction naming the top risk signals and a defensible action. | `PRD.md` §3 GenAI alert triage |
| F12 | Packaged as a DAB with one deploy command into a fresh workspace, plus a README with Ed's design credit. | Launch component 8 (starter kit) |

## 6. Success criteria and gate tests

Gate tests are pass/fail. Numbers come from the `PRD.md` §3 demo-build contract.

| Test | Pass when |
|---|---|
| T1 Latency | Synchronous score p99 under 50ms including the feature lookup, under a 60-second burst from 50 concurrent clients. Achieved QPS reported next to the 5,000 TPS production design target (`PRD.md` §3). Serving overhead and end-to-end reported separately. |
| T2 Explainability | TreeSHAP reasons return inline on every in-house score. |
| T3 Triage quality | 80% or better scored 2 on a 50-alert sample, rated by Spencer. Rubric: 2 = names the top two risk signals (matching the TreeSHAP top features) and a defensible action; 1 = partly right; 0 = wrong or invented signal. Reported next to the rating: the share of alerts whose top two signals match the TreeSHAP top two, computed automatically (Genie A4). The pass rule stays Spencer's rating. |
| T4 False decline is real | In the hero segment, the in-house model's false-decline rate is at least 30% lower than the network score plus rules, at equal or better fraud catch, on the labeled history. The decline threshold is set on a separate validation window, at the baseline's catch plus a 2 standard-error margin (Spencer, 2026-10-20), and never on the test window. The hero transaction sits in that segment. |
| T5 Approval gate holds | An attempt by the agent to apply a routing change without human approval fails, and the failure is visible. Planted-failure check, not a described one. |
| T6 Freshness | After a simulated burst on one card, the velocity feature in the online store reflects it within 1 second at p95 (RTM band p99 ~215-392ms per `PRD.md` §3, plus the write). Measured separately from T1. |
| T7 Data hygiene | No PAN-shaped values anywhere in the catalog (pattern scan). |
| T8 Run of show | Spencer drives all four beats end to end in 6 minutes or less (the run-of-show allotment), without a restart, twice in a row. |

## 7. Scope and the two bars

**In for 10/30:** F1 to F12, the full issuer layer.

**Cut order if behind (Genie R3 v2, Spencer 2026-10-20), first to last:** (1) F4 and T6 real-time features (keep the batch seed with honest labels), (2) kit conformance (AC-24) and gateway telemetry checks (AC-12), (3) the 15-minute agent schedule and AC-13, (4) the live feed simulator (beat 1 opens on recent authorizations plus the injector), (5) F10 rules replay (the beat 3 row reads "Projected from the comparison", from F7), (6) F11 explain-on-demand. Protected to the end: the decline beat, the four-source comparison, the agent proposal with human approval, and the routing-table read inside F5, so an approval always changes the next decision (Genie C7, Spencer 2026-10-20).

**Two bars,** as the Disputes build taught (`PRD.md` §4 effort note: deployable fast, then a month of hardening):
- **Call-ready (10/30).** Spencer drives it on the rehearsed path. Known rough edges are fine off that path.
- **Customer-safe (after the call).** An SA can drive it with an issuer in the room: SP grants verified as the invoking principal, cache correctness, cross-compute orchestration stable, and the governance checks pass: every gate test runs as the invoking principal, no hard-coded catalog (AC-2 scan), the T7 PAN scan, and T5's two-layer refusal (Genie A9). Budget: the `PRD.md` §4 hardening band of 3-5 weeks.

**Out:** OpenSharing cross-org delivery; graph features; SAR generation; multi-region; real vendor integration.

**Amends PRD.md §4.** The play PRD says "document but don't build the segment-aware routing pyfunc." This demo builds it (F5), because the false-decline story needs a change the agent can propose and a human can approve. It stays cut-second in the order above.

## 8. Integrity requirements (binding)

- All vendor scores are simulated. The footer stays on every screen and in the recording. Sources carry neutral labels on every screen, slide, fixture and script line: Network score, Consortium score, Bureau score, Issuer model (Genie C12, Spencer 2026-10-20). Schema enums keep their names. Never say or imply the demo shows real output from any network or vendor.
- Every number on screen comes from a gate table or a replay at render time, and names its population and window. No hand-typed figures.
- Features are called live only when the response's `feature_source` is `rtm`. Batch-seeded features read "features from Lakebase, seeded in batch".
- Databricks feeds the authorization edge and doesn't replace it. The demo shows a score and a recommendation, not an approve/decline executed by Databricks.
- Two latency numbers, kept apart: the synchronous scoring call (T1) and the RTM feature-freshness path (T6). Never merge them into one SLO.
- T1 is a stated limit (2026-10-21): at 50 concurrent clients (about 515 requests per second) the scoring call's end-to-end p99 is 288 ms against the 50 ms target; the Lakebase feature lookup dominates. A single request scores in about 30 ms at the server. Screens show the request's own `timing_ms`; never claim the 50 ms at-swipe target is met.
- Model Serving is single-region HA. Say it if asked about the at-swipe tier.
- Lakebase Autoscaling is not PCI-live until ~Q3 FY27 (DB-I-11885). The data is non-PAN, so the demo is fine, and the boundary is named for production.
- The agent proposes, a human approves. No auto-decline, no self-applied change.
- Revenue and interchange figures carry their assumptions on screen ("Assumes a 2% interchange rate"), never "representative" or "illustrative".
- DI Pro numbers (false positives down more than 85%, ~143B txns/yr) are used on the internal call per Spencer's 10/19 call. They stay off customer-facing slides and the recording until Andrew Brown clears them.
- There is no issuer reference yet. The demo is a reference build, not a customer story.
- The fraud mix is planted and said so (Genie A12). Internal-call line: "The fraud mix in the hero segment is planted by the generator to make the pattern visible. On your data, the bake-off measures it." (Spencer may edit.)

## 9. Current status

Gate 0 closed 2026-10-19. PRD approved; repo created (`spencer-cook_data/fraud-false-decline-demo`); FEVM workspace live (`fevm-fraud-false-decline-demo`, AWS us-west-2, expires 2026-11-18); industry data model auth entities confirmed (`transaction.authorization`, `fraud.score_event`, `fraud.rule_version`) with three extensions in `BUILD-SPEC.md` §1; design settled (`BUILD-SPEC.md` §4 D1-D16, §5). Compute preflight passed on the 2026-10-19 rerun (`preflight/results-2026-10-19.json`, serving.pass = true after an experiment-path fix): RTM and Ray on DBR 19.9 (meets D8's 18.3+ floor), serverless Model Serving. RTM ran a Rate source only; the Kafka source and native Lakebase sink are proven before any T6 work (Genie P6). Status 2026-10-20: gate 1 at 16 of 24 ACs; the endpoint is live (v3); T4's first real run (27599f1, 10/20) cut hero false declines 91% but caught 89.5% against 94.0%, and a workspace check showed the issuer model winning every segment at about 0% false declines, so the generator got a realism pass (knob iteration 2) and a fresh holdout seed. **T4 passed 2026-10-21 at 9a35d0d, seed 20261020:** on the 15-day test window, hero cohort (5+ year cardholders, cross-border card-not-present travel, platinum and enterprise), network score plus rules declined 18.4% of good customers and the issuer model 10.3% (43.9% fewer, 95% interval 40.6% to 47.2%), catching 95.5% of fraud against 92.7%. Both plants fail on the false-decline clause. In the four-source matrix (80% catch per segment), a non-issuer source wins young-account online retail and the issuer model wins the hero segments. Gate 1 finishes with T2 and T1 on 10/21. Open: Confluent Cloud trial (Spencer) for F4/T6.

## 10. Milestones, gates, and the launch package

| Gate | Date | Delivers | Tests | Owner |
|---|---|---|---|---|
| 0 | Mon 10/19 to Tue 10/20 | PRD approved; FEVM workspace and repo created; `BUILD-SPEC.md` started with the data generator spec; industry data model auth entities confirmed; compute preflight: serverless Model Serving, classic RTM (DBR 18.3+, for the native Lakebase sink, D8; passed on DBR 19.9), and classic Ray each run a hello-world job in the workspace | Preflight passes | Claude builds |
| 1 | Thu 10/22 | F1 to F5: data, four scores, trained model, live endpoint (RTM features move to F4/T6, waiting on Confluent) | T1, T2, T4 offline, T7 (T6 when the Confluent keys land) | Claude; Spencer reviews async |
| 2 | Mon 10/26 | F6 to F9: app, comparison, agent, approval gate. Hero beats 1 to 4 end to end | T4, T5 | Claude; Spencer reviews async |
| 3 | Wed 10/28 | F10 to F12, rehearsal, DAB clean deploy | T3, T8 | Claude, Spencer drives |
| Launch | Fri 10/30 | Live on the community call | Day-of health check | Spencer |

Gates are checkpoints, not hard stops (loosened by Spencer 2026-10-19). Each gate's tests are its exit criteria; a passing gate rolls into the next, and Spencer can send any gate back. The §8 integrity rules and T5 don't loosen. Build loop, plugins and merge rule: `BUILD-SPEC.md` §5.

Launch components this PRD tracks (Trello Sales Play checklist, `scripts/trello-sales-play-sync/sync.py:39-41`):

| # | Component | Deliverable | Due |
|---|---|---|---|
| 4 | Demonstrable capability | This demo, call-ready | Gate 3, 10/28 |
| 5 | Demo recording and script | `demo-script.md` written with the build; Spencer records a 5-7 minute walkthrough | Script at gate 2; recording 10/28 to 10/29 |
| 6 | Pitch deck | The 27-slide v2 review deck (`plays/disputes-demo/App feedback request/fraud-deck/Fraud Prevention at Scale.html`) cut for the field: drop the internal SAM tables and the GTM ask, fix the play number, add the demo, Ed's credit, and the field ask. Rebuilt as branded Google Slides with `databricks-slides`. | Draft Fri 10/23 |
| 8 | Implementation artifact | Phased implementation guide from `PRD.md` §4: Land, Expand, Scale, each with entry criteria, components, and the PCI and SR 11-7 checkpoints. Points to the DAB as the starter kit. | Mon 10/27 |

## 11. Risks and open questions

| Risk | Mitigation |
|---|---|
| Schedule: the full layer in 11 days against the signed 6-8 week estimate | The two bars and the cut order (§7). Gates force the call early. |
| Three-config orchestration (serverless serving, classic RTM, classic Ray), the top schedule risk named in `PRD.md` §4 | Compute preflight at gate 0, before any data or app work. |
| The industry data model may not have an authorization entity with response codes | Confirm at gate 0. If missing, add it as a model-native extension, as Disputes did with `reason_code_ref`, and route it upstream. |
| SP grants: the app SP silently 42501s on a read chain it lacks (Disputes lesson) | Gate tests run as the invoking SP, not the owner. Grants in versioned IaC. |
| FEVM quota or region limits for RTM classic compute | Check quota when creating the workspace. |
| Simulated scores read as a real network's output, with a large renewal signing 10/30 | Resolved: neutral source labels everywhere (§8, Genie C12). Footer stays. |
| The workspace (expires 2026-11-18) and the scoring SP secret (30-day life, about 11/19) both expire inside the 3-5 week hardening | Request the FEVM extension to mid-December now; rotate the secret on a dated tracker item (Genie P4). |
| The signed play PRD's FE sign-off covers documenting the routing pyfunc, not building it (§7 amends `PRD.md` §4) | Amendment note to Louis Bedard, the FE sign-off owner: built for the demo only, no customer code (Genie C4). |
| The SA witness line before the customer-safe bar | Marc Leprince runs the protected path with Spencer on 10/29 (the T8 witness); the line on the call is about that run (Genie C8). |
| Recording slips if gate 3 slips | Record the protected path first. The live call is the fallback recording. |

Open question for the owner: none blocking. Genie review round 1 dispositions are logged in `prd_gate1.md` parent notes.
