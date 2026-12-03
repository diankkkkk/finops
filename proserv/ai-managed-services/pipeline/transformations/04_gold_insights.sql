-- Insights: the narrative text the app shows for VP / practice surfaces.
--   1. gold_insight_facts  — one row per (surface, subject). SQL decides the
--      conclusions: evidence lists only TRUE flags ("Established facts") and
--      FALSE ones explicitly ("Do NOT claim"). Deterministic fallback text.
--   2. gold_insights       — ai_query narrates the evidence (structured JSON);
--      a number guard rejects any text containing a figure not present in
--      the evidence and falls back. Soft judgments are returned separately
--      in ai_judgment and labelled as AI in the UI.
-- Rules: gold_detection_rules · Flags: gold_practice_insight_flags,
-- gold_portfolio_insight_flags · Findings: gold_vp_findings_facts.

CREATE OR REFRESH MATERIALIZED VIEW gold_insight_facts AS
WITH r AS (SELECT * FROM gold_detection_rules),
pf AS (SELECT * FROM gold_portfolio_insight_flags),
k  AS (SELECT * FROM gold_vp_kpis),
pr AS (SELECT * FROM gold_practice_insight_flags),
vf AS (SELECT * FROM gold_vp_findings_facts),
lists AS (
  SELECT
    ARRAY_JOIN(SORT_ARRAY(COLLECT_LIST(CASE WHEN is_top_heavy THEN practice END)), ', ')         AS top_heavy,
    ARRAY_JOIN(SORT_ARRAY(COLLECT_LIST(CASE WHEN is_repricing_overdue THEN practice END)), ', ') AS repricing,
    ARRAY_JOIN(SORT_ARRAY(COLLECT_LIST(CONCAT(practice, ' ', CAST(fixed_fee_share_pct AS STRING), '%'))), '; ') AS ff_mix,
    ARRAY_JOIN(SORT_ARRAY(COLLECT_LIST(CONCAT(practice, ' ', CAST(margin_pct AS STRING), '% (',
      CAST(margin_delta_bps_vs_q1 AS STRING), ' bps vs ', baseline_quarter, ', pyramid ', pyramid_ratio, ')'))), '; ') AS margins,
    MAX(CASE WHEN is_reference THEN pyramid_ratio END) AS ref_pyramid,
    MAX(CASE WHEN is_reference THEN margin_pct END)    AS ref_margin,
    MAX(CASE WHEN is_steepest_decline THEN margin_pct END) AS steep_margin,
    MAX(CASE WHEN is_steepest_decline THEN margin_delta_bps_vs_q1 END) AS steep_bps,
    -- Actual values (never rule thresholds) for the practices so-what.
    MAX(CASE WHEN is_reference THEN senior_share_pct END) AS ref_senior,
    MAX(CASE WHEN is_reference THEN arr_at_risk_usd END) AS ref_arr,
    CONCAT('$', FORMAT_NUMBER(SUM(CASE WHEN is_declining THEN arr_at_risk_usd ELSE 0 END) / 1e6, 1), 'M') AS declining_arr,
    CONCAT('$', FORMAT_NUMBER(SUM(arr_at_risk_usd) / 1e6, 1), 'M') AS total_arr,
    ARRAY_JOIN(SORT_ARRAY(COLLECT_LIST(CASE WHEN is_top_heavy THEN CONCAT(practice, ' ', CAST(senior_share_pct AS STRING), '%') END)), '; ') AS top_heavy_vals,
    ARRAY_JOIN(SORT_ARRAY(COLLECT_LIST(CASE WHEN is_repricing_overdue THEN CONCAT(practice, ' ', CAST(avg_scope_creep_pct AS STRING), '%') END)), '; ') AS repricing_vals,
    MAX(CASE WHEN is_steepest_decline THEN practice END) AS prio_practice,
    MAX(CASE WHEN is_steepest_decline THEN CONCAT('$', FORMAT_NUMBER(arr_at_risk_usd / 1e6, 1), 'M') END) AS prio_arr,
    MAX(CASE WHEN is_steepest_decline THEN is_repricing_overdue END) AS prio_repricing,
    MAX(CASE WHEN is_steepest_decline THEN avg_scope_creep_pct END) AS prio_creep,
    MAX(CASE WHEN is_steepest_decline THEN is_top_heavy END) AS prio_top_heavy,
    MAX(CASE WHEN is_steepest_decline THEN senior_share_pct END) AS prio_senior
  FROM pr
),
-- The staffing-mix lever (VPF-03): its bps value and how much of the gap it closes.
lever3 AS (
  SELECT MAX(CASE WHEN finding_id = 'VPF-03' THEN impact_bps_high END) AS bps,
         MAX(CASE WHEN finding_id = 'VPF-03' THEN evidence_pct END)   AS gap_pct
  FROM vf
),

-- ── Exec briefing headline (portfolio)
exec_row AS (
  SELECT 'exec_briefing' AS surface, 'portfolio' AS subject,
    'headline: max 14 words, states margin direction vs the baseline quarter and whether the change is concentrated or broad. subline: max 30 words, which practices and how much ARR is at renewal risk.' AS instructions,
    CONCAT_WS('\n',
      'Established facts:',
      CONCAT('- Blended margin ', CAST(k.blended_margin_pct AS STRING), '% in ', k.current_quarter, ', ',
             CAST(k.margin_delta_bps_vs_q1 AS STRING), ' bps vs ', k.baseline_quarter, '.'),
      CONCAT('- ', CAST(pf.declining_practices AS STRING), ' of ', CAST(pf.practices AS STRING),
             ' practices declined: ', COALESCE(pf.declining_names, 'none'), '.'),
      CASE WHEN pf.decline_is_concentrated THEN '- The decline is CONCENTRATED in those practices, not broad.' END,
      CONCAT('- ARR at renewal risk $', CAST(ROUND(k.arr_at_renewal_risk_usd / 1e6, 1) AS STRING), 'M across ',
             CAST(k.accounts_at_renewal_risk AS STRING), ' accounts, ',
             CASE WHEN k.arr_at_risk_change_usd >= 0 THEN 'up ' ELSE 'down ' END, '$',
             CAST(ROUND(ABS(k.arr_at_risk_change_usd) / 1e6, 1) AS STRING), 'M vs last quarter.'),
      'Do NOT claim:',
      CASE WHEN NOT pf.decline_is_concentrated THEN '- that the decline is concentrated' END,
      CASE WHEN NOT pf.is_margin_declining THEN '- that margin is declining' END,
      '- any cause not listed above'
    ) AS evidence,
    CONCAT('Blended margin ', CASE WHEN k.margin_delta_bps_vs_q1 < 0 THEN 'down ' ELSE 'up ' END,
           CAST(ABS(k.margin_delta_bps_vs_q1) AS STRING), ' bps vs ', k.baseline_quarter,
           CASE WHEN pf.decline_is_concentrated THEN ' — concentrated, not broad' ELSE '' END) AS fb_headline,
    CONCAT(CAST(pf.declining_practices AS STRING), ' of ', CAST(pf.practices AS STRING),
           ' practices declined; $', CAST(ROUND(k.arr_at_renewal_risk_usd / 1e6, 1) AS STRING), 'M ARR at renewal risk across ',
           CAST(k.accounts_at_renewal_risk AS STRING), ' accounts.') AS fb_subline,
    CAST(NULL AS STRING) AS fb_body,
    FALSE AS wants_judgment
  FROM k CROSS JOIN pf
),

-- ── Practices page (headline / subline / so-what) + AI judgment.
-- So-what = stake → priority + action → size of the prize, in plain words,
-- with actual values (never rule thresholds) and no restating of the table.
practices_row AS (
  SELECT 'practices' AS surface, 'portfolio' AS subject,
    CONCAT(
      'headline: max 10 words — the single takeaway a Delivery VP should act on (not a restatement of one margin). ',
      'subline: max 30 words — the reference practice versus the steepest decliner, with their margins. ',
      'body (the "So what"): 2-3 complete sentences, max 60 words, each ending with a period. ',
      'Sentence 1 — what is at stake: the declining practices'' share of revenue and the dollar ARR at renewal risk they hold. ',
      'Sentence 2 — which practice to act on FIRST (the PRIORITY fact) and the SUPPORTED ACTION for it, quoting the actual value behind it. ',
      'Sentence 3 — the size of the prize: the staffing-mix lever in bps and what it means. ',
      'Do not list every practice''s margin (the table shows them). Say "staffing mix", never "pyramid" or "reference operating model". Never quote a rule threshold. ',
      'ai_judgment: max 30 words — the biggest caveat on that plan (how much of the gap the staffing-mix lever leaves unexplained, and what else the facts point to). Complete sentence ending with a period.'
    ) AS instructions,
    CONCAT_WS('\n',
      'Established facts:',
      CONCAT('- Practices (', k.current_quarter, '): ', l.margins, '.'),
      CONCAT('- Portfolio blended margin ', CAST(k.blended_margin_pct AS STRING), '%.'),
      CASE WHEN pf.has_reference_practice THEN CONCAT('- ', pf.reference_practice, ' is the best-run practice: highest margin, above the blend, seniors ', CAST(l.ref_senior AS STRING), '% of headcount', CASE WHEN l.ref_arr = 0 THEN ', no ARR at renewal risk' ELSE '' END, '.') END,
      CASE WHEN pf.declining_practices > 0 THEN CONCAT('- Declining practices (', pf.declining_names, ') are ',
           CAST(pf.declining_revenue_share_pct AS STRING), '% of revenue and hold ', l.declining_arr,
           CASE WHEN l.declining_arr = l.total_arr THEN ' — all' ELSE CONCAT(' of the ', l.total_arr) END,
           ' of ARR at renewal risk.') END,
      CASE WHEN l.prio_practice IS NOT NULL THEN CONCAT('- PRIORITY: ', l.prio_practice, ' — steepest margin decline (', CAST(l.steep_bps AS STRING),
           ' bps to ', CAST(l.steep_margin AS STRING), '%) and ', l.prio_arr, ' of ARR at renewal risk.') END,
      CASE WHEN l.prio_repricing THEN CONCAT('- SUPPORTED ACTION for ', l.prio_practice, ': reprice fixed-fee contracts at renewal — work on them has grown ',
           CAST(l.prio_creep AS STRING), '% beyond the scope sold.') END,
      CASE WHEN l.prio_top_heavy THEN CONCAT('- SUPPORTED ACTION for ', l.prio_practice, ': rebalance staffing mix — seniors are ', CAST(l.prio_senior AS STRING), '% of headcount.') END,
      CASE WHEN l.top_heavy_vals <> '' THEN CONCAT('- Senior-heavy staffing mix (seniors as % of headcount): ', l.top_heavy_vals,
           CASE WHEN pf.has_reference_practice THEN CONCAT(' vs ', pf.reference_practice, ' ', CAST(l.ref_senior AS STRING), '%') ELSE '' END, '.') END,
      CASE WHEN l.repricing_vals <> '' THEN CONCAT('- Fixed-fee work grown beyond the scope sold: ', l.repricing_vals, '.') END,
      CASE WHEN pf.standardization_is_largest_lever AND lv.bps IS NOT NULL THEN CONCAT('- LARGEST LEVER: moving ', pf.declining_names,
           ' to ', pf.reference_practice, '''s staffing mix is worth up to +', CAST(lv.bps AS STRING), ' bps on the blended margin.') END,
      CASE WHEN lv.gap_pct IS NOT NULL THEN CONCAT('- The staffing mix explains ', CAST(lv.gap_pct AS STRING), '% of the margin gap to ',
           pf.reference_practice, '; ', CAST(ROUND(100 - lv.gap_pct, 1) AS STRING), '% is not explained by staffing.') END,
      'Do NOT claim:',
      CASE WHEN NOT pf.has_reference_practice THEN '- that any practice is a model for the others' END,
      CASE WHEN NOT pf.standardization_is_largest_lever THEN '- that staffing mix is the largest lever' END,
      '- shared tooling, market conditions, or any cause not listed above'
    ) AS evidence,
    CASE WHEN pf.has_reference_practice THEN CONCAT(pf.reference_practice, ' is carrying the blended number')
         ELSE 'Practice margins vs the portfolio blend' END AS fb_headline,
    CONCAT(COALESCE(pf.reference_practice, ''), CASE WHEN pf.has_reference_practice THEN CONCAT(' runs at ', CAST(l.ref_margin AS STRING), '% margin; ') ELSE '' END,
           COALESCE(CONCAT(pf.steepest_decline_practice, ' is at ', CAST(l.steep_margin AS STRING), '% (', CAST(l.steep_bps AS STRING), ' bps vs ', k.baseline_quarter, ').'), '')) AS fb_subline,
    CASE WHEN pf.declining_practices > 0 THEN CONCAT(pf.declining_names, ' are ', CAST(pf.declining_revenue_share_pct AS STRING),
           '% of revenue and hold ', l.declining_arr, ' of ARR at renewal risk.',
           COALESCE(CONCAT(' Act on ', l.prio_practice, ' first.'), ''),
           CASE WHEN lv.bps IS NOT NULL AND pf.standardization_is_largest_lever THEN CONCAT(' Matching ', pf.reference_practice, '''s staffing mix is worth up to +', CAST(lv.bps AS STRING), ' bps.') ELSE '' END) END AS fb_body,
    TRUE AS wants_judgment
  FROM k CROSS JOIN pf CROSS JOIN lists l CROSS JOIN r CROSS JOIN lever3 lv
),

-- ── One executive read per practice
practice_rows AS (
  SELECT 'practice_read' AS surface, p.practice AS subject,
    'body: ONE sentence, max 20 words, an executive read of this practice. Lead with the most important established fact.' AS instructions,
    CONCAT_WS('\n',
      'Established facts:',
      CONCAT('- ', p.practice, ': margin ', CAST(p.margin_pct AS STRING), '% (', CAST(p.margin_delta_bps_vs_q1 AS STRING),
             ' bps vs ', p.baseline_quarter, '), ', CAST(p.revenue_share_pct AS STRING), '% of revenue, ',
             CASE WHEN ROUND(p.arr_at_risk_usd / 1e6, 1) > 0 THEN CONCAT('ARR at renewal risk $', CAST(ROUND(p.arr_at_risk_usd / 1e6, 1) AS STRING), 'M')
                  ELSE 'no ARR at renewal risk' END,
             ', pyramid ', p.pyramid_ratio, '.'),
      CASE WHEN p.is_reference THEN '- REFERENCE practice: highest margin, above the portfolio blend.' END,
      CASE WHEN p.is_stable THEN '- STABLE vs the baseline quarter (margin change within the stability band).' END,
      CASE WHEN p.is_improving AND NOT p.is_reference THEN '- IMPROVING vs the baseline quarter.' END,
      CASE WHEN p.is_declining THEN '- DECLINING vs the baseline quarter.' END,
      CASE WHEN p.is_steepest_decline THEN '- STEEPEST decline in the book.' END,
      CASE WHEN p.is_largest_practice THEN '- LARGEST practice by revenue.' END,
      CASE WHEN p.is_repricing_overdue THEN CONCAT('- REPRICING OVERDUE: fixed-fee scope creep ', CAST(p.avg_scope_creep_pct AS STRING), '%.') END,
      CASE WHEN p.is_top_heavy THEN CONCAT('- TOP-HEAVY pyramid: senior share ', CAST(p.senior_share_pct AS STRING), '% of headcount.') END,
      CASE WHEN p.is_largest_arr_risk THEN '- LARGEST ARR-at-renewal-risk concentration.' END,
      'Do NOT claim anything not listed above.'
    ) AS evidence,
    CAST(NULL AS STRING) AS fb_headline, CAST(NULL AS STRING) AS fb_subline,
    CONCAT_WS(' ',
      CASE WHEN p.is_reference THEN 'Reference model.' END,
      CASE WHEN p.is_stable THEN 'Stable vs baseline.' END,
      CASE WHEN p.is_steepest_decline THEN 'Steepest decline.' WHEN p.is_declining THEN 'Declining vs baseline.' END,
      CASE WHEN p.is_repricing_overdue THEN 'Repricing overdue.' END,
      CASE WHEN p.is_top_heavy THEN 'Top-heavy pyramid.' END,
      CASE WHEN p.is_largest_arr_risk THEN 'Largest ARR at risk.' END) AS fb_body,
    FALSE AS wants_judgment
  FROM pr p
),

-- ── VP findings (title / short / summary)
vp_rows AS (
  SELECT 'vp_finding' AS surface, v.finding_id AS subject,
    'headline: the finding title, max 24 words, includes the headline figure. subline: compact card line, max 12 words. body: max 45 words, what is happening and why it matters commercially.' AS instructions,
    CONCAT_WS('\n',
      'Established facts:',
      CASE v.finding_id
        WHEN 'VPF-01' THEN CONCAT_WS('\n',
          CONCAT('- Fixed-fee scope creep in ', v.scope, ': delivered effort up ', CAST(v.effort_growth_pct AS STRING),
                 '% vs ', pf.baseline_quarter, ' while contract revenue moved less than ', CAST(CAST(r.scope_creep_max_revenue_change_pct AS INT) AS STRING), '%, across ', CAST(v.accounts_count AS STRING), ' accounts (', v.accounts, ').'),
          CONCAT('- Annualized margin leak $', CAST(ROUND(v.metric_usd / 1e6, 1) AS STRING), 'M.'),
          CONCAT('- ', CAST(v.renewals_within_2q AS STRING), ' of the ', CAST(v.accounts_count AS STRING), ' accounts renew within ',
                 CAST(CAST(r.renewal_risk_horizon_days AS INT) AS STRING), ' days.'),
          CONCAT('- PLANNING ESTIMATE (not measured): if repricing at renewal recovers ', CAST(CAST(100 * r.reprice_recovery_low AS INT) AS STRING), '-',
                 CAST(CAST(100 * r.reprice_recovery_high AS INT) AS STRING), '% of the leak, blended margin improves +',
                 CAST(v.impact_bps_low AS STRING), ' to +', CAST(v.impact_bps_high AS STRING), ' bps.'))
        WHEN 'VPF-02' THEN CONCAT_WS('\n',
          CONCAT('- ', CAST(CAST(v.metric_pct AS INT) AS STRING), '% of senior architects are primary on ', CAST(v.accounts_count AS STRING), ' accounts (', v.accounts, ').'),
          CONCAT('- Those accounts carry $', CAST(ROUND(v.metric_usd / 1e6, 1) AS STRING), 'M ARR.'),
          CONCAT('- ', CAST(v.named_resource_clauses AS STRING), ' of them have a named-resource clause in their contract.'))
        WHEN 'VPF-03' THEN CONCAT_WS('\n',
          CONCAT('- ', v.accounts, ' (reference practice) runs a ', v.pyramid_ratio, ' senior:mid:junior pyramid at ', CAST(v.metric_pct AS STRING), '% margin.'),
          CONCAT('- Target practices: ', SPLIT(v.scope, ' → ')[1], '.'),
          CONCAT('- Target practices are those whose margin is declining vs ', pf.baseline_quarter, '.'),
          CONCAT('- PLANNING ESTIMATE (not measured): moving the target practices to the reference staffing pyramid, assuming ',
                 CAST(CAST(100 * r.pyramid_addressable_cost_share AS INT) AS STRING), '% of delivery cost is addressable, reaches up to $',
                 CAST(ROUND(v.metric_usd / 1e6, 1) AS STRING), 'M a year (+', CAST(v.impact_bps_high AS STRING), ' bps blended margin ceiling); assumed timeline ',
                 CAST(r.standardization_timeline_months_low AS STRING), ' to ', CAST(r.standardization_timeline_months_high AS STRING), ' months.'),
          CASE WHEN pf.standardization_is_largest_lever THEN '- This is the LARGEST structural lever in the book.' END)
      END,
      'Do NOT claim:',
      '- who absorbed the extra effort, attrition rates, or any figure not listed above',
      '- that a PLANNING ESTIMATE is measured or certain (say "estimate" / "up to")',
      '- that intake design or anything other than the staffing pyramid is part of the VPF-03 estimate',
      CASE WHEN v.finding_id = 'VPF-03' AND NOT pf.standardization_is_largest_lever THEN '- that this is the largest lever' END,
      CASE WHEN v.finding_id = 'VPF-02' THEN CONCAT('- that more than ', CAST(v.named_resource_clauses AS STRING), ' of the accounts have a named-resource clause (say "', CAST(v.named_resource_clauses AS STRING), ' of ', CAST(v.accounts_count AS STRING), '")') END
    ) AS evidence,
    CASE v.finding_id
      WHEN 'VPF-01' THEN CONCAT('Fixed-fee scope creep in ', v.scope, ' is costing ~$', CAST(ROUND(v.metric_usd / 1e6, 1) AS STRING), 'M of annual margin')
      WHEN 'VPF-02' THEN CONCAT(CAST(CAST(v.metric_pct AS INT) AS STRING), '% of senior architects sit on ', CAST(v.accounts_count AS STRING), ' accounts carrying $', CAST(ROUND(v.metric_usd / 1e6, 1) AS STRING), 'M ARR')
      ELSE CONCAT('Moving ', SPLIT(v.scope, ' → ')[1], ' to ', v.accounts, CHR(39), 's ', v.pyramid_ratio, ' staffing pyramid: up to +', CAST(v.impact_bps_high AS STRING), ' bps (estimate)')
    END AS fb_headline,
    CASE v.finding_id
      WHEN 'VPF-01' THEN CONCAT('Scope creep costing ~$', CAST(ROUND(v.metric_usd / 1e6, 1) AS STRING), 'M a year')
      WHEN 'VPF-02' THEN CONCAT(CAST(CAST(v.metric_pct AS INT) AS STRING), '% of senior architects on ', CAST(v.accounts_count AS STRING), ' accounts')
      ELSE CONCAT(v.accounts, CHR(39), 's pyramid: up to +', CAST(v.impact_bps_high AS STRING), ' bps (estimate)')
    END AS fb_subline,
    CAST(NULL AS STRING) AS fb_body,
    FALSE AS wants_judgment
  FROM vf v CROSS JOIN pf CROSS JOIN r
)
SELECT * FROM exec_row
UNION ALL SELECT * FROM practices_row
UNION ALL SELECT * FROM practice_rows
UNION ALL SELECT * FROM vp_rows;

-- ─────────────────────────────────────────────────────────────────────────
-- Frozen narration (specifications/13-state-and-modes.md): a row whose exact
-- model input (instructions + evidence) is already in narrative_cache reuses the
-- frozen text and makes NO model call. Only cache misses call ai_query.
-- narrative_cache lives outside the pipeline; pipeline/freeze_narratives.sql
-- records new text after each run.
CREATE OR REFRESH MATERIALIZED VIEW gold_insights AS
WITH keyed AS (
  SELECT f.*, sha2(concat_ws('\n', f.instructions, f.evidence), 256) AS evidence_hash
  FROM gold_insight_facts f
),
cache AS (SELECT * FROM ${cache_table}),
hit AS (
  SELECT k.surface, k.subject, c.headline, c.subline, c.body, c.ai_judgment,
    'cache' AS text_source, CAST(array() AS ARRAY<STRING>) AS rejected_numbers,
    k.evidence, k.instructions, k.fb_headline, k.fb_subline, k.fb_body
  FROM keyed k JOIN cache c
    ON c.kind = k.surface AND c.subject = k.subject AND c.evidence_hash = k.evidence_hash
),
miss AS (
  SELECT k.* FROM keyed k LEFT ANTI JOIN cache c
    ON c.kind = k.surface AND c.subject = k.subject AND c.evidence_hash = k.evidence_hash
),
gen AS (
  SELECT f.*,
    ai_query(
      'databricks-claude-sonnet-4-5',
      CONCAT(
        'You write executive copy for a managed-services Delivery VP portfolio app. ',
        'Use ONLY the established facts below. Never assert anything listed under "Do NOT claim". ',
        'Quote figures EXACTLY as written in the facts (same digits and rounding); do not compute new numbers, ',
        'percentages or differences. Do not state causation (driven by, due to, because, caused by) between facts unless a fact states it; list co-occurring facts side by side instead. Do not add consequences, obligations or next steps that are not in the facts; when a fact applies to only some items (e.g. 2 of 3 accounts) keep that qualifier. Plain business English; no hype, no preamble, no quotes, no trailing period on headline/subline. ',
        'Return JSON {"copy": {headline, subline, body, ai_judgment}}. Use an empty string for any key the instructions do not ask for. ',
        'ai_judgment is your own reasoned judgment (the UI labels it as AI) and must still use only listed figures.',
        '\nInstructions: ', f.instructions,
        '\n\n', f.evidence
      ),
      responseFormat => 'STRUCT<copy: STRUCT<headline: STRING, subline: STRING, body: STRING, ai_judgment: STRING>>',
      failOnError => false,
      modelParameters => named_struct('temperature', CAST(0.2 AS DOUBLE), 'max_tokens', 400)
    ) AS resp
  FROM miss f
),
parsed AS (
  SELECT g.*,
    from_json(g.resp.result, 'copy STRUCT<headline: STRING, subline: STRING, body: STRING, ai_judgment: STRING>, headline STRING, subline STRING, body STRING, ai_judgment STRING') AS jr,
    -- every number the evidence contains (thousands separators stripped)
    regexp_extract_all(REPLACE(g.evidence, ',', ''), '[0-9]+(\\.[0-9]+)?', 0) AS ev_nums
  FROM gen g
),
checked AS (
  SELECT p.*,
    -- model may return {copy:{...}} or the flat object; keep only fields this surface asks for
    CASE WHEN surface <> 'practice_read' THEN NULLIF(TRIM(COALESCE(jr.copy.headline, jr.headline)), '') END AS ai_headline,
    CASE WHEN surface <> 'practice_read' THEN NULLIF(TRIM(COALESCE(jr.copy.subline, jr.subline)), '') END AS ai_subline,
    CASE WHEN surface <> 'exec_briefing' THEN NULLIF(TRIM(COALESCE(jr.copy.body, jr.body)), '') END AS ai_body,
    CASE WHEN wants_judgment THEN NULLIF(TRIM(COALESCE(jr.copy.ai_judgment, jr.ai_judgment)), '') END AS ai_judgment_txt,
    COALESCE(jr.copy.headline, jr.headline, jr.copy.body, jr.body) IS NOT NULL AS parsed_ok
  FROM parsed p
),
guard AS (
  SELECT c.*,
    array_except(regexp_extract_all(REPLACE(COALESCE(ai_headline, ''), ',', ''), '[0-9]+(\\.[0-9]+)?', 0), ev_nums) AS bad_h,
    array_except(regexp_extract_all(REPLACE(COALESCE(ai_subline, ''), ',', ''), '[0-9]+(\\.[0-9]+)?', 0), ev_nums) AS bad_s,
    array_except(regexp_extract_all(REPLACE(COALESCE(ai_body, ''), ',', ''), '[0-9]+(\\.[0-9]+)?', 0), ev_nums) AS bad_b,
    array_except(regexp_extract_all(REPLACE(COALESCE(ai_judgment_txt, ''), ',', ''), '[0-9]+(\\.[0-9]+)?', 0), ev_nums) AS bad_j
  FROM checked c
),
fresh AS (
SELECT surface, subject,
  CASE WHEN ai_headline IS NOT NULL AND size(bad_h) = 0 THEN ai_headline ELSE fb_headline END AS headline,
  CASE WHEN ai_subline  IS NOT NULL AND size(bad_s) = 0 THEN ai_subline  ELSE fb_subline  END AS subline,
  CASE WHEN ai_body     IS NOT NULL AND size(bad_b) = 0 THEN ai_body     ELSE fb_body     END AS body,
  CASE WHEN wants_judgment AND ai_judgment_txt IS NOT NULL AND size(bad_j) = 0 THEN ai_judgment_txt END AS ai_judgment,
  -- provenance
  CASE WHEN resp.errorMessage IS NOT NULL OR NOT parsed_ok THEN 'fallback'
       WHEN size(bad_h) + size(bad_s) + size(bad_b) > 0 THEN 'partial_fallback'
       ELSE 'ai' END AS text_source,
  array_distinct(concat(bad_h, bad_s, bad_b, bad_j)) AS rejected_numbers,
  evidence, instructions,
  fb_headline, fb_subline, fb_body
FROM guard
)
SELECT u.*, m.as_of_ts AS generated_at  -- scan clock, not wall clock (deterministic)
FROM (SELECT * FROM hit UNION ALL SELECT * FROM fresh) u
CROSS JOIN (SELECT as_of_ts FROM silver_scan_metadata) m;
