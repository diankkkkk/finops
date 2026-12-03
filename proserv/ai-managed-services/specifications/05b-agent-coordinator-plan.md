# 05b — Plan: Replace the Multi-Agent Supervisor with our own Agent Coordinator

**Status: DONE 2026-11-05** (Steps 3–6; Step 7 — deleting the Supervisor resource — waits for sign-off).
Decision: no separate coordinator name. The agent presents as **Genie** ("Ask Genie agent"). Spec 05 is now the
current spec; this file is kept as history.

## 1. Where the Supervisor sits today

- **The app already has a coordinator:** the `ServiceOps` agent (`app/server/agent/serviceops.ts`), built on the
  OpenAI Agents SDK and calling Databricks Model Serving, traced in MLflow. It owns the conversation and these tools:

  | Tool | What it does |
  |---|---|
  | `get_finding_detail` / `get_vp_finding` | Finding facts from gold (~2 s) |
  | `draft_remediation_plan` / `commit_remediation` | Ranked paths; approval-gated write to Lakebase |
  | `query_data(question, space)` | **Direct** Genie call to the DM space (`delivery`) or the VP space (`portfolio`), continues the chat's Genie thread |
  | `ask_portfolio(question)` | **The only Supervisor touchpoint**: passes the question to MAS endpoint `mas-bc7b3e7f-endpoint` |

- **The Supervisor routes to the same two Genie spaces `query_data` already reaches.** The prompt limits
  `ask_portfolio` to "MSA / SOW / runbook text", but there is no Knowledge Assistant: contract constraints are
  structured fields in gold. So the Supervisor is a slower (30 s–3 min) path to the same data.
- **It is central in the story, not the code.** It appears in:
  - the README talk track ("the assistant is a Multi-Agent Supervisor"), Products Showcased and asset tables;
  - the architecture diagram (`supervisor-agent` node);
  - the Platform page animation ("Supervisor → Genie / tools");
  - Admin's "Supervisor (MAS) traces" link;
  - the Deployed Resources entry;
  - specs 04 and 05.
- **There is already an off switch:** `ask_portfolio` is only registered when `MAS_ENDPOINT_NAME` is set.

## 2. Target design

**The in-app `ServiceOps` agent becomes the named "Agent Coordinator".** No new serving endpoint for the demo.

- **Specialists = tools:**
  - two Genie analysts: `query_data` with `space=delivery|portfolio`;
  - the findings, remediation and write-back tools.
  
  This is the same fan-out the Supervisor did, minus one LLM hop.
- **Port the Supervisor's routing rules into the coordinator prompt:**
  - **Routing table:** operations → delivery; margin / ARR / scope → portfolio. A cross-persona question gets one
    call to each.
  - The fewest Genie questions; no retries; no figures from memory.
  - "Data doesn't record reasons": say so, don't query.
  - No internal ids in answers.
  - Synthesis order: WHAT / WHY / SO WHAT / WHAT NOW.
  - Governance: cohort views only.
  
  Most of these already exist. The routing table and synthesis shape are the gaps.
- **Parallel fan-out:** allow parallel tool calls so a cross-persona question runs both Genie calls at once. This is
  the one speed gain over the Supervisor.
- **Thinking panel:** shows each specialist call (Genie space, question, SQL, rows) from the existing tool spans.
  This replaces the MAS sub-agent stream.
- **Tracing:** one MLflow trace per turn: coordinator → tool spans → Genie. Admin links to the app's own experiment
  instead of the MAS traces.

**Alternative (only if needed later):** deploy the coordinator as its own Model Serving agent endpoint (Agent
Framework), so other front ends (Slack, Genie One, another app) can call it. It costs a new endpoint, deployment and
auth path; the demo gets nothing from it.

## 3. Steps

**Step 1 — Baseline (no changes)**
1. Record the current answers and MLflow traces for the demo flow:
   - DM: "Why is payments backlog rising?"
   - DM: "What should I change this week?"
   - VP: the scope-creep drill-down.
   - One cross-persona question.
2. From recent traces, count how often `ask_portfolio` was actually called.

**Step 2 — Dark test (config only, reversible)**
1. Deploy the demo with `MAS_ENDPOINT_NAME` empty. The coordinator then runs without the Supervisor.
2. Re-run the Step 1 questions. Compare figures (they must match gold), latency and answer quality.
3. Roll back = restore the variable.

**Step 3 — Coordinator upgrade (code)**
1. Rename `ServiceOps` → Agent Coordinator in user-visible labels and the trace name.
2. Add the routing table, cross-persona rule and synthesis shape to the instructions.
3. Remove the `ask_portfolio` lines and "do NOT call … ask_portfolio" mentions.
4. Enable parallel tool calls. If the evals need it, change the `query_data` cap from 2 per turn to 2 per space.
5. Check that the Thinking panel labels Genie calls by specialist ("Delivery analyst", "Portfolio analyst").

**Step 4 — Remove Supervisor code and config**
1. Delete `server/agent/tools/mas.ts`, `askPortfolioTool` and the `callMasEndpoint` import.
2. Remove `masEndpointName` from `config/app.json`, `server/server.ts` (schema + boot warning),
   `server/routes/config.ts` (Deployed Resources entry), `chat-stream` / `routes/chat.ts` plumbing,
   `.env`, `.env.live`, `.env.template` and `scripts/finalize_app.sh`.
3. Admin: replace "Supervisor (MAS) traces" with "Agent Coordinator traces".
4. Run the server and client typechecks.

**Step 5 — Story and visuals**
1. **Platform page animation:** "Supervisor" → "Agent Coordinator"; the specialists stay (Genie, Remediation tools,
   Findings).
2. **Architecture diagram:** replace the `supervisor-agent` node with "Agent Coordinator (Databricks App · Agents SDK
   on Model Serving · MLflow)", with edges to both Genie spaces and Lakebase.
3. **README:**
   - talk track (Overview, Act 2);
   - Products Showcased: drop the MAS row; add "Model Serving (Foundation Model API) + MLflow Tracing" as Build and
     a "custom agent coordinator" line;
   - asset tables and flow diagram.
4. **Specs:** rewrite 05 as the coordinator spec (tools, routing rules, demo flow, validation); fix the "MAS tool"
   references in 04.

**Step 6 — Validate and cut over**
1. Re-run the Step 1 set:
   - same figures as gold, and the number guard holds;
   - each answer uses at most 2 Genie calls;
   - latency at or below baseline;
   - one MLflow trace per turn, showing the specialist spans.
2. Demo safety:
   - redeploy the demo;
   - Admin Reset → zero state;
   - full walkthrough (Acts 1–4) in the app.

**Step 7 — Retire the Supervisor resource (last, after sign-off)**
1. ✅ Done 2026-11-05: deleted the Supervisor `supervisor-agents/bc7b3e7f-…` and endpoint `mas-bc7b3e7f-endpoint`.
2. Move them in `resources.json` to a `retired` note.
3. The Genie spaces stay; they are the specialists.

## 4. Risks

| Risk | Mitigation |
|---|---|
| Answer quality drops on open "why" questions without the Supervisor's synthesis step | Port its synthesis rules; Step 2 dark test before any code change |
| Talk track loses the "multi-agent" beat | The coordinator still fans out to specialist agents (Genie spaces) and shows it live in the Thinking panel; position it as "your own coordinator, governed and traced on Databricks" |
| Live mode | Already runs without the Supervisor; no extra work |

## 5. Decisions needed

1. Keep the coordinator in-app (recommended), or a separate serving endpoint for reuse by other front ends?
2. Name shown to users: "Agent Coordinator", "Service Delivery Assistant", or another?
3. Is any knowledge lookup over real MSA / SOW / runbook documents wanted later (a Knowledge Assistant or Vector
   Search as a third specialist)? This plan does not add one.
