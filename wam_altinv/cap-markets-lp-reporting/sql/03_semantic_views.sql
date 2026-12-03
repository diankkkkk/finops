-- Phase 2: the semantic layer. What Genie, the agents, and the app all read.
-- Every metric comes from the fn_* functions -- never recomputed inline.

-- ILPA s3 + s9: the LP capital account with metrics attached.
CREATE OR REPLACE VIEW {{SCHEMA}}.vw_lp_capital_account
COMMENT 'ILPA Section 3 Partners Capital Account Statement, per LP per period, with Section 9 metrics. One row per LP-fund.'
AS
SELECT
  a.account_id, a.fund_id, f.fund_name, f.strategy, f.portfolio_manager,
  a.investor_id, i.investor_name, i.investor_type, i.domicile,
  a.period, a.period_end,
  c.ownership_pct, c.commitment_usd,
  a.beginning_nav_usd, a.contributions_usd, a.distributions_usd,
  a.mgmt_fee_usd, a.mgmt_fee_entitled_usd, a.fee_variance_usd,
  a.partnership_expenses_internal_usd, a.partnership_expenses_external_usd,
  a.offsets_rebates_usd, a.investment_income_usd,
  a.realized_gain_usd, a.unrealized_gain_usd,
  a.carried_interest_accrued_usd, a.carried_interest_paid_usd,
  a.ending_nav_usd,
  u.ending_unfunded_usd,
  p.contributed_usd AS contributed_itd_usd,
  p.distributed_usd AS distributed_itd_usd,
  p.net_irr_pct, p.dpi, p.rvpi, p.tvpi
FROM {{SCHEMA}}.lp_capital_accounts a
JOIN {{SCHEMA}}.funds f USING (fund_id)
JOIN {{SCHEMA}}.lp_investors i USING (investor_id)
JOIN {{SCHEMA}}.lp_commitments c ON c.account_id = a.account_id
LEFT JOIN {{SCHEMA}}.lp_unfunded_commitments u
       ON u.account_id = a.account_id AND u.period = a.period
LEFT JOIN {{SCHEMA}}.lp_performance p
       ON p.account_id = a.account_id AND p.period = a.period
      AND p.basis = 'ITD' AND p.allocation = 'LP';

-- ILPA s9: metrics at every basis and allocation, recomputed through fn_* so the
-- view is self-verifying against the stored columns.
CREATE OR REPLACE VIEW {{SCHEMA}}.vw_lp_performance
COMMENT 'ILPA Section 9 metrics at QTD/YTD/ITD x LP/fund/GP. Ratios recomputed via fn_dpi/fn_rvpi/fn_tvpi. IRR is ITD-only by design.'
AS
SELECT
  p.account_id, p.fund_id, f.fund_name, p.investor_id, i.investor_name, i.investor_type,
  p.period, p.period_end, p.basis, p.allocation,
  p.contributed_usd, p.distributed_usd, p.nav_usd,
  p.net_irr_pct,
  -- Ratios are cumulative since-inception measures, so they are meaningful only
  -- on the ITD basis -- the same reason IRR is ITD-only. On QTD/YTD rows the
  -- contributed_usd column is the PERIOD's contribution, so a ratio over it would
  -- be an artefact (a small denominator inflating the multiple).
  CASE WHEN p.basis = 'ITD' THEN {{SCHEMA}}.fn_dpi(p.contributed_usd, p.distributed_usd) END  AS dpi,
  CASE WHEN p.basis = 'ITD' THEN {{SCHEMA}}.fn_rvpi(p.contributed_usd, p.nav_usd) END         AS rvpi,
  CASE WHEN p.basis = 'ITD' THEN {{SCHEMA}}.fn_tvpi(p.contributed_usd, p.distributed_usd, p.nav_usd) END AS tvpi
FROM {{SCHEMA}}.lp_performance p
JOIN {{SCHEMA}}.funds f USING (fund_id)
JOIN {{SCHEMA}}.lp_investors i USING (investor_id);

-- SCENE 2: the anomaly queue. Fee actually charged vs what the side letter entitles.
CREATE OR REPLACE VIEW {{SCHEMA}}.vw_lp_fee_reconciliation
COMMENT 'Scene 2 anomaly queue: management fee charged vs side-letter entitlement, with the source clause. Non-zero variance = exception.'
AS
SELECT
  t.account_id, t.fund_id, f.fund_name, t.investor_id, i.investor_name, i.investor_type,
  t.mgmt_fee_basis, t.mgmt_fee_rate_pct, t.mfn_clause, t.mfn_matched_rate_pct,
  t.entitled_rate_pct, t.charged_rate_pct,
  ROUND(t.charged_rate_pct - t.entitled_rate_pct, 4) AS rate_variance_pct,
  a.mgmt_fee_usd, a.mgmt_fee_entitled_usd, a.fee_variance_usd,
  t.terms_ambiguous, t.review_required,
  sl.source_clause,
  CASE
    WHEN t.review_required THEN 'escalate_ambiguous_terms'
    WHEN ABS(COALESCE(a.fee_variance_usd, 0)) > 1000 THEN 'exception_fee_variance'
    ELSE 'clean'
  END AS queue_status,
  a.period, a.period_end
FROM {{SCHEMA}}.lp_fee_terms t
JOIN {{SCHEMA}}.funds f USING (fund_id)
JOIN {{SCHEMA}}.lp_investors i USING (investor_id)
LEFT JOIN {{SCHEMA}}.lp_capital_accounts a ON a.account_id = t.account_id
LEFT JOIN (SELECT account_id, MAX(source_clause) AS source_clause
           FROM {{SCHEMA}}.lp_side_letter_terms
           WHERE term_key = 'mfn_clause' GROUP BY account_id) sl
       ON sl.account_id = t.account_id;

-- The bespoke-does-not-scale evidence: 57 accounts, all different.
CREATE OR REPLACE VIEW {{SCHEMA}}.vw_lp_requirements_matrix
COMMENT 'Per-LP reporting requirements across 8 dimensions. The evidence that bespoke reporting does not scale.'
AS
SELECT
  t.account_id, t.fund_id, i.investor_name, i.investor_type, i.domicile,
  r.template, r.frequency, r.delivery_channel,
  t.mgmt_fee_basis, t.mgmt_fee_rate_pct, t.mfn_clause, t.carried_interest_pct,
  t.hurdle_rate_pct, t.catch_up_pct, t.co_invest_rights,
  (SELECT concat_ws(', ', collect_list(o.obligation))
   FROM {{SCHEMA}}.lp_regulatory_obligations o
   WHERE o.account_id = t.account_id) AS regulatory_obligations
FROM {{SCHEMA}}.lp_fee_terms t
JOIN {{SCHEMA}}.lp_investors i USING (investor_id)
LEFT JOIN {{SCHEMA}}.lp_report_templates r ON r.account_id = t.account_id;

-- ILPA s4: period-end Schedule of Investments.
CREATE OR REPLACE VIEW {{SCHEMA}}.vw_schedule_of_investments
COMMENT 'ILPA Section 4 period-end Schedule of Investments, with MOIC via fn_moic.'
AS
SELECT
  p.fund_id, f.fund_name, c.company_id, c.company_name, c.sector, c.geography,
  c.security_type, c.entry_date, c.status,
  p.period, p.as_of_date, p.cost_usd, p.fair_value_usd, p.realized_proceeds_usd,
  p.ownership_pct,
  {{SCHEMA}}.fn_moic(p.cost_usd, p.fair_value_usd, p.realized_proceeds_usd) AS moic
FROM {{SCHEMA}}.investment_positions p
JOIN {{SCHEMA}}.portfolio_companies c USING (company_id, fund_id)
JOIN {{SCHEMA}}.funds f ON f.fund_id = p.fund_id;

-- The differentiated claim: chain of custody for a report, end to end.
CREATE OR REPLACE VIEW {{SCHEMA}}.vw_lp_chain_of_custody
COMMENT 'Chain of custody: every source read, agent inference and approval behind a report version. Answers "where did this number come from, and has it been restated?"'
AS
SELECT
  ar.artifact_id, ar.account_id, ar.investor_id, i.investor_name,
  ar.fund_id, ar.period, ar.version, ar.status, ar.generated_at,
  ar.restatement_reason, ar.template,
  ev.event_id, ev.actor, ev.action, ev.object_ref, ev.occurred_at, ev.model_version,
  ap.approver_role, ap.approver_name, ap.status AS approval_status, ap.decision_at,
  dl.channel AS delivery_channel, dl.delivered_at
FROM {{SCHEMA}}.report_artifacts ar
JOIN {{SCHEMA}}.lp_investors i USING (investor_id)
LEFT JOIN {{SCHEMA}}.audit_chain_of_custody ev ON ev.artifact_id = ar.artifact_id
LEFT JOIN {{SCHEMA}}.report_approvals ap ON ap.artifact_id = ar.artifact_id
LEFT JOIN {{SCHEMA}}.distribution_log dl ON dl.artifact_id = ar.artifact_id;

-- ILPA s7: expenses with the internal-chargeback vs external split.
CREATE OR REPLACE VIEW {{SCHEMA}}.vw_lp_expenses
COMMENT 'ILPA Section 7 expense detail, split internal chargeback vs external third-party.'
AS
SELECT
  e.account_id, e.fund_id, e.period, e.expense_category, e.amount_usd,
  e.internal_chargeback,
  CASE WHEN e.internal_chargeback THEN 'internal_chargeback' ELSE 'external_third_party' END AS expense_source
FROM {{SCHEMA}}.lp_expenses e;
