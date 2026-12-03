# App Specification — Overview, Home & Assistant

> **Build-time note.** Read `DEMO_SKILL_DIR/app/app.md` FIRST and follow it end-to-end (rsync template → customize → Lakebase → env → smoke test → deploy). Not a from-scratch build: the template at `DEMO_SKILL_DIR/app/app_template/` ships React + Express (`@databricks/appkit`) with Lakebase, MAS streaming, MLflow tracing, OBO auth, chat dock, scripted demo chain. Rewrite the domain pieces (home narrative, agent tools, Lakebase schema, analytics SQL, theming) to this story. On conflict: `app.md` governs *how*, this spec governs *what*.

This app recreates the user's existing **Service Delivery Intelligence** cockpit (live sample + wireframe) as the demo's action surface. Keep the wireframe's shape: a **morning briefing** of ranked findings, an **investigation thread** that streams the supervisor's reasoning, and a **remediation** step that writes a decision + escalation + tasks back to the operational record.

## Pitch
An AI assistant that **investigates a portfolio-wide anomaly, drafts the response, and executes it after approval** — in one conversation, inside the cockpit Ian uses every day. The in-app Ask Genie agent (Model Serving `databricks-gpt-5-4`) routes to the Delivery and Portfolio Genie agents, traces the payments backlog to intake mis-triage, ranks three remediation paths against each client's MSA/SOW, drafts a Meridian escalation and a customer briefing, and — after Ian approves — **writes the decision, the escalation and the remediation tasks back to Lakebase**. The finding queue and KPI tiles flip live. Every step traced in MLflow.

## Databricks capabilities mapped
| Capability | Where it shows |
|-----------|---------------|
| **Ask Genie agent (Model Serving)** | In-app agent (`server/agent/serviceops.ts`); `query_data` routes to the Delivery or Portfolio Genie agent; tool activity streams into the Thinking panel. Replaces the retired Multi-Agent Supervisor |
| **Lakebase** | OLTP write surface — the finding queue, remediation tasks, escalations and the decision log the agent writes back to |
| **SQL Warehouse on Delta** | Analytics charts query live Delta gold tables |
| **MLflow tracing** | Per-turn traces with tool spans; thumbs → assessments |
| **Databricks Apps** | SSO, OBO auth (actions stamped with Ian's email), resource bindings, auto-scaling |
| **Unity Catalog** | Same permission model across the data, the Genie space, and the app |

## Pages
| Page | Purpose | Key capability |
|------|---------|---------------|
| **Home / Briefing** | Morning briefing landing — persona, portfolio KPI tiles, the 3 ranked findings, starter chips, featured action, recent-activity feed | Config-driven + Lakebase |
| **Operations / Findings** | The finding queue (primary operational surface) — findings as cards with severity/client/exposure, a client scorecard panel, and the remediation drawer where the decision + escalation + tasks land | **Lakebase** OLTP |
| **Analytics** | Warehouse-backed charts: weekly handoffs affected-vs-cohort, payments-by-queue, credits-by-client — drill into a finding | **SQL Warehouse** on Delta |

## Assistant
Lives on every page. Floating dock (persistent per-user `kind='demo_dock'`) + full-page chat. **Thinking panel** streams reasoning + `portfolio_analyst querying Genie` sub-agent activity + tool calls; persisted as `thinking[]` JSONB (reload-safe). Each message has **View trace** (MLflow) + thumbs.

### Human-in-the-loop — strict 3-phase action chain
1. **Discover** — `ask_portfolio` (MAS → Genie) traces the backlog to mis-triage; `get_finding_detail` reads the finding + affected clients + exposure from Lakebase (read-only).
2. **Draft + confirm** — `draft_remediation_plan` assembles the 3 ranked paths (from `remediation_paths`) + a Meridian escalation + a customer briefing, each annotated with its MSA/SOW constraint → shows the plan → **STOP, wait for approval**.
3. **Execute** (after "yes") — `commit_remediation` runs ONE atomic Lakebase write: flips the finding to `in_remediation`, inserts the chosen remediation tasks, raises the escalation, appends a decision-log entry, and marks the briefing `ready` — then emits `dataMutated`.

> **Write tool must trigger a visible UI refresh.** `commit_remediation` publishes `dataMutated` on commit. The Findings page subscribes and refetches: the finding card flips HIGH → `in remediation`, the KPI tiles tick (open findings −1, remediation tasks +N, escalations +1), new task rows appear, and any open drawer re-fetches its decision timeline. That live cascade is the demo's payoff — confirm it works before declaring the app ready.

### Agent tools
| Tool | What it does | Phase |
|------|-------------|-------|
| `ask_portfolio` | Delegates to the MAS → Genie space; streams sub-agent progress to the Thinking panel. Open-ended investigation across the portfolio. | Investigation |
| `get_finding_detail` | Lakebase read: a finding + its affected clients, exposure $, handoffs/incident vs cohort, breach window. | Discovery |
| `draft_remediation_plan` | Pure function (no write): assembles the 3 ranked paths for the finding + a Meridian escalation draft + a customer-briefing draft, each with its `msa_constraint`. Returns the plan for confirmation. | Draft |
| `commit_remediation` | **WRITE, atomic**: inputs = `finding_id` (scalar filter) + `selected_paths` (e.g. `["PATH-A","PATH-B"]`) + the escalation + briefing text. One transaction: flip finding status, insert `remediation_tasks` rows, insert an `escalations` row, append `decision_log`, set briefing `ready`. Re-asserts `finding_id` in the UPDATE. Returns counts from `RETURNING`. | Execution (requires approval) |

## Home / Briefing page
Recreate the wireframe's morning briefing.

**Story section:** persona badge (*"Ian Murphy · Service Delivery Director"*), headline (*"Payments backlog is escalating into its 4th week"*), situation (*volume flat but handoffs tripled 1.6→3.1 at Meridian, Halstead & Northwind; ~$650K credits exposed; Meridian breaches in 11 days — the overnight portfolio scan flagged it*), goal (isolate accounts/regions/pattern → rank remediations → escalate + brief + write back).

**Portfolio KPI tiles (4):** SLA attainment (▼) · Open backlog (▲) · First-contact resolution (▼ 4.1 pts vs 68.4%) · Credits exposed ($650K). From `client_scorecard` aggregates.

**The 3 ranked findings** (from `findings`, the wireframe's centerpiece): each a card with severity pill (HIGH/MEDIUM/pattern), domain tag, title, affected clients, the headline metric (handoffs 3.1 vs 1.6, FCR delta), exposure $, and (for FND-01) the "breaches in 11 days" clock + "escalating · 4th week" badge. Click → opens the investigation / Findings page scoped to that finding.

**Journey diagram (4 beats):** See the briefing → Home | Ask why → opens chat with step 1 | Investigate the thread → Analytics/Findings | Draft & write back → sends step 2.

**Starter chips:** "Why is payments backlog rising?" / "Is this structural or normal variation?" / "What does Sterling Mutual do differently?"

**Featured action card:** *"Draft this week's remediation — rank the paths, escalate Meridian, brief the account team"* — one click triggers investigate → draft → approve → write-back.

**Activity feed:** live tail of agent writes (*"Raised escalation to Meridian account team — 3 P2 SLAs, 11-day window"*, *"Created 2 remediation tasks for FND-01 (Path A + B)"*, *"Logged decision: start A this week, run B in parallel"*). Auto-refreshes on `dataMutated`.

## Scripted demo flow (~3 min)
**Step 1 — "Why is payments backlog rising?"** (always available) MAS → portfolio_analyst (Genie). Thinking panel shows routing live. Answer: volume flat, handoffs 1.6→3.1, mis-triage root cause (71%), structural vs cohort, Sterling benchmark, $650K / Meridian 11 days. Suggests drafting the response.

**Step 2 — "Draft what I should change this week — and escalate Meridian."** (unlocks when "remediation"/"change"/"paths" in the previous answer) Agent calls `get_finding_detail` + `draft_remediation_plan` → shows the 3 ranked paths (A do-now / B parallel / C Q4) with confidence + impact + effort + MSA/SOW constraint, plus a Meridian escalation draft and a customer-briefing draft. **Stops and waits.**

**Step 3 — "Approve — start A and B, raise the escalation, send the briefing."** (unlocks when "approve"/"path"/"escalate") `commit_remediation` runs one atomic Lakebase write → emits `dataMutated`. On screen: FND-01 flips HIGH → `in remediation`, KPI tiles tick, 2 remediation-task rows appear, 1 escalation row appears, the decision log and briefing update — without Ian touching anything. **That live cascade is the beat — confirm it works before demoing.**

All narrative config in `config/app.json` (persona, `assistantStarters` per persona (generic, no figures), `assistantDemoRail` (default **false**), assistantScript with triggerAfter keywords (only shown when the demo rail is on), featuredAction, resource IDs, dashboardId, masEndpointName). Set `masEndpointName` (MAS) and leave `genieSpaceId` empty (MAS wraps Genie). `agentModel` stays `databricks-gpt-5-4` (Responses API).


### Assistant "Suggested next" chips (agent-generated)
- The agent ends every reply with `<followups>["…","…"]</followups>` (2-3 questions, only names/figures already in the conversation; after a remediation draft one chip is the approval with the real path ids). `MessageBubble` hides the block (also mid-stream); `pickSuggestions` turns it into chips (max 3).
- Empty chat shows the persona's `assistantStarters` (dm / vp).
- Presenter mode: set `assistantDemoRail: true` → the scripted `assistantScript` step is shown first, ahead of the agent's follow-ups.
