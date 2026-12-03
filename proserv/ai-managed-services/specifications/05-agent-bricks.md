# Ask Genie Agent (the in-app coordinator)

**Status:** IMPLEMENTED 2026-11-05. It replaces the Multi-Agent Supervisor, which is being deprecated. The cut-over plan
and its history are in `05b-agent-coordinator-plan.md`.

**What users see:** everything is presented as **Genie**:
- the "Ask Genie" chat dock;
- Thinking-panel steps labelled "Genie · Delivery data", "Genie · Portfolio data", "Genie · Draft remediation plan" and
  so on;
- the Platform page animation (question → Genie → specialists);
- the architecture tile "Ask Genie agent".

The words supervisor and coordinator never appear in the UI.

**What it is:** the in-app agent in `app/server/agent/serviceops.ts`.
- **Built on:** the OpenAI Agents SDK against Databricks Model Serving `databricks-gpt-5-4` (Responses API).
- **Traced in:** MLflow, one trace per turn (agent run → tool spans → Genie). Admin → "Ask Genie traces" links to it.
- **Hosting:** it runs inside the Databricks App `dbgen-sdi-d849bb`. There is no separate serving endpoint.

**Knowledge:** there is no Knowledge Assistant. MSA/SOW constraints are structured fields (`msa_constraint`) on
`gold_remediation_paths`, read by the finding tools.

## Specialists (tools)

| Tool | Specialist | Purpose |
|---|---|---|
| `query_data(space='delivery')` | Genie space `Service Ops (Delivery Manager)_d849bb` (`01f1c1a9e0b31a7888c53840fdab5089`, `build_genie.py`) | Client operations: incidents, handoffs, FCR, SLA/breach windows, backlog, client health, cohort benchmark, root cause |
| `query_data(space='portfolio')` | Genie space `Portfolio Commercial (Delivery VP)_d849bb` (`01f1cbf6eda01ef6af9f8ea98adacc7d`, `build_genie_vp.py`) | Margin, ARR at renewal risk, NRR, practices, pyramid, scope creep per account |
| `get_finding_detail` / `get_vp_finding` | Lakebase mirror and gold (~1–2 s) | Finding facts plus ranked paths, or VP facts plus per-account evidence |
| `draft_remediation_plan` | Lakebase and gold (pure) | Ranked paths with MSA/SOW constraints, escalation target, briefing scaffold |
| `commit_remediation` | Lakebase (atomic write, number-guarded) | Only after explicit approval |

`query_data` continues the chat's Genie thread for each space, so follow-ups keep context.

> **Why two spaces:** "at risk", "margin" and "findings" mean different things to the two personas: client health vs
> ARR at renewal risk, and FND-* vs VPF-*. One space per persona keeps each under ~15 tables with one meaning per term.

## Routing rules (in the agent instructions)

These rules were ported from the former Supervisor:

- **Delivery space:** client operations → `space='delivery'`.
- **Portfolio space:** portfolio / commercial → `space='portfolio'`.
- **Both:** a cross-persona question → ONE call to each space in the same step. Join the results by client name.
- **Call budget:** the fewest Genie calls, at most two per turn. No retries on error. Never send SQL. Never give a
  figure from memory.
- **Contract terms** come from the finding / plan tools, not Genie.
- **Root cause:** "Why is <metric> rising?" IS answerable. Make ONE delivery `query_data` call for the
  root-cause decomposition (`gold_signal_root_cause`, `gold_finding_root_causes`) plus the benchmark client
  (`gold_signal_benchmark`). The answer covers volume vs routing, the mis-triage share, structural vs cohort and the
  benchmark client, then offers the remediation plan. Without this rule, the agent treated "why" as an unrecorded reason
  and refused (found in testing on 2026-11-05).
- **Unrecorded reasons:** if the data does not record a HUMAN reason (change requests, meeting notes, ticket text), don't
  query. Say so and give the closest metric.
- **Ids:** never show internal ids (FND-, VPF-, PATH-, ENG-, CLT-, MSA-).
- **Answer shape for open questions:** WHAT → WHY (only what the data records) → SO WHAT → WHAT NOW.
- **Governance:** cross-client comparisons use the normalized benchmark views only.
- **Fast paths:**
  - VP findings (MODE V) answer from `get_vp_finding` only.
  - DM findings (MODE D) answer from `get_finding_detail`.
  - Actions use the 3-phase draft → approve → commit chain (MODE B).

## Demo flow

| Step | Ian asks | Routes to | Response |
|---|---|---|---|
| 1 | "Why is payments backlog rising?" | `get_finding_detail` and/or `query_data` delivery (1 call) | Volume vs baseline, mis-triage share of handoff growth, structural vs cohort, benchmark client |
| 1b | VP: "how much has effort grown on Northstar and what is it leaking?" | `get_vp_finding` (or `query_data` portfolio) | Per-account figures. It says the reasons are not recorded |
| 2 | "What should I change this week?" | `get_finding_detail` → `draft_remediation_plan` | 3 ranked paths with confidence, impact, effort and the MSA/SOW constraint, plus escalation and briefing drafts. STOP |
| 3 | "Approve A + B" | `commit_remediation` | Atomic write. The cockpit re-renders |

## Validation

1. Step 1 reaches the root cause (flat volume, handoff spike, mis-triage, exposure) and names the benchmark client.
2. Step 2 returns 3 paths with the exact `msa_constraint` text.
3. A cross-persona question makes one call to each space.
4. The MLflow trace shows the Genie spans.
5. The number guard holds on commit.
