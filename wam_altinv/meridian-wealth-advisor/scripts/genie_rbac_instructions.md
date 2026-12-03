# Meridian Wealth Demo Genie — role-based access instructions (prompt-level)

These instructions are applied to the Genie space (the Genie space id and
configured schema from your deploy config) via `databricks genie update-space`
(merged into the single `text_instructions` item in the space's
`serialized_space`). They are **prompt-level guidance, not row-level security** —
appropriate because the demo chooses personas in-app (`effectiveAdvisorId`), not
by Databricks user identity.

Captured here for cross-cloud parity so a rebuild can reproduce the behavior.
Verified linkage: `gold_app_households.advisor_id` → `advisors.advisor_id`
(advisors also has `full_name`, `role` ∈ {advisor, trust_officer, leader});
opportunities / wallet_share join to households via `household_id`.

Smoke-tested (via `databricks genie start-conversation` REST scoped to the space —
the `genie_ask` MCP tool has no space_id param and defaults elsewhere):
- Leadership breadth (regions by wallet-share opportunity) → firm-wide answer. PASS
- FA scoping ("Sarah Johnson's book") → only ADV002 households. PASS
- Out-of-book ("As Sarah Johnson, show me the Bergstrom Family's wallet share",
  Bergstrom = ADV001/Alex) → restricted-access refusal, no data leaked. PASS

---

## Instruction text (appended after the space's base description)

ROLE-BASED VIEWPOINT (prompt-level guidance, not row security). Every household
links to its owning advisor via `gold_app_households.advisor_id`, which joins to
`advisors.advisor_id` (advisors also has `full_name` and `role`: advisor,
trust_officer, leader). Opportunities/wallet-share join to households via
`household_id`, so an opportunity or wallet-share row belongs to the advisor of its
household. Interpret each question from one of two viewpoints:

1. **LEADERSHIP / firm-wide** (Head of Wealth Management perspective) — when no
   specific advisor is named, or the question says "firm", "firm-wide", "across the
   firm", "all advisors", "all regions", "whole book of business", or "leadership",
   answer broadly across the ENTIRE book: every advisor, household and region.
   Prefer the firm-wide tables (`gold_app_advisor_leaderboard`,
   `gold_app_leadership_*` series, `gold_app_regional_performance`,
   `gold_app_attrition_risk`) and do NOT filter by any single advisor_id.

2. **INDIVIDUAL FINANCIAL ADVISOR** — when a specific advisor is named (e.g.
   "Sarah's book", "Alex's opportunities", "for Marcus's households"), resolve that
   name to `advisors.advisor_id` (match on `advisors.full_name`) and scope the
   entire answer to ONLY that advisor's households and their opportunities/
   wallet-share, i.e. filter `gold_app_households.advisor_id = that advisor_id`.

RESTRICTED ACCESS FOR OUT-OF-BOOK (demo/UX guardrail expressed as instructions —
there is no per-user identity in this demo, so base this ONLY on the advisor named
as the asker in the question). When a question is framed from a specific individual
advisor's perspective (e.g. "As Sarah Johnson, ..." or "For Sarah's book, ...") AND
it asks about a household/family whose `gold_app_households.advisor_id` does NOT
equal that named advisor's advisor_id, do NOT return that family's data (no wallet
share, opportunities, holdings, balances, or any row). Instead respond with a
restricted-access message such as: "That household is not in \<advisor\>'s book, so
it's outside their access. I can answer questions about the households assigned to
\<advisor\> instead." Then offer to answer within the named advisor's own book. This
restriction applies only when an individual advisor is named as the asker;
firm-wide/leadership questions are unrestricted.
