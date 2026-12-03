# 13 — Finding State & Demo / Live Modes

## Principle
**Gold owns the data; Lakebase owns the state.** Detections are recomputed from data; human decisions
(status, decision log, tasks, escalations, briefings) are never recomputed and never wiped except by an
explicit demo reset.

| Owner | Columns / tables |
|---|---|
| Gold (refreshed) | finding data columns: title, summary, severity, domain, clients_affected, metrics, root_cause, expected_impact; `remediation_paths`; `client_scorecard` |
| Lakebase (preserved) | `findings.status`, `decision_log`, `briefing_ready`, `created_at`; `remediation_tasks`; `escalations`; `reports`; chat tables |

## Reconcile rules (implemented — `app/server/db/sync.ts`)
Runs at app boot when the gold fingerprint changed.

| Case | Action |
|---|---|
| New finding id | Insert as `open` |
| Existing, no material change | Refresh data columns; state untouched |
| **Material change** = severity changed **or** a new client in `clients_affected` | Refresh data, append decision-log entry (`by: portfolio scan`, notes = reason), set status `open` |
| Finding absent from gold | Untouched — **no auto-resolve** |
| Remediation paths | Upsert; paths no longer proposed for a still-emitted finding are removed |
| Client scorecard | Pure mirror — replaced |

Metric movement alone (credits, HPI, breach window…) never changes state.

## Demo mode (phase 1 — current priority)
- **Single "day":** pinned synthetic dataset; the nightly job `Nightly Portfolio Scan_d849bb` stays **paused**, so gold
  (incl. AI text) does not change between demos.
- **Zero state** = Reset demo (`POST /api/admin/reset`): truncate state + chat tables → reconcile from gold →
  every finding `open`, no tasks/escalations, empty decision logs.
- **Restarts are safe:** boot no longer wipes; approvals survive an app restart.
- Demo-phase items (all implemented 2026-10-28):
  1. **Frozen AI narrative text.** `narrative_cache` (Delta table outside the pipeline,
     `solution_builder.demo_managed_services_incident_cockpit_d849bb.narrative_cache`) keyed by
     `(kind, subject, evidence_hash)`; hash = `sha2(evidence)` for findings, `sha2(instructions \n evidence)` for insights.
     `gold_findings` / `gold_insights` join it first — a hit reuses the frozen text (`text_source = 'cache'`)
     and makes **no** model call; only a miss (evidence changed) calls `ai_query`.
     `pipeline/freeze_narratives.sql` (idempotent MERGE, insert-only) records new text; it runs as job task
     `freeze_narratives` between `portfolio_scan` and `sync_lakebase_mirror`. Seeded from the text in gold on
     2026-10-28, so the demo copy is unchanged. To deliberately regenerate a text, delete its cache row and re-run.
     Timestamps are deterministic too: `gold_findings_facts.created_at` and `gold_insights.generated_at` = scan clock
     `silver_scan_metadata.as_of_ts` (was `current_timestamp()`).
  2. **LOW severity is carried through.** Gold FND-01/02 can emit `LOW`; `sync.ts` and `sync_lakebase.py` keep it
     (only unknown values map to `pattern`). UI: grey LOW badge/accent, sorted after MEDIUM, before patterns;
     `pattern` (benchmark / "Opportunity") is reserved for FND-03.
  3. **Number guard on DM finding text** (`gold_findings`, cache misses only): title and action must contain no
     digits; summary may only quote numbers present in the evidence. Otherwise the deterministic `fb_*` text is used.
     Provenance columns `text_source` (`cache | ai | partial_fallback | fallback`) and `rejected_numbers`.
  4. **Zero-state check.** `GET /api/admin/state` returns counts (findings open / not open, briefing-ready,
     decision-log entries, paths, tasks, escalations, conversations, messages, reports, scorecard rows) plus
     `isZero` and `issues[]`. `POST /api/admin/reset` returns the same check. Admin → Reset shows
     "Zero state: ready to demo" or the list of what is left. Reset now also truncates `app.reports`.

## Live mode (implemented, parked for phase 2 — see `14-live-mode-phase2.md` for status and the resume plan)
The demo is never re-pointed. Live runs as a parallel stack, switched only by config (`app/.env.live`, `APP_MODE=live`).

| Piece | Demo (frozen) | Live |
|---|---|---|
| UC schema / volume | `demo_managed_services_incident_cockpit_d849bb` | `vantage_live_d849bb` / `raw_data` |
| Pipeline | demo pipeline, `raw_root` = demo volume | `vantage_service_ops_live_d849bb`, `raw_root` = live volume, `cache_table` = live narrative_cache |
| Job | paused | `vantage_portfolio_scan_live_d849bb`: `advance_day` → `portfolio_scan` → `freeze_narratives` (params `mode`=advance\|seed, `scenario`) |
| Lakebase DB | `dbgen_sdi_d849bb` | `dbgen_sdi_live_d849bb` (same project/branch) |
| App | `dbgen-sdi-d849bb` | `dbgen-sdi-live-d849bb` |
| Genie | DM + VP spaces | "· Live" DM + VP spaces over the live schema |

- **Day simulator** (`data_generation/advance_day.py`): `seed` copies the demo parquet into the live volume (live day 0 ==
  demo, md5-verified). `advance` appends one day of incidents / activity / interactions with the generator's
  behaviour model, appends `resolved` version rows for incidents that closed, adds a utilization week on Monday
  crossings and moves `scan_metadata.as_of_ts` +1 day. Silver filters every fact on `≤ as_of_ts` and keeps the latest
  incident version. It refuses to write to the demo volume.
- **Scenarios** (persist in `_sim/scenario.json` until changed): `none`, `spread_misroute` (Cavendish Wealth starts
  mis-triaging — see the detector limit below), `fix_intake` (FND-01 fades),
  `relieve_ridgeway` / `overload_ridgeway` (FND-02 eases / worsens).
- **Stable identity:** gold emits `finding_key` = detector|subject. `sync.ts` matches on the key, keeps the Lakebase id
  for a known key, and maps gold path ids onto it.
- **Single reconcile path:** `syncFromDelta` at boot + a poller every `LIVE_POLL_MINUTES` (live only), plus
  `POST /api/admin/rescan-sync` and an auto-reconcile when the app sees its triggered run SUCCEED.
  `pipeline/sync_lakebase.py` is not part of the live job.
- **Rules (unchanged):** never auto-resolve. Re-open (status → open + "portfolio scan" decision-log entry) only on a
  severity change or a new affected client. Otherwise data columns refresh and status/decision log stay.
- **`app.finding_events`** (scan_ts, finding_key, finding_id, event `new|changed|unchanged|absent`, reason), unique per
  (scan, key). The findings list joins the latest event: "New this scan" / "Changed since last scan" chips, and
  "Not seen in latest scan" (card dimmed, not resolved).
- **Live UI:** header badge "Live · scan of {date}". Admin shows Live operator tools (scenario picker, Advance one day,
  Reset live to day 0, Re-check gold, run progress, scan history); the demo Reset is hidden. Demo mode shows none of it.
- **Client set shrinking** (a client stops qualifying) → event `changed` with reason "no longer affected: …"; data
  refreshes, status and decision log untouched (improvements never re-open). A detector with zero qualifying clients
  emits no row (`WHERE agg.n_clients > 0`) → the finding shows "Not seen in latest scan".
- **Detector limit found in live testing (open):** the FND-01 "affected" bar is the *current* practice median + 0.8.
  Financial Services has 7 clients, so at most 3 can ever qualify. A 4th client rising becomes the median itself and
  pushes real ones out (seen: a Cavendish surge dropped Halstead + Northwind, then all three). So `spread_misroute`
  cannot add a client and the "new affected client → re-open" path is not reachable from scenarios today. Fix
  candidate: baseline = practice median over a fixed pre-migration window (verify the demo stays md5-identical).
- **Known limits:** no dashboard in live; the Ask Genie agent uses the live Genie spaces.
  FND-03 (intake benchmark) sits on its threshold (Sterling 1.23 vs 0.85 × 1.44), so it can flicker between scans,
  which is a handy way to show the "Not seen" state.
- **Deploy:** `ENV_FILE=.env.live bash app/scripts/deploy.sh`. The grant script no longer reassigns other app SPs'
  roles on the shared branch unless `REASSIGN_STALE_SP=1` (it would otherwise hijack the demo app's schemas).

- **Escalation text check (implemented):** commit-time number guard + deterministic facts line on escalations
  (see `specifications/app/01_OPERATIONS.md`). AI text is never saved with figures that aren't in the governed data.

## Investigations page (implemented 2026-11-05)
The page lists findings someone has **picked up**. Untouched new findings stay on the Briefing only.
- **Link table** `app.conversation_findings (conversation_id → conversations, finding_id → findings, linked_at)`,
  migration `0008`, cascade on both FKs. The Ask Genie agent writes a link whenever `get_finding_detail`,
  `draft_remediation_plan` or `commit_remediation` touches a finding in that conversation (`linkConversationFinding`,
  best-effort, `ON CONFLICT DO NOTHING`). Reset truncates it via the existing `TRUNCATE … CASCADE`.
- **API** `GET /api/investigations` (`listInvestigations`). The stages are:
  - `investigating`: status `open` **and** (a linked chat exists, or a decision-log entry was not written by `portfolio scan`);
  - `in_remediation` / `concluded`: taken from the finding status.

  Each row carries:
  - the last activity (max over human log entries, tasks, escalations and linked chats), with who did it and what;
  - task progress (total, done, in progress);
  - the latest escalation;
  - the current user's linked chats ("Resume chat" → `dockController.openConversation`);
  - a teammate chat count.
- **UI** (`InvestigationsView.tsx`): three sections with counts. The empty state points to the Briefing. Refreshes on `dataMutated`.
- **Demo flow:** after Reset the page is empty. Ask Genie about the payments finding → it appears under Investigating.
  Approve A + B → it moves to In remediation with 0/N tasks done and the Meridian escalation.
- **Client buttons tied to this (2026-11-05):**
  - Clients → the per-row **Investigate** button was replaced by **Findings**, which behaves like the profile button: greyed out when no finding names the client, otherwise it opens the Briefing filtered with `?client=` and scrolls to the Actionable Findings list (`#findings`). Ongoing work lives on the Investigations page.
  - Client Profile → **View findings** is greyed out when no finding names the client. When enabled, it opens the Briefing filtered with `?client=` and scrolls to `#findings`.
