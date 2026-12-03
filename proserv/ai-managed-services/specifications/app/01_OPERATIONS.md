# Operations Page — Findings & Remediation

The primary operational surface. Ian works the ranked findings; the agent's writes (decision, escalation, tasks) land here live. This is the wireframe's "Investigations" / finding-queue screen — **not a generic table**; the hook is a stack of finding cards + a client scorecard panel, so a screenshot reads as *"a service-delivery cockpit"*, not *"rows in a grid"*.

## Layout

**Header:** "Work the portfolio findings." / "Each finding is ranked by expected impact. Investigate, draft a remediation, escalate, and write the decision back to the record."

**"Ask the assistant" banner:** sparkle card — *"Payments backlog is escalating — ask the assistant why."* Opens the dock with step 1.

**KPI cards (4 across):** Open findings | Clients at risk | Credits exposed ($) | Remediation tasks. Count each. **Live demo moment** — on `commit_remediation`: open findings −1, remediation tasks +N, (optionally) a new Escalations tally appears. Counters pulse on change.

**Client scorecard panel** (between KPIs and the findings): a compact row per client (7 rows) — client name + tier badge + region, a health pill (`healthy` green / `watch` amber / `at_risk` lava), and `handoffs/incident · FCR% · credits $`. Affected clients (Meridian, Halstead, Northwind) badged `at_risk` in lava; Sterling badged `benchmark` green. Bar width ∝ credits exposed. Click a client → filters the findings to that client. Reads `/api/scorecard` (same scope as the findings). Auto-refreshes on `dataMutated`.

**Findings list:** the ranked finding cards (not a dense table).
- Severity ordering: HIGH first (FND-01), then MEDIUM (FND-02), then pattern (FND-03).
- Each card: severity pill + `ESCALATING · 4TH WEEK` / `NEW SINCE FRIDAY` / `REUSABLE PATTERN` badge · domain tag · title · affected-clients chips · headline metric row (`handoffs 3.1 vs 1.6 cohort` · `FCR ▼4.1 pts` · `$650K exposed` · `Meridian breaches in 11 days`) · status badge (`open` → `in_remediation` after commit) · an "Open investigation →" button.
- Status tabs: All / Open / In remediation / Concluded (pill toggle).
- Click a card → remediation drawer. URL-synced (`?finding=FND-01`) for deep links + the Analytics drill-down.

**Remediation drawer (right slide-over, ~60% width).** Header: severity pill, finding id, domain, affected clients, exposure. Tabs:
- **Finding tab** — the summary, the handoff divergence sparkline (affected vs cohort), the queue mis-triage mini-bar, root-cause bullets, and the "evidence & lineage" caption (*domains correlated, agents consulted, all reads tenant-scoped through Unity Catalog*). Mirrors the wireframe's evidence panel.
- **Remediation tab** — the 3 ranked paths as selectable cards (A recommended/do-now, B parallel, C Q4), each with confidence bar, expected impact, effort, and its **MSA/SOW constraint** line. Checkboxes to select paths. An "Accept & draft plan" button hands the selection to the assistant (or the agent fills them in via `commit_remediation`). After commit: shows the created **remediation tasks** (owner, effort, status) + the **escalation** raised + the **decision-log** entry + the **customer briefing** status (`ready`).
- **Activity / decision tab** — merged timeline of decisions, escalations and task creations (from `decision_log` + `escalations` + `remediation_tasks`), newest first, each with timestamp + actor (`as: ian.murphy`). Updates live on agent write.

## Data
7 clients in `client_scorecard`, 3 findings in `findings`, 3 paths for FND-01 in `remediation_paths`. Before the agent acts: FND-01 `open`, no `remediation_tasks`/`escalations` for it, briefing `draft`. After `commit_remediation`: FND-01 → `in_remediation`, 2 remediation_tasks (Path A + B) with owners + effort, 1 escalation (Meridian, 3 P2 SLAs, 11-day window), 1 decision_log entry (*"Start A this week, run B in parallel; C deferred to Q4"*), briefing → `ready`. The queue tells the story even after the chat is closed.

## Delivery VP — Executive briefing (vertical trend dashboards)

Page order (top → bottom): headline + 4 exec KPIs → **vertical trend dashboards** → *Ranked by expected business impact* findings → Genie ask bar.

Vertical dashboards (`client/src/vp/VerticalTrends.tsx`, PatternIQ-style) read `/api/charts/vertical_weekly` (`config/queries/vertical_weekly.sql` — `gold_incident_daily` rolled up per practice per full week: incidents, SLA breach %, FCR %, handoffs/incident, MTTR, mis-triage %, backlog, credits). First (ramp-up) and latest (unresolved) weeks are trimmed.
1. **Vertical performance tiles** — one per vertical: status pill (DETERIORATING / WATCH / IMPROVING / STABLE from how many quality metrics moved), 4 mini KPIs with last-4-weeks vs prior-4-weeks deltas (green = better, red = worse), SLA-breach sparkline, credits for the window.
2. **Trend chart** — one line per vertical, metric toggle chips, click-to-toggle verticals.
3. **Period comparison** — verticals × 6 metrics, last 4 wks vs prior 4 wks.

## Unified assistant (replaces the inline Genie boxes, 2026-10-20)

One AI surface: the floating **Ask Genie** chat (agent + Genie). The bottom-of-page Genie boxes (`InlineGenie`) were removed from the DM Briefing, VP Executive briefing, Benchmarking and Client Profile pages.
- **Ask Genie popup** (`client/src/chat/ChatDock.tsx`): the original floating chat — an **Ask Genie** launcher pill bottom-right opens a 440×760 popup (full-screen sheet on phones). The side-panel layout and header toggle were tried and reverted (2026-10-20): the panel rendered collapsed in the layout, and with the inline Genie boxes gone the popup no longer competes with another chat.
- **Multiple chats, one surface (2026-10-20):** the popup is the ONLY chat UI. The left-nav "Conversations" list / "+" and the full-page chat (`/c/:id` → `ChatView`) were removed; `/c/:id` now redirects home and opens that chat in the popup (`chat/ChatRedirect.tsx`, `dockController.openConversation`). The popup header has **Chats** (saved-chat list inside the popup: switch, delete on hover, **New chat**, time since last activity, current chat highlighted) and a **New chat** icon. A strip under the header shows the current chat's title (click → Chats). Closing the popup keeps the current chat; reopening resumes it. Chats are auto-titled from the first question (the dock's default chat now auto-titles too); unused "New conversation" rows are hidden from the list. **Delete:** every row in Chats has a visible trash icon, and the title strip has **Delete** for the current chat (then a fresh chat opens).
- **Resizable popup:** drag the top-left corner, left edge or top edge (min 360×420, max viewport); size persists in localStorage (`app:dock:size`). Header **Expand** button toggles near-full-screen. Phones stay full-screen.
- **Agent steps hidden by default:** the Thinking panel (tool calls, args, outputs) no longer pops up on every turn; a header **Show agent steps** toggle (list icon) reveals it for technical audiences.
- **No per-page "Ask about this" buttons** (removed 2026-10-20 — duplicate entry point). The launcher pill shows the current page's starter chips on open (`usePageAssistant`).
- **Tool-output envelope fix:** the Agents SDK reports function results as `{type:'text', text:'<json>'}`; `toolOutputText()` (`server/chat-stream/agent-stream.ts`) unwraps it before streaming/persisting, so Genie cards parse and Genie threads resume. `parseGenieOutput` and `genieThreadsFrom` also unwrap older saved rows.
- **Fast data tool** `query_data(question, space)` (`server/agent/serviceops.ts`) calls Genie directly via `askGenieDirect` (`server/lib/genieDirect.ts`, shared with `POST /api/genie/ask`). `space='delivery'` → DM space (`GENIE_SPACE_ID`), `'portfolio'` → VP space (`GENIE_SPACE_VP_ID`, falls back to the DM space). Returns `{question, space, text, sql, columns, rows (≤50), rowCount, suggestedQuestions, error?}`. MODE A uses it; `ask_portfolio` (MAS) is kept only for MSA/SOW/runbook text. **Follow-ups continue the Genie thread:** each chat keeps one Genie conversation per space. `server/chat-stream/index.ts` reads the latest `conversationId` per space from the chat's saved `query_data` outputs, so it survives reloads and restarts; `query_data` continues it and updates it after each call. `new_thread=true` starts fresh when the subject changes, and an expired thread falls back to a new one. A new chat starts a new Genie thread.
- **Genie result cards** (`client/src/shared/GenieResultCard.tsx`): MessageBubble pairs each `query_data` tool call with its output in the message's thinking trail and renders Genie's narrative, a bar chart (1 label + 1 numeric column, 2–25 rows), the table (toggle) and a collapsible SQL block. Built from the tool output (never retyped by the LLM); the thinking trail is persisted with the message, so cards re-render from history. During streaming the trail is patched onto the bubble live (`useChatTurn`). The agent is told not to retype the table and to use Genie's suggested questions as its follow-up chips.
- **Page-aware starters** (`client/src/chat/pageContext.ts`, `usePageAssistant`): each page registers a label + starters (Briefing: neutral portfolio questions; Exec briefing: one per VP finding; Benchmarking: focus vs benchmark; Client Profile: client-scoped). The chat's empty state, header label and placeholder use them. **Ask about this** buttons (`AskAboutThis`) in those page headers open the chat and show the page's starters above the input.

- **Genie data fix:** `mv_service` gained a `practice` dimension (`metric_view/mv_service.sql`); Genie instructions map "vertical"/"practice" → `practice` (never `domain`) plus 2 vertical example SQLs.
- **Update:** Genie chat stays fully on the page everywhere — the Client Profile's embedded Genie iframe + "Open in Databricks" link were replaced with `InlineGenie` (scoped to the client via the `scope` prefix on the first question). "Continue in Assistant" is now opt-in (`showAssistantHandoff`, off by default). The thread scrolls inside the card (max 640px) and auto-scrolls to the latest answer.
- **Update:** Delivery Manager **Briefing** ask bar (bottom of FindingsView) now uses `InlineGenie` too — starters: payments backlog, clients drifting vs cohort, margin leakage. No page uses the Assistant dock for Genie Q&A anymore.
- **Typography:** all page titles, section headers and sub-headers use Title Case (`client/src/lib/titleCase.ts` — short connector words like a/of/the/vs stay lowercase; acronyms preserved). Applied to static headers and to dynamic titles (finding cards, investigation/drawer titles, report titles, VP headline, chart-card titles).

## Delivery VP — Practices & Verticals: alternate roll-ups (functional)

- Chips: **Vertical** (default, `gold_practice_rollup`), **Geography** (client region), **Service Line** (engagement commercial model: Fixed-fee vs Time & materials), **Account Tier** (Tier 1/2/3). Clicking a chip re-rolls the table, headline, subline and "So What".
- Data: `app/config/queries/portfolio_rollup.sql` → `/api/charts/portfolio_rollup` (engagement grain + client region/tier/role, contract margin target + ARR, analyst pyramid). Aggregated client-side in `client/src/vp/usePortfolioRollup.ts`. Engagement facts are summed. Client facts (ARR at risk = ARR of affected/watch clients, pyramid, client count) are de-duplicated per client within each group. Margin = 1 − cost/revenue; Δ = margin − revenue-weighted contract target.
- Executive read is rule-based: best = reference model; Δ ≤ −4pp = repricing/staffing overdue; fixed-fee share ≥50% with ≥10% scope creep flagged; the largest ARR-at-risk group is flagged.
- **Ranked by Expected Business Impact cards:** simplified tile layout (option D) in `client/src/vp/ImpactCards.tsx`, three across on wide screens. Each tile shows the severity, a big number (metric + label), a one-line finding (`short`), 'Fix → impact', a confidence bar and an Open link into the investigation. The compact fields live on `VP_FINDINGS` in `vpData.ts`.

## Layout Width
Page containers are full-width (`w-full px-4 sm:px-5 lg:px-6`). There is no `max-w-[1600px]` centering, so content fills the area between the sidebar and the right edge. The chat view keeps `max-w-4xl` so long text stays readable.

## Finding Drawer → Investigation
In the finding drawer, the "Open Investigation" button goes to `/investigations/<findingId>`, which is the full Investigations page for that finding. It does not open the Assistant dock.

## Finding Card Action
Each Actionable Findings card has a single **Review** button, which opens the finding drawer (`?finding=<id>`). Approval happens from the drawer's Remediation tab. The separate "Approve fix" and "Details" links have been removed.

## Share with Client Manager
On the finding drawer's Finding tab, the **Share with Client Manager** button opens a pre-filled email (`mailto:`). The recipients are the client managers of the affected clients, taken from `client_scorecard.manager_email` and de-duplicated. The email contains the finding summary, key metrics, credit exposure and breach window, plus the top remediation path with its MSA/SOW constraint. This button replaced "Open Investigation".

## Briefing Layout Order
The order on the Delivery Manager briefing is: Weekly Briefing header, KPI tiles, **Portfolio Health**, **Actionable Findings** (with the All / Open / In remediation / Concluded status tabs directly under its title). Data questions go to the Ask Genie popup. Portfolio Health uses the same section-title style as Actionable Findings (`display text-3xl sm:text-4xl font-semibold`).

## Portfolio Health controls
Header row: **Status** dropdown (All / At risk / Watch / Healthy / Benchmark, with live counts; only statuses present are listed) and a **Show 3 / Show 9 / Show all** segmented toggle (default Show 3). Cards are sorted at-risk/watch first, then by credits exposed; the selected client is always kept visible. A right-aligned counter shows "N of M shown · K need attention · trailing Xd". The old "Show all 31 clients" footer expander was removed.

## Assistant Text Contrast
Assistant and reasoning markdown use the `@tailwindcss/typography` `prose` classes. That plugin has a fixed gray palette meant for light backgrounds, so in dark mode the body text came out dark grey and bold text near-black. `client/src/index.css` now overrides the `--tw-prose-*` variables (unlayered, so they win) with the theme tokens: `--foreground` for body, bold, headings and code; `--primary` for links; `--muted-foreground` for bullets and counters; `--border` for rules. The text now follows the theme in both light and dark mode.

## Admin page (`/admin`, 2026-10-20)

Operator functions moved out of the main demo UI into **Admin** (left nav, bottom; both personas) — `client/src/admin/AdminView.tsx`:
- **Reset the demo with Lakebase Branching** — inline confirm (branch diagram + pitch), calls `resetDemoState()`, clears chats + the dock's active chat, then offers "Go to the start". Removed from the top bar.
- **See how it's working with Databricks** — links to `/platform`. The sidebar "Databricks Data + AI" pitch box (and its collapsed icon) was removed.
- **Agent traces & observability** — Agent traces / Supervisor (MAS) traces / workspace links (removed from the top bar pills and user menu).
- **Show technical details in chat** toggle (`lib/adminPrefs.ts`, localStorage `app:admin:show-tech-details`, default OFF) — gates per-answer "View trace" links (FeedbackRow) and the Ask Genie "Show agent steps" button. Thumbs up/down stay visible.
The top bar now holds only: sidebar trigger, persona toggle, theme toggle, user menu.

## Ask Genie section buttons (2026-10-20)

`client/src/chat/AskGenieButton.tsx` — a Genie-mark icon with no background, filled with Databricks lava (#FF3621 → #FF8A3D) so it reads on light and dark; faint lava hover tint with an **"Ask about this"** tooltip. Click → `dockController.newAndSend(question)`: opens Ask Genie in a NEW chat and sends a question assembled from the section's live values (no canned conclusions).
- **Delivery Manager briefing:** Weekly Briefing header (date + KPI values), Portfolio Health header (status counts + attention accounts with credits exposed), and every finding card header (no button on the Actionable Findings section title) (title, clients, severity/breach pill, credits, recommended action).
- **Delivery VP executive briefing:** the headline (headline + subline + the 4 KPI roll-ups), each Vertical performance tile (status + last-N vs prior-N values/deltas for incidents, breach, FCR, handoffs, credits), and the Trends chart (selected metric, range, per-vertical latest value and delta). Portfolio findings keep their existing Open investigation buttons.
- **Removed:** the VP "Period Comparison" table (duplicated the vertical tiles' last-N vs prior-N view).

### Ask Genie buttons — hidden agent context
Every `AskGenieButton` sends a readable `question` plus a hidden `context` that is appended as `<ctx>…</ctx>` (`client/src/chat/hiddenContext.ts`, `dockController.newAndSend(prompt, context)`).
- The block is stored with the message, so follow-ups keep it. It is stripped from the chat bubble (`MessageBubble`) and from the server's auto-title.
- Agent rule (serviceops.ts GROUND RULES): treat `<ctx>` as authoritative. Use its ids in tool calls, follow its tool and space hint, never ask the user for an id and never mention the block.
- What each button's context carries:
  - **DM finding card:** finding_id, title and clients. Tool: get_finding_detail (MODE D).
  - **Weekly Briefing:** open findings (id, title, severity, credits, clients). Tool: get_finding_detail for the top ones, plus query_data in the delivery space.
  - **Portfolio Health:** health window and the attention clients' metrics. Tool: query_data in the delivery space.
  - **VP headline:** the VP finding ids and titles. Tool: get_vp_finding(null) (MODE V).
  - **Vertical tile:** the vertical (practice), window, week range, source table and metrics. Tool: query_data in the portfolio space.
  - **Trend chart:** the metric key, shown verticals, week range and window. Tool: query_data in the portfolio space.
- Visible prompts ask answerable questions. For example, "which clients account for it" replaces "why".

## Remediation tab action buttons (2026-10-28)
Every button calls `dockController.openAndSend(prompt, ctx)` with a hidden `<ctx>` block:
`persona=delivery_manager; finding_id; finding_title; clients; button=<action>; on_screen_ranked_paths`.
The agent (`server/agent/serviceops.ts`, "REMEDIATION BUTTONS") uses the id directly — never matches by title.
- `prepare_escalation` / `prepare_briefing` → detail + draft, reply with that draft only, then STOP.
- `approve_actions` / `approve_escalation` / `approve_briefing` → the click IS the approval: detail + draft +
  ONE scoped `commit_remediation` (tasks only / escalation only / briefing only). `get_finding_detail.already_done`
  prevents duplicate writes; `briefing_ready` is additive so scoped approvals don't undo each other.
The dock and thinking panel render above the finding drawer (z-60; drawer is non-modal); buttons show
"Sent to assistant" for 2.5 s after a click.

### Escalation / briefing number guard (implemented)
- `draft_remediation_plan` returns `escalation_target.facts_line` — a deterministic line built in code
  (`server/agent/numberGuard.ts → escalationFactsLine`): client · priority attainment vs target & contractual floor ·
  breaches left · ~days to the floor. The agent must put it verbatim as the first line of the escalation.
- `commit_remediation` rebuilds the allowed figures server-side (finding + breach windows; display rounding and $K/$M
  forms accepted, small integers 0–12 always allowed), prepends the facts line if missing, and rejects any escalation or
  briefing text quoting another number with `NUMBER_CHECK_FAILED` — nothing is written. The agent redrafts once and retries.

## Escalations are per client (2026-11-05)
**Bug fixed.** "Prepare escalation" told the agent to draft for `clientsAffected[0]`, but "Approve escalation" re-targeted the soonest-breach client. So a draft for one client was approved against another, and the approval failed.

**Remediation tab.** It now has an **Escalations by Client** list, with one row per affected client. Rows are sorted soonest breach first; the first row carries a "Soonest breach" badge. Each row shows the client's SLA % and the days left to its SLA floor, plus either:
- **Prepare escalation** and **Approve**, which put `escalation_client=<name>` in the hidden context; or
- an "Escalation raised" chip, once an escalation exists for that client.

The single Prepare/Approve escalation buttons were removed. Briefing and "Approve recommended actions" are unchanged.

**Agent changes:**
- `draft_remediation_plan(finding_id, client_name?)` targets the named client and falls back to the soonest breach. It returns `escalations_already_raised_for`.
- `get_finding_detail.already_done.escalated_clients` lists the clients that already have an escalation.
- `commit_remediation` checks the escalation client:
  - it resolves the client to the finding's canonical name, and rejects clients the finding doesn't affect (`ESCALATION_CLIENT_INVALID`);
  - it rejects a second open escalation for the same client (`ESCALATION_ALREADY_RAISED`);
  - it takes priority, breach count and breach window from that client's `gold_sla_breach_window` row, so a saved escalation can't mix two clients' figures.
- To escalate to several clients, the agent commits once per client.

The demo flow is unchanged: "approve A + B" in chat still escalates to Meridian Trust, the soonest breach.

## Customer briefings are per client too (2026-11-05)
**The gap.** The briefing used to be a single flag on the finding (`findings.briefing_ready`), and the text itself was never stored. The Prepare/Approve briefing buttons didn't name a client.

**Storage.** New table `app.customer_briefings`, added by migration `0009`:
- columns: finding_id → findings (cascade), client_name, body, status (ready | sent), approved_by, created_at;
- one row per (finding, client), enforced by a unique index;
- Reset truncates it, and Admin's zero-state check counts it;
- `findings.briefing_ready` stays as the finding-level "any briefing approved" flag.

**Agent changes:**
- `commit_remediation(briefing_client)` resolves the client to the finding's canonical name. It rejects clients the finding doesn't affect (`BRIEFING_CLIENT_INVALID`). If no client is given, it defaults to the escalation client, then the soonest-breach client.
- The briefing body is now stored. Re-approving the same client's briefing replaces its text.
- `get_finding_detail.already_done.briefed_clients` lists the clients already briefed. `draft_remediation_plan` returns `briefings_already_approved_for`.
- Button context passes `briefing_client=<name>`.

**UI.** The Remediation tab's per-client list is now **Escalations & Briefings by Client**. Each row has two cells, Escalation and Customer briefing, each with its own Prepare / Approve or a done chip. Approved briefings are listed with their text.

The finding-level briefing buttons are gone. **Approve recommended actions** stays at the finding level, because it creates internal tasks that aren't tied to one client.

## Prepare → Prepared → Escalated (2026-11-05)
The per-client cells on the Remediation tab have **no Approve button**. Approval happens in the chat where the draft was written.
- **Prepare** (red) runs `dockController.newAndSend(...)`, which **always starts a fresh Ask Genie chat**, with ctx `button=prepare_escalation|prepare_briefing; escalation_client|briefing_client=<client>`.
- When that user message is persisted, the server (`chat-stream` → `parsePrepareCtx` / `recordActionDraft`) upserts `app.client_action_drafts (finding_id, client_name, kind, conversation_id)`. The unique key is (finding, client, kind); the latest prepare wins.
- **Prepared** (outlined, chat icon) appears once a draft exists in one of the current user's chats. It comes from `drafts` on `GET /api/findings/:id`, filtered by `conversations.user_email`, and the cell also shows it optimistically right after the click. Clicking it runs `dockController.openConversation(id)`, which goes back to that chat to approve. To redraft, open **Prepared** and ask in that chat. A new Prepare is only offered before a draft exists.
- **Done chip:** "Escalated" (or "Escalation ack/closed") once an escalation exists for that client, and "Briefing approved" once a customer_briefings row exists.
- **Agent rule:** in a chat whose earlier message carried `button=prepare_*`, an approval (chip / "approve" / "yes" / edited draft) is treated as `approve_escalation|approve_briefing` for that same client. It commits only that item (selected_paths = []) and never tasks. The first follow-up chip after a prepare is the approval.
- Reset truncates `client_action_drafts`. Rows also cascade with conversations and findings.

## Per-action Approve on Recommended Actions (2026-11-05)
- Each of the top 3 recommended actions has its own **Approve** button. It calls `POST /api/findings/:id/paths/:pathId/approve`, a direct deterministic write with no LLM, through `commitRemediation`. That creates one remediation task (owner "Unassigned"), moves the finding to in_remediation and adds a decision-log entry.
- Once approved, the row shows **Approved** with the task status (Task created / In progress / Done) and owner beneath it.
- The finding-level "Approve recommended actions" button is removed. The separate tasks list is now "Other Remediation Tasks" and only lists tasks for actions not shown in the top 3 (e.g. created from chat).
- `commitRemediation` never tasks the same path twice (the agent's approvals included).

## Task lifecycle + Tasks view (2026-11-05)
- **States:** To do (`created`) → In progress → Done, with Reopen from Done.
- **Owner:** defaults to "Unassigned" and is shown in red. Use "Assign to me" or click the owner name to type one.
- **API:**
  - `PATCH /api/tasks/:id {status?, owner?}` is a direct write. It appends a decision-log entry ("Task updated: <title>", e.g. "To do → In progress; owner Unassigned → x") and fires dataMutated.
  - `GET /api/tasks` lists every task joined to its finding.
- **Where the controls appear (`client/src/tasks/TaskControls.tsx`):**
  - On the Remediation tab, under each approved action.
  - In "Other Remediation Tasks".
  - On each **Investigations** card, in its "Remediation tasks" list (in progress first, done struck through).
  - On the investigation workspace (Open investigation), in a "Remediation tasks" panel.
- **No separate Tasks view:** tasks belong to a finding's remediation, so they're worked on the finding's Investigations card and Remediation tab. The Findings | Tasks toggle was tried and removed (2026-11-05).
- **Deferred:** ITSM ticket references (illustrative ServiceNow/Jira ids), and Verified / Not effective by later scans (live mode only).

## Demo trims (2026-11-05)
- **"↻ Rescan portfolio" removed** from the DM Briefing. It only refetched the page, so it did no real scan. In live mode the real re-check lives in Admin → Live.
- **Reports tab removed** from both the DM and VP navs, and the `/reports` route is gone. Comparison reports still download and email from Benchmarking, and each one is still saved to `app.reports` as an audit record. `client/src/reports/` is kept but not routed.
- **Book-of-business / client-count lines removed:**
  - the VP header "Book of business · N practices · M clients";
  - the QBR "Delivery VP · managed services portfolio · …" line;
  - the Executive Briefing "portfolio roll-up · scan … · N clients · …" line;
  - (earlier) Benchmarking "All-client book · N accounts".
- **Executive Briefing compacted:** the headline is 28px (was 4xl) with the subline at text-sm, and the page padding is tighter. The KPI tiles are a single compact row (label above, value and delta inline, about 64px tall instead of about 116px).

## Practices "So what" + Delivery Manager KPI footnotes (2026-11-05)
- **Practices So what** (`04_gold_insights.sql` → `practices_row`): rewritten prompt. Body = 3 sentences: (1) stake — declining practices' revenue share + $ ARR at renewal risk; (2) priority practice (steepest decline) + its supported action with actual values (scope creep %, senior share %); (3) size of prize — VPF-03 staffing-mix lever in bps. No rule thresholds, no "pyramid"/"reference operating model", no restating the table. AI judgment = biggest caveat (share of the gap staffing mix does not explain). Frozen into `narrative_cache`; other surfaces unchanged (cache hits).
- **KPI footnotes** (`KpiCards.tsx`): each tile has a plain-English delta line + context line + label tooltip. Backlog: "Up X% over N weeks at clients with open findings" / "Largest backlogs: A, B". FCR: "X pts behind best-in-class Client (Y%)" / "Clients with no open findings average Z%". Cost to serve: "Highest: Client at $Y" / "Per incident · last N days".

## Comparison report → "Learn from a peer" (2026-11-05)
Replaces the median-gap report ("lift FCR toward X%"). Builder: `client/src/benchmarking/peerReport.ts` (pure; inputs = scorecard, `ops_profile` chart (+`incidents_30d`), the focus client's open findings, `finding_root_causes` chart).
- **Peer:** same practice, same ITSM tool first, highest FCR, must beat the focus on FCR. Picking exactly one client in *Compare with* overrides. No better peer → "practice leader" variant listing clients that would pick it as their peer.
- **Sections:** Learn from (peer + KPI strip: FCR, handoffs/incident, cost/ticket, backlog) · What the peer does differently (intake design if peer is two-stage; KB use gap ≥5 pts; auto-resolve gap ≥5 pts; queues/incident gap ≥0.1) · Why the gap exists (the client's findings' `kind='cause'` statements) · What closing it is worth per month (gap × incidents_30d: first-contact resolutions, handoffs, cost to serve) · What to change, in order (finding top actions first, linked to the investigation; then copy-the-peer changes) · Talking points (peer anonymised).
- PDF (`reportDoc.ts buildPeerHtml`) renders the same; `ReportPayload.peer` stored on save. Legacy payloads without `peer` render with the old layout.

## Agent model-call scope fallback (2026-11-05) — REVERTED, see follow-up
On this workspace the user's OBO token can come back without `model-serving` even though the app requests it (403 "Invalid scope, required scopes: model-serving"), including after a fresh login. `configureAgentsSdk` (server/agent/serviceops.ts) now retries a 403-scope model call once as the app service principal and keeps using the SP for the rest of that turn. Only the LLM call falls back; Genie/SQL/Lakebase tools stay on-behalf-of the user. Log line: `[openai-shim] OBO token lacks model-serving scope — retrying as app service principal`.
- **2026-11-05 follow-up — fallback reverted.** Investigation: the user's fresh OBO token *did* carry `model-serving` (checked via `GET /api/admin/token-scopes`, which returns only scope/aud/iat/exp claims, never the token), and scoped M2M tokens (`model-serving` alone, `serving.serving-endpoints` alone, combinations) all got 200 from `/serving-endpoints/responses` and `/invocations`. The agent then worked with OBO, no fallback. Most likely cause: tokens issued around the deploy-time `apps update` scope re-pin, before the new scopes took effect. deploy.sh now re-pins only when `effective_user_api_scopes` lacks `model-serving`.
