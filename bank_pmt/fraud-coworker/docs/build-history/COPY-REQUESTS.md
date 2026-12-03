# Copy requests: deck and demo script

Running list of changes this repo asks for in two files it does not own:

- the deck, now v4: `~/pnl/plays/fraud-prevention/assets/genie-design/brief-deck-v4.md` (the Genie Design brief; slide numbers below are v4's, S1 to S17)
- the script, `~/pnl/plays/fraud-prevention/demo-script-draft.md` (proposed edits as a diff next to it: `demo-script-draft.PROPOSED-2026-10-23.diff`)

fraud-strategy-dashboard owns both. This lane never edits or commits them. Each request gives the current text, the proposed text, why, and its source in this repo. App copy is cited from gate-2 source, because the app redeploy is pending and the live screens may still show the older copy.

Rules:

- Numbers stay `{field}` placeholders until the frozen gate rows post. The integrator posted them on 2026-10-24 (gate-2 a9bdd22); each value is in the Filled column of the number key with the `run_id` it came from.
- No number is taken from the 10/21 evidence (`docs/coworker/evidence/gate-rows-381a917.json`). It predates the fresh-seed regenerate.
- Segment counts are never fixed in copy. They come from the live proposal card.
- No em dashes. Short sentences.

Opened 2026-10-22 (lane g2-docs). Renumbered to deck v4 and reconciled against gate-2 source 2026-10-23 (branch g2-copyreq, base 40084d5).

## Number key

Every placeholder below comes from one of these rows. "Hero T4 row" means `ops.t4_offline_result` with `plant = 'none'`, `scope = 'hero'`, `split = 'test'`, `passed`, latest `run_ts`, from the frozen T4 run.

| Placeholder | Source row and column | Filled (value, run_id) |
|---|---|---|
| `{fdr_baseline}` | Hero T4 row, `fdr_baseline` (today's routing: network score plus rules) | 12.8%, job-123_950_159_061_561 |
| `{fdr_inhouse}` | Hero T4 row, `fdr_inhouse` | 7.3%, job-123_950_159_061_561 |
| `{relative_reduction}` | Hero T4 row, `relative_reduction`. The T4 bar is at least 20% (`MAX_RATIO` 0.80) | 42.7%, job-123_950_159_061_561 |
| `{ci_low}`, `{ci_high}` | Hero T4 row, `ci_low`, `ci_high` (bootstrap 95% interval) | 39.7% to 45.8%, job-123_950_159_061_561 |
| `{catch_inhouse}`, `{catch_baseline}` | Hero T4 row, `catch_inhouse`, `catch_baseline` | 86.3% (issuer), 83.2% (baseline), job-123_950_159_061_561 |
| `{holdout_status}` | The same run's `ops.gate_run` row, `config.holdout_status` | fresh, job-123_950_159_061_561 |
| `{matrix_catch}` | The same run's `ops.gate_run` row, `metrics.matrix_catch` (gate 1 `MATRIX_CATCH`) | 80%, job-123_950_159_061_561 |
| `{ratio}`, `{n_days}` | The proposal's card in `ops.routing_proposal` (`numbers.ratio`, `numbers.n_days`), from the agent run | 46.7x, 15 days (live proposal at reset, replay on T4 job-123_950_159_061_561) |
| `{net}`, `{approvals_recovered}`, `{newly_declined_good}` | Same proposal, `ALL` replay row: `net_good_declines_avoided`, `approvals_recovered`, `newly_declined_good` | approvals_recovered 2,101 (live proposal at reset, replay on T4 job-123_950_159_061_561) |
| `{fraud_caught_proposed}`, `{fraud_caught_current}`, `{n_fraud}` | Same proposal, `ALL` replay row | 687 (proposed), 667 (current) (live proposal at reset, replay on T4 job-123_950_159_061_561) |
| `{fraud_loss_delta}` | Same proposal, `ALL` replay row (shown as "unchanged", "up $x" or "down $x") | down $27,708 (live proposal at reset, replay on T4 job-123_950_159_061_561) |
| `{revenue_kept}`, `{avg_ticket}` | Same proposal, `ALL` replay row | $65,602 net, $901.82 (live proposal at reset, replay on T4 job-123_950_159_061_561) |
| `{segment_count}`, `{decline_threshold}` | Same proposal's card, `numbers.segment_count` and `numbers.decline_threshold` (`src/agent/card.py:167`). On current data the count is 3 (T3MXTRV, T3OXTRV, T3PXTRV), the live proposal. | 3, threshold 697 (t* 696.68, T4 job-123_950_159_061_561) |
| Hero fields (name, tenure year, tier, merchant, city, amount, local time) | The beat 1 hero row named in `~/pnl/plays/fraud-prevention/working-sessions/DATA-RESULTS-2026-10-22.md` (synthetic cardholder, merchant and city) | Avery T., since 2014, platinum, Northwind Grand Hotel, Rome, EUR 257.01, 21:29; auth 174200072492 |
| Beat 1 and 2 scores | The live card after the app redeploy, printed by `scoreText` (`app/src/fraud_false_decline_demo/ui/lib/contract.ts:33`): 0 to 999, `<1` below 0.5 | 743 / 290 / 432 / <1 (network, consortium, bureau, issuer), auth 174200072492, scored by the champion of T4 job-123_950_159_061_561 |
| `{score}`, `{N}`, `{N+1}` | `ops.injector_pick` row from the frozen `injector_pick` run (`issuer_score`, `routing_version`), and the routing version after approval | 174200072492, routing version 1 at pick, 2 after approval (run_id: pick-b5064809ba6d, reset 2026-10-24 17:11Z) |

## Requests

Status key: **open** (not yet in the deck brief or the script diff), **in brief** (in brief-deck-v4.md, waits on a Genie Design pass), **in diff** (in the script diff, waits on the script owner), **void**.

### CR-1. Deck S10 "What's underneath", write protection: the app SP does not write

- **Status:** in brief, one gap.
- **Current (v4 S10):** "Write protection, three layers: The approval broker (exact digest), the UC grant (MODIFY only to fraud-demo-approvers, no service principals), the Lakebase role (only the approver's OBO role writes the active row)."
- **Proposed:** add "approver distinct from proposer" after "exact digest". Keep the S10 note: "The test tries both against all three layers." Wherever governance is described in full (S10 notes, the script reveal), use the governance sentence verbatim: "Three layers: the approval broker (exact digest, approver distinct from proposer), the UC grant (MODIFY on fraud.rule_version to fraud-demo-approvers, which has no service principals), and the Lakebase role (only the approver's OBO role may upsert the active row). T5 tries the agent SP and the app SP against all three."
- **Why:** Decision of 2026-10-22. The active routing row is upserted only under the approver's OBO Lakebase role. The app SP has no write on either path. The live record agrees: `fraud.rule_version` 2056002 has approved_by and last_modified_by the approver.
- **Source:** `docs/BUILD-SPEC.md` (amendment "approver-OBO Lakebase writer"), `src/schema/grants/gate2_grants.sql`, `src/schema/grants/gate2_lakebase_grants.sql`.

### CR-2. Script Beat 4, THE TRAIL row

- **Status:** in diff.
- **Current:** "Proposal drafted by the agent's service principal. Written by the app's service principal through the approval broker, with you recorded as approver. The agent's model calls are logged through AI Gateway."
- **Proposed:** "Proposal drafted by the agent's service principal. Approved by you through the approval broker and written under your own identity. No service principal can write it. The agent's model calls are logged through AI Gateway."
- **Why and source:** same as CR-1.

### CR-3. Script Beat 4, presenter note and reveal line: one injector mechanism

- **Status:** open (not in the diff yet).
- **Current:** "Scripted authorization, scored live by the endpoint. Version {N} result from the same request, before approval." and "Version {N} computed in the same request, before approval."
- **Proposed (both places):** "Scripted authorization, scored live by the endpoint. The version {N} response was recorded before approval. It sits next to the version {N+1} response sent now."
- **Why:** One injector mechanism. The pre-approval response is saved in `ops.injector_pick` and shown next to the post-approval response. The app labels the two sides "Recorded at pick" and "Sent now".
- **Source:** `src/sim/injector_pick.py` (module docstring), `app/src/fraud_false_decline_demo/ui/routes/proposals.tsx:138` and `:139`.

### CR-4. Deck S9 "A person approves": the version pair

- **Status:** open, notes only.
- **Current (v4 S9):** no version line on the slide.
- **Proposed:** keep the slide as it is. Add to the S9 notes: "On screen: Recorded at pick, routing version {N}: decline. Sent now, version {N+1}: approve."
- **Why and source:** same as CR-3. The v3 bullet this replaced is gone in v4.

### CR-5. Script Beat 2, CASES LIKE IT: name routing version 1

- **Status:** open (the diff keeps "network score plus rules"; this CR replaces that).
- **Current:** "...the network score plus rules declined {field}% of good customers. The issuer model declined {field}%, {field}% fewer (95% interval {field}% to {field}%). Fraud caught: issuer model {field}%, network score plus rules {field}%."
- **Proposed:** "Last 15 days, 5+ year cardholders on cross-border travel, card present, online and mobile (platinum and enterprise), against routing version 1 (the network score, plus a static rule where one fires). Routing version 1 declined {fdr_baseline} of good customers. The issuer model declined {fdr_inhouse}, {relative_reduction} fewer (95% interval {ci_low} to {ci_high}). Fraud caught: issuer model {catch_inhouse}, routing version 1 {catch_baseline}."
- **Also:** drop "Values fill from DECISIONS.md Results (three-segment T4, fresh data) on 10/26." The presenter note says "Values fill from the frozen T4 gate row, posted 10/25" and gives `{holdout_status}`.
- **Why:** T4's baseline stays version 1 after an approval, so the app now names the version, not "today's routing". "Today's routing" stays for the replay (CR-7). The T4 bar in code is 20% (`MAX_RATIO` 0.80). Both DEMO-PRD copies still say 30%, and DECISIONS.md has no entry for the change: flagged to the integrator, so do not say a bar on screen.
- **Source:** `app/src/fraud_false_decline_demo/ui/lib/contract.ts:57` (`AGAINST_V1`), `app/src/fraud_false_decline_demo/ui/routes/auth.$authorizationId.tsx:151`, `src/gates/t4_offline_eval.py:32`.
- **Source on screen (2026-10-24):** CASES LIKE IT reads `/api/cases/{segment}` (ops.t4_offline_result, hero segments, last 15 days), not the T4 test row. At the freeze: 12.2%, 5.9%, 83.4% to 85.9% (job-123_950_159_061_561). The test-row figures (12.8% to 7.3%, CI 39.7 to 45.8%) belong to deck slide 7 only. The script keeps its numbers.

### CR-6. Deck S7 and script Beat 2 reveal: the comparison basis

- **Status:** in brief (S7); in diff (script reveal).
- **Current (v4 brief before 10/23):** "Every source held to the same 80% fraud catch, per segment."
- **Proposed:** "Each source at 80% fraud catch on validation, segment by segment, then measured on the last 15 days." The 80% is the record's `matrix_catch`; write `{matrix_catch}` until the frozen row posts.
- **Why:** This is the sentence the Comparison screen prints, from the record's own field. See CR-13 for what the matrix compares.
- **Source:** `app/src/fraud_false_decline_demo/ui/lib/contract.ts:61` (`matrixCatchText`), `app/src/fraud_false_decline_demo/ui/routes/comparison.tsx:53` and `:95`.
- **Check at fill time:** the frozen matrix still has the bureau score winning young-account online retail (S7 says so).

### CR-7. Script Beat 3, THE PATTERN, THE CHANGE and REPLAY rows: quote the agent card

- **Status:** in diff (THE PATTERN, THE CHANGE); REPLAY open.
- **Proposed THE PATTERN:** "Good customers among {label} are declined {ratio}x more often than everyone else (all card tiers, last {n_days} days)." The card then adds one "Left out:" sentence per hero segment it does not route. Read them as written.
- **Proposed THE CHANGE:** "Route the {segment_count} segment(s) for {label} to the issuer model, with a decline threshold of {decline_threshold}." No fixed "640".
- **Proposed REPLAY, LAST 15 DAYS:** "{net} fewer good customers declined, against today's routing ({approvals_recovered} approved, {newly_declined_good} newly declined). Fraud caught: {fraud_caught_proposed} of {n_fraud}, was {fraud_caught_current}. Fraud loss: {fraud_loss_delta}."
- **Why:** The agent writes these rows and a copy scorer checks them against the replay. "Fewer good customers declined" is the net count.
- **Source:** `src/agent/card.py:109` to `:117` (left out), `:120` (`segments`), `:149` to `:158`; `app/src/fraud_false_decline_demo/ui/routes/proposals.tsx:269`; `src/agent/copy_scorers.py`.

### CR-8. Deck close and script Close: revenue kept

- **Status:** void (2026-10-23).
- **Proposed:** no change. Keep the current deck and script wording ("net of the fraud-loss change shown").
- **Why void:** g2-app-live c55ea92 is merged (in base 40084d5). `revenue_kept` is now net of the fraud-loss change, at the mean recovered ticket, so the script's "net of the fraud-loss change shown" is right. Keep the current wording, with `{avg_ticket}` as the mean recovered ticket.
- **Source:** `src/schema/functions/replay_routing.sql:90`, `src/agent/card.py:160` to `:162`, `app/src/fraud_false_decline_demo/ui/lib/contract.ts:49` (`REVENUE_KEPT_NOTE`), `app/src/fraud_false_decline_demo/ui/routes/proposals.tsx:281` and `:286`.
- **Live caveat:** proposal prop-20261022-1 was computed at 16:33 on 10/22, before c55ea92. Its revenue kept (571.66) is the gross figure under a "net" label. The next agent run fixes it. Do not quote that card.

### CR-9. Script Beat 4, APPROVED row: version and count

- **Status:** in diff.
- **Proposed:** "By [presenter], 10/30, 11:42. Routing version {N+1} is live for {segment_count} segment(s)."
- **Why:** The version on the day is the re-seed plus one, and the count is the live card's (CR-12).
- **Source:** `ops.injector_pick.routing_version`, `src/sim/injector_pick.py`, `src/agent/card.py:167`.

### CR-10. Deck S10: the Genie line (optional)

- **Status:** open, optional. Superseded for the close by CR-15.
- **Proposed (added S10 card or note):** "Ask about this: Genie answers on the comparison and the decline, under the signed-in user's identity."
- **Why:** The Genie calls run as the user. The app SP never calls Genie.
- **Source:** `docs/integration/g2-genie.md`, `app/src/fraud_false_decline_demo/ui/components/fraud/ask.tsx:1`.

### CR-11. Deck S5 or S11: the as-built figure

- **Status:** open, waiting on Spencer's review of the figure (W5). Don't place it before that.
- **Proposed:** use `docs/architecture/as-built-16x9.png` on S5 "The demo: four beats" or next to S11. S11 now shows the reference architecture, cropped to the diagram body.
- **Source:** `docs/architecture/as-built-16x9.svg`, `docs/architecture/render-16x9.sh`.

### CR-12. Deck S8, S9 and script Beats 3 and 4: the strict segment rule and the live count

- **Status:** in brief (S8, S9); in diff (script).
- **Proposed (S8):** "It proposes one change: route {segment_count} over-declined segment(s) to the issuer model, with the replayed impact over the last 15 days. A segment qualifies only if the issuer model declines fewer good customers and catches no less fraud there."
- **Proposed (S9, script Beat 4):** "the approved segment(s)" wherever the copy said "those segments" or "the same segments". Never a fixed "three".
- **Presenter note:** "On current data it routes three segments: 5+ year cardholders on cross-border travel, in person, online and mobile. If asked, that is the rule working."
- **Why:** Spencer chose the strict rule (2026-10-23). The agent checks each segment on its own, in order: the pattern, fewer good customers declined, no less fraud caught.
- **Source:** `src/agent/card.py:73` to `:90` (`segment_check`), `:91` (`left_out`).
- **App copy to reconcile (app lane, not this file's owner):** the next-one line says "One more authorization from the same segments, sent on cue." (`app/src/fraud_false_decline_demo/ui/routes/proposals.tsx:134`). With one routed segment, "segments" is plural. Ask app-live for "from the approved segment(s)" or a count-aware word.

### CR-13. Deck S7 and script Beat 2: the matrix compares the network score alone

- **Status:** in brief (S7); in diff (script reveal).
- **Current (v4 S7):** "network score plus rules declined {field}% of good customers"
- **Proposed:** "the network score alone declined {field}% of good customers. The issuer model declined {field}%."
- **Why:** The source matrix scores each source by itself at 80% catch. Routing version 1 (network score plus static rules) is T4's and the replay's baseline, not the matrix's. Keep the two apart: S7 and the script reveal say "network score alone"; CASES LIKE IT says routing version 1 (CR-5).
- **Source:** `app/src/fraud_false_decline_demo/ui/lib/contract.ts:11` (source labels), `src/agent/card.py:76` to `:79` (network_di, not network_di_rules), `app/src/fraud_false_decline_demo/ui/routes/comparison.tsx:95`.

### CR-14. Script Beats 1 and 2, deck S7 notes: the score scale

- **Status:** in brief (S7 notes); in diff (script).
- **Current (script):** "Network score 812 · Consortium score 210 · Bureau score 180 · Issuer model 96" and "Network score 812 crossed the decline threshold of 700."
- **Proposed:** every score as `{field}` until the live card after the app redeploy. Presenter note: "All four on 0 to 999; higher means riskier. The issuer model shows <1 when it is below 0.5." The 700 decline threshold stays (live routing row).
- **Why:** The issuer model's score is 999 / (1 + e^-margin). A good customer's is often under 1, so "96" is wrong. The screen prints "<1", never "0".
- **Source:** `app/src/fraud_false_decline_demo/ui/lib/contract.ts:24` to `:38` (`SCORE_MAX`, `SCORE_SCALE_NOTE`, `scoreText`).

### CR-15. Script Close and deck S9 notes: the Genie close questions

- **Status:** in brief (S9 notes); in diff (script Close).
- **Proposed:** after the approval, type one trusted question into Ask about this, word for word, and keep talking. Answers take about 20 seconds. Default is question 3.
  1. Which score source over-declines which customers?
  2. What changed in routing, and who approved it?
  3. How many good customers did the approved change stop declining, and did we still catch the fraud?
  4. Did fraud catch hold for the hero cohort when the issuer model decides?
  5. How much interchange revenue does the approved change keep?
  6. How has the false decline rate for the hero cohort trended week by week?
  7. Which approved transactions came back as fraud chargebacks, and which score source would have caught them?
- **Note on question 7:** it now works for readers. 40084d5 grants the readers and approvers groups SELECT on the six base tables the close reads. The script diff and the field guide list questions 1 to 6. Add 7 if Spencer wants the chargeback beat.
- **Why:** Each is a sample question with trusted SQL, so the answer runs that SQL. A paraphrase may not.
- **Source:** `src/genie/space.json` (`sample_questions` 0 to 6, `example_question_sqls`), `src/genie/apply_space.py`, `src/schema/grants/gate2_grants.sql` (40084d5).

### CR-16. Deck S3 and script Beat 1: the 73% wording

- **Status:** open.
- **Current:** deck S3 "73% of falsely declined customers reach for another card"; script "73% reach for another card on the spot".
- **Proposed (both):** "73% of falsely declined customers use another card on the spot (Javelin, 2024)."
- **Why:** One wording on every surface, with the source printed next to it, as the app does.
- **Source:** `app/src/fraud_false_decline_demo/ui/lib/contract.ts:69` (`EXTERNAL_FIGURE.anotherCard`).

### CR-17. Script Beat 1: the hero

- **Status:** in diff.
- **Current:** "Sam K. · cardholder since 2016 · platinum · Hotel Avenida, Lisbon · EUR 842.00 · 21:14 local" and the opening line's "Ten years ... Lisbon".
- **Proposed:** every hero field as a `{field}` chip until DATA-RESULTS-2026-10-22.md names the hero row. The cardholder, merchant and city are synthetic but come from the view, so the screen and the script agree.
- **Source:** `~/pnl/plays/fraud-prevention/working-sessions/DATA-RESULTS-2026-10-22.md` (pending), `idm_ext.v_authorization_enriched`.

## Filled

Filled 2026-10-24 from the freeze at a9bdd22 (T4 job-123_950_159_061_561); see the Filled column of the number key.
