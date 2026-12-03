# Audit: manufactured values and hard-coded conclusions (2026-10-20)

Read-only pass over every app screen (`app/client/src`), the pipeline SQL and config, and the server and assistant code.
Status: **fix order 1–7 done (2026-10-20)** — see "Fix status" at the end. Ordered by severity.

## HIGH — shown to users as if it were data

### VP screens
1. **VP finding confidence is invented on all three findings.** Each score is a made-up formula. It appears on the impact cards and the QBR table, and decides which option is "Recommended".
   - Scope creep: `LEAST(0.9, 0.5 + 0.4 × leak/cost increase)`
   - Key-person concentration: `LEAST(0.9, 0.4 + share)`
   - Standardisation: `LEAST(0.8, 0.4 + savings/revenue × 10)`
   - Location: `03_gold_findings.sql` ~822–834
2. **The VP severity labels are fixed** ("Margin erosion", "Delivery-risk concentration", "Growth opportunity"). No rule triggers them, and all three findings always appear even when nothing qualifies.
3. **The standardisation finding always targets exactly 2 practices.** It takes the two lowest-margin practices (`ORDER BY margin LIMIT 2`), whether or not they are declining, and that choice drives its $ and bps figures.
4. **The browser writes conclusions on the VP briefing** (`vp/useVpBriefing.ts`):
   - "revenue flat" is never checked;
   - "Porting its intake + staffing model … worth up to $X" — the calculation covers only rate mix and pyramid, not intake;
   - "Δ vs Q1" and "vs last quarter" are literal labels.
5. **The Vertical Trends verdicts are decided in the browser** (Deteriorating / Watch / Improving / Stable), using the browser's own thresholds.
6. **Three planning assumptions have no stated source** but drive headline VP numbers:
   - repricing recovers 50–70% of the leak;
   - 40% of cost is addressable;
   - the 12–18 month timeline.

### Delivery Manager screens
7. **Cost-to-serve and cost per ticket use an invented model:** one junior-rate hour per handoff (`02_gold.sql` ~208).
8. **Fixed conclusion sentences:**
   - "…the problem is fixable" (root causes);
   - "Proof it's fixable" (heading);
   - "could adopt it without contract changes" (no contract check is run);
   - "triage looks portable";
   - "▼ below benchmark" (shown when there's no data);
   - "the difference is design, not tooling".
9. **"Pre-migration baseline" is asserted, not derived.** The baseline is a fixed day range; the migration date exists in the data but is never used.
10. **Two impact estimates are not really calculated:**
    - "CSAT +0.7 est." (Ridgeway) assumes the whole CSAT drop is recovered.
    - "FCR +13 pts across 6 clients" (Sterling) applies the gap to the wrong group of clients.
11. **Evidence is not comparable across causes.**
    - Single-cover evidence is `100 ÷ number of seniors`, so one senior always scores 100%.
    - Each cause defines "evidence %" differently, so ranking actions on one scale (and the "top-action evidence" label) is not strictly comparable.
12. **The generator writes root-cause text into incident resolution notes** (for example "no settlement skill tag at intake"). Genie quotes these notes back as if they were evidence.
13. **Payments is hard-coded:**
    - the chat starter "Why is payments backlog rising?";
    - the fallback action "Re-point payments triage…";
    - the 'payments' segment and skill names;
    - the queue/vertical chart filters;
    - the "Top multi-hop payments path" label.
14. **Remediation task owners are invented** from the old cadence labels (Do now → "Service Desk Lead"…), and escalations are always "P2".

### Platform page
15. **Leftover template from another demo:**
    - "LuxeBeauty · Returns Intelligence";
    - "400K orders · 24mo";
    - refund and coupon feed rows;
    - "Why are refunds up?";
    - the header text "refunds were approved, emails went out".

## MEDIUM — misleading labels and heuristics
- **Fixed time windows** (28/30/21/90/14 days, "last 30 days", "last 8 weeks"). They are inconsistent with each other, and none are in the rules config.
- **Thresholds decided in code:**
  - "flat" means under 3% change;
  - Benchmarking's Lagging / In-line / Ahead uses ±5%, and shows "In-line vs $0.00" before the data loads;
  - "Top 3 accounts" is fixed;
  - the VP at-risk roll-up uses a literal 180-day renewal horizon, while the KPI tiles read it from the rules.
- **Missing values show as 0** ($0, 0% SLA) instead of "no data"; an unknown health status becomes "watch".
- **Three thresholds look reverse-engineered from the generator:** senior share 18%, over-utilisation 94%, "stable" 50 bps.
- **Fixed recommendation text:**
  - "Start the do-now fix this week" and "Pilot the portable pattern";
  - "Accept and draft the operating-rhythm change";
  - "protects the N-day breach window";
  - "Ranked by expected business impact" on the VP briefing, although nothing is sorted.
- **The assistant's instructions steer its choices:**
  - by default it approves "the DO NOW and IN PARALLEL paths";
  - its example note says "Start A this week, run B in parallel; C deferred";
  - its tool descriptions fix the findings at exactly three each.
- **Miscellaneous:**
  - the "ITSM" chip appears on every investigation card;
  - the comparison report claims redaction that no code performs;
  - the nightly Lakebase sync skips some columns, so after a nightly run some screens can mix data from two pipeline runs.

## LOW
- Dead architecture components with marketing claims.
- Rotating "Scanning documents…" status lines that don't reflect what the assistant is doing.
- A "lot number" placeholder from another demo.
- The fixed company brand (since removed — the demo is unbranded).
- Severity-colour maps.

## Suggested fix order
1. **VP truthfulness:** confidence, severity triggers, the 2-practice cutoff, and the browser-written fix/claim text. Move the VP planning assumptions into the rules file with a source note.
2. **Fixed conclusion sentences:** remove them or replace them with neutral, data-backed wording.
3. **Platform page template leftovers.**
4. **Hard-coded payments:** use the finding's own domain throughout.
5. **Windows, quarters and verdict thresholds:** move them into the rules file and take quarter labels from the fiscal calendar.
6. **Generator:** stop writing root-cause text into resolution notes; base cost-to-serve on rate-card hours; make evidence comparable across causes.
7. **Assistant:** clean up the instructions, task owners and the "P2" escalation.

## Fix status (2026-10-20)
Pipeline rerun clean; `run_validate.py` **61 passed, 0 failed** (new checks: VP evidence/confidence, focus segment, top-N from rules, health contract, pattern targets, SLA priority from rules).

| # | Item | Status |
|---|---|---|
| 1 | VP confidence | Fixed — confidence = computed evidence share (`evidence_pct/100`), with `evidence_label` |
| 2 | VP severity labels / always 3 findings | Fixed — rule-triggered |
| 3 | Standardisation fixed to 2 practices | Fixed — declining practices from rules |
| 4 | Browser-written VP conclusions | Fixed — "contract revenue unchanged" only when measured 0; quarter labels from fiscal calendar; "no prior-quarter snapshot" when missing |
| 5 | Vertical Trends verdicts in browser | Fixed — thresholds from rules; missing data shows "no data" (gaps, not 0) |
| 6 | Unsourced VP planning assumptions | Fixed — in rules registry with source notes |
| 7 | Cost-to-serve model | Fixed — handoffs × `handoff_effort_hours` (labelled planning assumption) × client's blended rate-card rate |
| 8 | Fixed conclusion sentences | Fixed — neutral, data-backed wording |
| 9 | "Pre-migration baseline" | Fixed — baseline ends at the real migration date; wording derived. Demand logic also handles a volume *fall* |
| 10 | CSAT / FCR impact estimates | **Skipped at user's request** |
| 11 | Evidence comparability | Fixed for single-cover (now share of client incidents on that shift, not 100/seniors). Each cause still uses its own share definition (labelled per path) |
| 12 | Root-cause text in resolution notes | Fixed — notes are neutral; data regenerated |
| 13 | Hard-coded payments | Fixed — `config/focus_segment.csv` → `silver_focus_segment`. Remaining: raw column name `is_payments` (bronze schema) |
| 14 | Task owners / "P2" | Fixed — tasks created "Unassigned"; priority from rule `sla_tracked_priority` (`gold_sla_breach_window.sla_priority`) |
| 15 | Platform page template leftovers | Fixed |
| M | Fixed windows | Fixed — `signal_window_days`, `health_window_days`, `breach_trend_lag_days`, `csat_recent_days`, `csat_lookback_days` (and the hidden `/14.0` slope divisor). Left as is: Genie starter "last 8 weeks", prior-quarter 91-day snapshot (calendar) |
| M | Thresholds in code (flat, ±5% band, top 3, 180-day horizon) | Fixed — all from rules; benchmarking shows "no benchmark data" instead of "In-line vs $0.00" |
| M | Missing values as 0 / unknown health → "watch" | Fixed — null shown as "—"/"no data"; unknown health fails the sync (app and nightly job) |
| M | Reverse-engineered thresholds (18%, 94%, 50 bps) | Documented in rules registry; values unchanged |
| M | Fixed recommendation text | Fixed — removed/neutral |
| M | Assistant instructions | Fixed — no default "DO NOW / IN PARALLEL", no example decision note, no fixed finding/path counts, priority copied from the plan |
| M | "ITSM" chip on every card | Fixed — chip derived from the finding's domain |
| M | Report redaction claim | Fixed — the note is now actually redacted (emails, phones, incident ids) before saving/printing |
| M | Nightly Lakebase sync skipped columns | Fixed — `pipeline/sync_lakebase.py` writes the same columns as the boot sync (uploaded to the job notebook) |
| L | Dead AgentLoopFlow component | Removed |
| L | Rotating "Scanning documents…" lines | Fixed — generic only ("Thinking… / Working… / Drafting a response…") |
| L | "explaining X% of the problem" (Investigation record) | Fixed — "top-action evidence X% (action)" |
| L | Brand, severity colour maps, LuxeBeauty comment in CSS | Left as is (cosmetic / comments only) |

### Phase 3 — "Where to apply it" (pattern finding)
New `gold_pattern_targets` + chart `pattern_targets`; the Remediation tab of the benchmark finding now lists comparable clients (same practice + ITSM tool, different intake), ranked by handoffs avoided at the benchmark's rate (pure arithmetic on observed values, not a forecast). Current result: the 3 flagged clients top the list (≈226–275 avoidable handoffs each per 28 days), then 3 unflagged single-stage clients (37–64).

### To see it in the app
Redeploy the app (Deployed Resources panel). Changed app files: queries `pattern_targets` (new), `portfolio_rollup`; server `serviceops.ts`, `tools/gold.ts`, `findings.ts`, `sync.ts`; client Benchmarking, Remediation/Finding tabs, KPI cards, Vertical Trends, VP briefing, Comparison report, LiveStatus.
