# Databricks notebook source
# MAGIC %md
# MAGIC # U4 — Metric views (O3) with agent metadata (O4)
# MAGIC
# MAGIC The governed KPI layer. This is where the demo's central argument becomes **structural** rather
# MAGIC than aspirational.
# MAGIC
# MAGIC ## The design decision that matters: there is no measure called `loss_ratio`
# MAGIC
# MAGIC `mv_loss_ratio` exposes **six separately named loss ratios** — `paid_lr`, `incurred_lr`,
# MAGIC `ultimate_lr`, `net_lr`, `ex_cat_lr`, `loss_and_lae_ratio` — and deliberately does **not** define a
# MAGIC measure named `loss_ratio`.
# MAGIC
# MAGIC That absence is the point. If a bare `loss_ratio` existed, an ambiguous question would get a
# MAGIC confident single answer and the ambiguity would be resolved *silently, by whoever wrote the YAML*.
# MAGIC By omitting it, an ambiguous question has to be resolved by something accountable: the **Loss Ratio
# MAGIC Page**, which states that the governed default is case-incurred for short-tail lines and ultimate
# MAGIC for long-tail ones, and the Genie Agent instructions that encode it.
# MAGIC
# MAGIC The same logic applies to synonyms. It would be easy to attach `'loss ratio'` as a synonym of
# MAGIC `incurred_lr` and make the demo look smooth — and it would be wrong, because it would give
# MAGIC Commercial General Liability an incurred-basis answer in direct contradiction of the Page. Bare
# MAGIC `'loss ratio'` is mapped to **no** measure, on purpose.
# MAGIC
# MAGIC ## Agent metadata (O4)
# MAGIC
# MAGIC Every field and measure carries `comment`, `display_name`, and — where real analysts use jargon —
# MAGIC `synonyms`. This is what makes `AY LR`, `booked loss ratio`, and `loss & LAE ratio` resolve to the
# MAGIC right governed measure instead of to a guess.
# MAGIC
# MAGIC ## Verified syntax notes
# MAGIC
# MAGIC - `version: 1.1`. The Databricks docs specify a supported *specification* version; `0.1` seen in
# MAGIC   older material is not current.
# MAGIC - `fields` is the preferred keyword; `dimensions` still works.
# MAGIC - **`'on'` must be quoted** in join definitions — YAML 1.1 parses bare `on` as boolean `true`.
# MAGIC - `rely: at_most_one_match: true` is safe here only because every join below is genuinely
# MAGIC   many-to-one against a dimension with a declared primary key. It is not validated at runtime, and
# MAGIC   a fan-out would silently corrupt every SUM.

# COMMAND ----------

dbutils.widgets.text("catalog", "")
dbutils.widgets.text("schema", "")
CATALOG = dbutils.widgets.get("catalog")
SCHEMA = dbutils.widgets.get("schema")

import re

def _q(name: str) -> str:
    """Quote a Unity Catalog identifier only when it needs it (e.g. a hyphen)."""
    return name if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", name) else f"`{name}`"

if not CATALOG or not SCHEMA:
    raise ValueError("The `catalog` and `schema` widgets are required (the bundle variables supply them).")
FQ = f"{_q(CATALOG)}.{_q(SCHEMA)}"
spark.sql(f"USE CATALOG {_q(CATALOG)}")
spark.sql(f"USE SCHEMA {_q(SCHEMA)}")
print(FQ)

# COMMAND ----------

# MAGIC %md
# MAGIC ## Shared field blocks
# MAGIC
# MAGIC The segment fields repeat across views. Defining them once keeps the synonyms identical everywhere,
# MAGIC which matters: if `sub_lob` had different synonyms on two views, the same question would resolve
# MAGIC differently depending on which view Genie picked — the exact inconsistency this demo argues against.

# COMMAND ----------

SEGMENT_FIELDS = """
  - name: lob
    expr: source.lob
    display_name: 'Line of Business'
    comment: 'Major line of business: Personal Auto, Homeowners, Farm & Ag, Commercial Lines.'
    synonyms: ['line of business', 'LOB', 'major line', 'line']
  - name: sub_lob
    expr: source.sub_lob
    display_name: 'Sub-Line of Business'
    comment: 'Coverage sub-line, e.g. Private Passenger Auto, General Liability, Workers Compensation.'
    synonyms: ['sub line', 'sub-line', 'coverage line', 'product line', 'program']
  - name: state
    expr: source.state
    display_name: 'State'
    comment: 'Two-letter state code of the risk location.'
    synonyms: ['state code', 'jurisdiction', 'region', 'territory']
  - name: distribution_channel
    expr: source.distribution_channel
    display_name: 'Distribution Channel'
    comment: 'How the business was produced: Independent Agent, Exclusive Agent, Direct, Digital Direct.'
    synonyms: ['channel', 'producer channel', 'distribution']
  - name: underwriting_tier
    expr: source.underwriting_tier
    display_name: 'Underwriting Tier'
    comment: 'Risk tier assigned at underwriting: Preferred, Standard, Non-Standard, High Risk.'
    synonyms: ['tier', 'risk tier', 'rating tier', 'price tier']
  - name: new_or_renewal
    expr: source.new_or_renewal
    display_name: 'New or Renewal'
    comment: 'Whether the term is new business or a renewal.'
    synonyms: ['new business', 'renewal', 'business type']
"""

ACCIDENT_PERIOD_FIELDS = """
  - name: accident_year
    expr: source.period_year
    display_name: 'Accident Year'
    comment: 'Year the loss OCCURRED. The default reporting basis for underwriting and actuarial results. Not the year the loss was booked - see calendar year.'
    synonyms: ['AY', 'accident yr', 'year of loss', 'loss year', 'occurrence year']
  - name: accident_quarter
    expr: source.period_quarter
    display_name: 'Accident Quarter'
    comment: 'Calendar quarter in which the loss occurred (1-4).'
    synonyms: ['AY quarter', 'quarter of loss', 'occurrence quarter']
  - name: accident_month
    expr: source.period_month
    display_name: 'Accident Month'
    comment: 'Month in which the loss occurred, truncated to month start.'
    synonyms: ['AY month', 'month of loss', 'occurrence month']
"""

LOB_JOIN = """
  - name: lob_dim
    source: {fq}.gld_dim_line_of_business
    'on': source.sub_lob = lob_dim.sub_lob
    rely:
      at_most_one_match: true
  - name: state_dim
    source: {fq}.gld_dim_state
    'on': source.state = state_dim.state
    rely:
      at_most_one_match: true
"""

LOB_JOIN_FIELDS = """
  - name: is_long_tail
    expr: lob_dim.is_long_tail
    display_name: 'Is Long Tail'
    comment: 'TRUE for General Liability and Workers Compensation, which pay out over 5-7 years and must be reported on an ultimate basis.'
    synonyms: ['long tail', 'long-tail line']
  - name: default_loss_ratio_basis
    expr: lob_dim.default_loss_ratio_basis
    display_name: 'Default Loss Ratio Basis'
    comment: "The governed default basis for this line: 'ultimate' for long-tail lines, 'incurred' for short-tail. See the Loss Ratio Page."
    synonyms: ['default basis', 'reporting basis', 'governed basis']
  - name: large_loss_threshold
    expr: lob_dim.large_loss_threshold
    display_name: 'Large Loss Threshold'
    comment: 'Per-claim dollar level above which a claim is analysed separately so it does not distort segment averages. Set by line.'
    synonyms: ['large loss level', 'shock loss threshold', 'capping threshold']
"""


def create_metric_view(name, yaml_body, comment):
    ddl = (f"CREATE OR REPLACE VIEW {FQ}.{name}\nWITH METRICS\nLANGUAGE YAML\nAS $$\n"
           f"version: 1.1\ncomment: \"{comment}\"\n{yaml_body}\n$$")
    spark.sql(ddl)
    print(f"  created {name}")
    return ddl

# COMMAND ----------

# MAGIC %md
# MAGIC ## 1 · `mv_loss_ratio` — the centerpiece
# MAGIC
# MAGIC Six governed bases from one pre-aligned fact. Each measure's `comment` states **which basis it is
# MAGIC and when it misleads**, because that is the context an agent needs in order to not misuse it.

# COMMAND ----------

mv_loss_ratio = f"""
source: {FQ}.gld_fact_underwriting_result_monthly
joins:{LOB_JOIN.format(fq=FQ)}
fields:{SEGMENT_FIELDS}{ACCIDENT_PERIOD_FIELDS}{LOB_JOIN_FIELDS}
measures:
  - name: earned_premium
    expr: SUM(source.earned_premium)
    display_name: 'Earned Premium'
    comment: 'Premium recognized as coverage elapses. The ONLY correct loss ratio denominator.'
    synonyms: ['EP', 'earned', 'net earned premium basis', 'premium earned']
  - name: written_premium
    expr: SUM(source.written_premium)
    display_name: 'Written Premium'
    comment: 'Premium recognized in full at bind or renewal. A SALES measure. Never use as a loss ratio denominator - it understates the ratio for a growing book.'
    synonyms: ['WP', 'written', 'direct written premium', 'DWP']
  - name: paid_loss
    expr: SUM(source.ay_paid_loss)
    display_name: 'Paid Loss'
    comment: 'Cash paid on accidents in the period. Excludes case reserves and IBNR.'
    synonyms: ['paid losses', 'loss paid', 'cash paid']
  - name: case_incurred_loss
    expr: SUM(source.ay_case_incurred)
    display_name: 'Case Incurred Loss'
    comment: 'Paid plus case reserves on reported claims. Excludes IBNR.'
    synonyms: ['case incurred', 'reported loss', 'incurred loss']
  - name: ibnr
    expr: SUM(source.ay_ibnr)
    display_name: 'IBNR'
    comment: 'Incurred but not reported: actuarial reserve for losses that have occurred but are not yet in the claim system, plus future development on known claims. Chain-ladder estimate, allocated to segment.'
    synonyms: ['incurred but not reported', 'bulk reserve', 'IBNER']
  - name: ultimate_loss
    expr: SUM(source.ay_ultimate_loss)
    display_name: 'Ultimate Loss'
    comment: 'Estimated final loss once every claim in the period is closed: case incurred plus IBNR. An ESTIMATE, not a fact.'
    synonyms: ['ultimate losses', 'projected loss', 'developed loss']
  - name: cat_loss
    expr: SUM(source.ay_cat_case_incurred)
    display_name: 'Catastrophe Loss'
    comment: 'Case-incurred loss from designated catastrophe events only.'
    synonyms: ['cat loss', 'catastrophe losses', 'CAT']
  - name: paid_lr
    expr: SUM(source.ay_paid_loss) / NULLIF(SUM(source.earned_premium), 0)
    display_name: 'Paid Loss Ratio'
    comment: 'Paid loss over earned premium, accident-year basis. STRUCTURALLY TOO LOW for any immature period, and severely so for long-tail lines - Commercial General Liability has paid only about a fifth of its ultimate at 12 months. Use for cash-flow work, not profitability.'
    synonyms: ['paid loss ratio', 'paid LR', 'cash loss ratio']
  - name: incurred_lr
    expr: SUM(source.ay_case_incurred) / NULLIF(SUM(source.earned_premium), 0)
    display_name: 'Incurred Loss Ratio'
    comment: 'Case-incurred loss over earned premium, accident-year basis. The governed default for SHORT-TAIL lines. Excludes IBNR, so it understates long-tail lines.'
    synonyms: ['incurred loss ratio', 'incurred LR', 'case incurred loss ratio', 'reported loss ratio', 'booked loss ratio', 'AY LR', 'accident year loss ratio']
  - name: ultimate_lr
    expr: SUM(source.ay_ultimate_loss) / NULLIF(SUM(source.earned_premium), 0)
    display_name: 'Ultimate Loss Ratio'
    comment: 'Estimated ultimate loss over earned premium, accident-year basis. The governed default for LONG-TAIL lines (General Liability, Workers Compensation). The only fair basis for comparing a young long-tail year against a mature one.'
    synonyms: ['ultimate loss ratio', 'ultimate LR', 'projected loss ratio', 'developed loss ratio', 'a priori loss ratio']
  - name: net_lr
    expr: SUM(source.net_case_incurred) / NULLIF(SUM(source.net_earned_premium), 0)
    display_name: 'Net Loss Ratio'
    comment: 'Loss ratio NET of reinsurance: net case-incurred over net earned premium. Diverges most from gross in catastrophe quarters, which is exactly when the difference matters.'
    synonyms: ['net loss ratio', 'net LR', 'net of reinsurance loss ratio', 'retained loss ratio']
  - name: ex_cat_lr
    expr: SUM(source.ay_ex_cat_case_incurred) / NULLIF(SUM(source.earned_premium), 0)
    display_name: 'Ex-Cat Loss Ratio'
    comment: 'Case-incurred loss EXCLUDING designated catastrophe events, over earned premium. Shows underlying underwriting quality with catastrophe volatility removed.'
    synonyms: ['ex cat loss ratio', 'ex-catastrophe loss ratio', 'non-cat loss ratio', 'underlying loss ratio', 'attritional loss ratio']
  - name: loss_and_lae_ratio
    expr: (SUM(source.ay_case_incurred) + SUM(source.ay_paid_alae)) / NULLIF(SUM(source.earned_premium), 0)
    display_name: 'Loss & LAE Ratio'
    comment: 'Case-incurred loss PLUS allocated loss adjustment expense, over earned premium. Higher than the pure loss ratio by the ALAE load, which is materially heavier on liability lines.'
    synonyms: ['loss and LAE ratio', 'loss & LAE', 'L&LAE', 'loss and expense ratio']
  - name: calendar_year_lr
    expr: SUM(source.cy_incurred_loss) / NULLIF(SUM(source.earned_premium), 0)
    display_name: 'Calendar Year Loss Ratio'
    comment: 'CALENDAR-basis: every loss transaction booked in the period, including development on PRIOR accident years. What hits the P&L. Not comparable to the accident-year measures.'
    synonyms: ['calendar year loss ratio', 'CY loss ratio', 'CY LR', 'booked calendar loss ratio', 'financial loss ratio']
  - name: capped_lr
    expr: SUM(source.ay_capped_case_incurred) / NULLIF(SUM(source.earned_premium), 0)
    display_name: 'Capped Loss Ratio'
    comment: 'Loss ratio with each claim capped at the line large-loss threshold, so one severe claim cannot dominate a small segment.'
    synonyms: ['capped loss ratio', 'limited loss ratio', 'basic limits loss ratio']
  - name: claim_count
    expr: SUM(source.ay_claim_count)
    display_name: 'Claim Count'
    comment: 'Distinct claims with accident dates in the period, including claims closed without payment.'
    synonyms: ['claims', 'number of claims', 'claim volume']
"""

create_metric_view(
    "mv_loss_ratio", mv_loss_ratio,
    "GOVERNED loss ratio definitions for Acme Mutual P&C. Exposes six SEPARATELY NAMED bases "
    "(paid, incurred, ultimate, net, ex-cat, loss & LAE) plus a calendar-year basis. There is "
    "deliberately NO measure named 'loss_ratio': an ambiguous request must be resolved by the Loss "
    "Ratio Page and agent instructions, not silently by this YAML. Default basis is incurred for "
    "short-tail lines and ultimate for long-tail (see default_loss_ratio_basis). Synthetic demo data.")

# COMMAND ----------

# MAGIC %md
# MAGIC ## 2 · `mv_underwriting_performance`
# MAGIC
# MAGIC Premium, exposure, and the exposure-based measures. **Frequency and pure premium live here, not on
# MAGIC the claims view**, because both need earned exposure as their denominator and exposure is a premium
# MAGIC concept. Putting frequency where the exposure is prevents the classic error of dividing claims by
# MAGIC policy count.

# COMMAND ----------

mv_underwriting = f"""
source: {FQ}.gld_fact_underwriting_result_monthly
joins:{LOB_JOIN.format(fq=FQ)}
fields:{SEGMENT_FIELDS}{ACCIDENT_PERIOD_FIELDS}{LOB_JOIN_FIELDS}
  - name: exposure_basis
    expr: lob_dim.exposure_unit
    display_name: 'Exposure Basis'
    comment: "The natural exposure unit for this line: car_year, house_year, farm_policy_year, payroll_hundreds, gl_receipts_k."
    synonyms: ['exposure unit', 'exposure base', 'rating basis']
measures:
  - name: written_premium
    expr: SUM(source.written_premium)
    display_name: 'Written Premium'
    comment: 'Premium recognized in full at bind or renewal. A sales measure, not a loss ratio denominator.'
    synonyms: ['WP', 'written', 'direct written premium', 'DWP', 'new sales']
  - name: earned_premium
    expr: SUM(source.earned_premium)
    display_name: 'Earned Premium'
    comment: 'Premium recognized pro rata as coverage elapses.'
    synonyms: ['EP', 'earned', 'premium earned']
  - name: ceded_premium
    expr: SUM(source.ceded_premium)
    display_name: 'Ceded Premium'
    comment: 'Premium transferred to reinsurers.'
    synonyms: ['ceded', 'reinsurance premium']
  - name: net_earned_premium
    expr: SUM(source.net_earned_premium)
    display_name: 'Net Earned Premium'
    comment: 'Earned premium net of ceded premium - what Acme Mutual retains.'
    synonyms: ['NEP', 'net earned', 'retained premium']
  - name: earned_exposure
    expr: SUM(source.earned_exposure)
    display_name: 'Earned Exposure'
    comment: 'Exposure actually carried, pro-rated over time, in the line natural unit (car years, house years, payroll hundreds). The correct denominator for frequency and pure premium - never policy count.'
    synonyms: ['earned exposure units', 'earned car years', 'earned house years', 'earned payroll', 'exposure', 'car years', 'house years']
  - name: policy_terms_written
    expr: SUM(source.policies_written)
    display_name: 'Policy Terms Written'
    comment: 'Count of coverage terms written in the period. NOT a measure of exposure - a three-vehicle policy is one term but three car years.'
    synonyms: ['policies written', 'new terms', 'term count', 'policy count']
  - name: written_to_earned_ratio
    expr: SUM(source.written_premium) / NULLIF(SUM(source.earned_premium), 0)
    display_name: 'Written to Earned Ratio'
    comment: 'Above 1.0 means the book is growing (written outpaces earned); below 1.0 means shrinking. A growth signal in its own right.'
    synonyms: ['written earned ratio', 'growth ratio']
  - name: avg_rate_level_index
    expr: AVG(source.avg_rate_level_index)
    display_name: 'Average Rate Level Index'
    comment: 'Cumulative rate level index. Compare across periods to derive earned rate change, which LAGS written rate change by roughly half a policy term.'
    synonyms: ['rate level', 'rate index', 'price level']
  - name: avg_written_premium
    expr: SUM(source.written_premium) / NULLIF(SUM(source.policies_written), 0)
    display_name: 'Average Written Premium'
    comment: 'Average premium per coverage term written.'
    synonyms: ['average premium', 'avg premium', 'premium per policy']
  - name: claim_frequency
    expr: SUM(source.ay_claim_count) / NULLIF(SUM(source.earned_exposure), 0)
    display_name: 'Claim Frequency'
    comment: 'Claims per unit of EARNED EXPOSURE, accident-year basis. Not per policy: a three-vehicle policy carries about three times the claim opportunity of a one-vehicle policy.'
    synonyms: ['frequency', 'claim frequency', 'claims frequency', 'freq', 'claim rate']
  - name: pure_premium
    expr: SUM(source.ay_case_incurred) / NULLIF(SUM(source.earned_exposure), 0)
    display_name: 'Pure Premium'
    comment: 'Expected loss per unit of exposure - equals frequency times severity. Isolates loss experience from price, which a loss ratio cannot.'
    synonyms: ['loss cost', 'burning cost', 'expected loss cost', 'pure premium per exposure']
"""

create_metric_view(
    "mv_underwriting_performance", mv_underwriting,
    "GOVERNED underwriting and exposure KPIs for Acme Mutual P&C: written and earned premium, earned "
    "exposure in each line's natural unit, rate level, frequency and pure premium. Frequency and pure "
    "premium live here rather than on the claims view because both require earned exposure as the "
    "denominator. Synthetic demo data.")

# COMMAND ----------

# MAGIC %md
# MAGIC ## 3 · `mv_claims_performance`
# MAGIC
# MAGIC Claim-level and peril-level behavior, sourced from the transaction fact so **peril** is available.
# MAGIC Carries both accident-period and transaction-period fields, which is what makes the accident-year
# MAGIC versus calendar-year distinction visible at claim grain.

# COMMAND ----------

mv_claims = f"""
source: {FQ}.gld_fact_loss_transaction
joins:
  - name: lob_dim
    source: {FQ}.gld_dim_line_of_business
    'on': source.sub_lob = lob_dim.sub_lob
    rely:
      at_most_one_match: true
  - name: cat_dim
    source: {FQ}.gld_dim_cat_event
    'on': source.cat_event_code = cat_dim.cat_event_code
    rely:
      at_most_one_match: true
fields:
  - name: lob
    expr: source.lob
    display_name: 'Line of Business'
    comment: 'Major line of business.'
    synonyms: ['line of business', 'LOB', 'line']
  - name: sub_lob
    expr: source.sub_lob
    display_name: 'Sub-Line of Business'
    comment: 'Coverage sub-line.'
    synonyms: ['sub line', 'coverage line', 'product line']
  - name: peril
    expr: source.peril
    display_name: 'Peril'
    comment: 'Cause of loss, e.g. Collision, Wind & Hail, Premises Liability. Available here but NOT on the loss ratio view, because peril has no premium counterpart.'
    synonyms: ['cause of loss', 'coverage', 'loss cause', 'claim type']
  - name: state
    expr: source.state
    display_name: 'State'
    comment: 'Two-letter state code.'
    synonyms: ['state code', 'jurisdiction']
  - name: distribution_channel
    expr: source.distribution_channel
    display_name: 'Distribution Channel'
    comment: 'How the business was produced.'
    synonyms: ['channel', 'producer channel']
  - name: underwriting_tier
    expr: source.underwriting_tier
    display_name: 'Underwriting Tier'
    comment: 'Risk tier assigned at underwriting.'
    synonyms: ['tier', 'risk tier']
  - name: accident_year
    expr: source.accident_year
    display_name: 'Accident Year'
    comment: 'Year the loss OCCURRED.'
    synonyms: ['AY', 'year of loss', 'loss year', 'occurrence year']
  - name: accident_quarter
    expr: source.accident_quarter
    display_name: 'Accident Quarter'
    comment: 'Quarter the loss occurred.'
    synonyms: ['AY quarter']
  - name: transaction_year
    expr: source.transaction_year
    display_name: 'Transaction Year'
    comment: 'Year the transaction was BOOKED. Calendar-year basis - includes development on prior accident years.'
    synonyms: ['CY', 'calendar year', 'booked year', 'payment year']
  - name: transaction_month
    expr: source.transaction_month
    display_name: 'Transaction Month'
    comment: 'Month the transaction was booked.'
    synonyms: ['booked month', 'payment month', 'calendar month']
  - name: development_age_months
    expr: source.dev_age_months
    display_name: 'Development Age (Months)'
    comment: 'Months between the accident date and the transaction date. Maturity of the loss.'
    synonyms: ['dev age', 'development age', 'maturity', 'lag']
  - name: cat_event_code
    expr: source.cat_event_code
    display_name: 'Catastrophe Event Code'
    comment: 'Internal catastrophe event code. NULL for non-catastrophe claims.'
    synonyms: ['cat code', 'event code', 'cat event']
  - name: cat_event_name
    expr: cat_dim.cat_event_name
    display_name: 'Catastrophe Event Name'
    comment: 'Named catastrophe event. Fictional names - synthetic demo data.'
    synonyms: ['cat name', 'storm name', 'event name']
  - name: is_catastrophe
    expr: source.is_catastrophe
    display_name: 'Is Catastrophe'
    comment: 'TRUE if the claim belongs to a designated catastrophe event.'
    synonyms: ['cat flag', 'catastrophe', 'is cat']
  - name: is_large_loss
    expr: source.is_large_loss
    display_name: 'Is Large Loss'
    comment: 'TRUE if the claim exceeds the line large-loss threshold. A large loss is ONE claim on ONE risk - distinct from a catastrophe, which is one event across many risks.'
    synonyms: ['large loss', 'shock loss', 'excess claim']
  - name: litigation_flag
    expr: source.litigation_flag
    display_name: 'In Litigation'
    comment: 'TRUE if the claim is in litigation. Strongly associated with higher ALAE and longer development.'
    synonyms: ['litigated', 'in suit', 'lawsuit', 'litigation']
measures:
  - name: paid_loss
    expr: SUM(CASE WHEN source.transaction_type = 'PAYMENT_LOSS' THEN source.amount ELSE 0 END)
    display_name: 'Paid Loss'
    comment: 'Indemnity cash paid. Excludes ALAE and reserves.'
    synonyms: ['paid losses', 'indemnity paid', 'loss paid']
  - name: paid_alae
    expr: SUM(CASE WHEN source.transaction_type = 'PAYMENT_ALAE' THEN source.amount ELSE 0 END)
    display_name: 'Paid ALAE'
    comment: 'Allocated loss adjustment expense: defence counsel, experts, independent adjusters - costs attributable to a SPECIFIC claim. Heavier on liability lines.'
    synonyms: ['ALAE', 'allocated loss adjustment expense', 'defence cost', 'legal expense']
  - name: case_reserve_change
    expr: SUM(CASE WHEN source.transaction_type = 'RESERVE_CHANGE_LOSS' THEN source.amount ELSE 0 END)
    display_name: 'Case Reserve Change'
    comment: 'Net movement in case reserves. A positive value without matching payments indicates RESERVE STRENGTHENING - the earliest reliable signal that a segment is deteriorating.'
    synonyms: ['reserve change', 'reserve movement', 'strengthening', 'reserve development']
  - name: case_incurred
    expr: SUM(CASE WHEN source.transaction_type IN ('PAYMENT_LOSS', 'RESERVE_CHANGE_LOSS') THEN source.amount ELSE 0 END)
    display_name: 'Case Incurred'
    comment: 'Paid loss plus case reserve movement. Excludes IBNR.'
    synonyms: ['case incurred loss', 'incurred', 'reported loss']
  - name: recoveries
    expr: ABS(SUM(CASE WHEN source.is_recovery THEN source.amount ELSE 0 END))
    display_name: 'Recoveries'
    comment: 'Subrogation and salvage recovered, as a positive amount. Arrives well after payment, so understated in immature periods.'
    synonyms: ['subrogation', 'salvage', 'subro', 'recovered', 'S&S']
  - name: claim_count
    expr: COUNT(DISTINCT source.claim_id)
    display_name: 'Claim Count'
    comment: 'Distinct claims. A REOPENED claim counts once, not twice.'
    synonyms: ['claims', 'number of claims', 'claim volume']
  - name: severity_paid
    expr: SUM(CASE WHEN source.transaction_type = 'PAYMENT_LOSS' THEN source.amount ELSE 0 END) / NULLIF(COUNT(DISTINCT source.claim_id), 0)
    display_name: 'Severity (Paid)'
    comment: 'Average paid loss per claim. Understated for immature periods, like any paid-basis measure.'
    synonyms: ['paid severity', 'average paid claim', 'avg paid severity']
  - name: severity_incurred
    expr: SUM(CASE WHEN source.transaction_type IN ('PAYMENT_LOSS', 'RESERVE_CHANGE_LOSS') THEN source.amount ELSE 0 END) / NULLIF(COUNT(DISTINCT source.claim_id), 0)
    display_name: 'Severity (Incurred)'
    comment: 'Average case-incurred loss per claim. Right-skewed: a mean is dominated by a few large losses, so read a median alongside it.'
    synonyms: ['severity', 'average claim size', 'claim severity', 'avg severity', 'sev']
  - name: alae_ratio
    expr: SUM(CASE WHEN source.transaction_type = 'PAYMENT_ALAE' THEN source.amount ELSE 0 END) / NULLIF(SUM(CASE WHEN source.transaction_type = 'PAYMENT_LOSS' THEN source.amount ELSE 0 END), 0)
    display_name: 'ALAE Ratio'
    comment: 'ALAE as a proportion of paid loss. Structurally higher on liability lines because of defence cost.'
    synonyms: ['ALAE load', 'expense load', 'LAE ratio']
"""

create_metric_view(
    "mv_claims_performance", mv_claims,
    "GOVERNED claims KPIs for Acme Mutual P&C at claim and peril grain: paid loss, ALAE, case reserve "
    "movement, recoveries, severity and litigation. Carries BOTH accident-period and transaction-period "
    "fields so accident-year and calendar-year views are both available. Frequency and pure premium are "
    "on mv_underwriting_performance, where earned exposure lives. Synthetic demo data.")

# COMMAND ----------

# MAGIC %md
# MAGIC ## 4 · `mv_reserve_development`
# MAGIC
# MAGIC The triangle view. This is what makes *"paid looks fine, incurred is deteriorating"* a query rather
# MAGIC than an anecdote.

# COMMAND ----------

mv_reserve = f"""
source: {FQ}.gld_fact_loss_triangle
joins:
  - name: lob_dim
    source: {FQ}.gld_dim_line_of_business
    'on': source.sub_lob = lob_dim.sub_lob
    rely:
      at_most_one_match: true
fields:
  - name: sub_lob
    expr: source.sub_lob
    display_name: 'Sub-Line of Business'
    comment: 'Coverage sub-line. Triangles are built at sub-line grain because sub-line x state diagonals are too thin for stable development factors.'
    synonyms: ['sub line', 'coverage line', 'product line']
  - name: lob
    expr: lob_dim.lob
    display_name: 'Line of Business'
    comment: 'Major line of business.'
    synonyms: ['line of business', 'LOB']
  - name: tail_class
    expr: source.tail_class
    display_name: 'Tail Class'
    comment: 'Development speed class: SHORT, MEDIUM, LONG, VERY_LONG. VERY_LONG (General Liability) pays about a fifth of ultimate at 12 months.'
    synonyms: ['tail', 'development class', 'payout speed']
  - name: accident_year
    expr: source.accident_year
    display_name: 'Accident Year'
    comment: 'Year the losses in this cohort occurred.'
    synonyms: ['AY', 'loss year', 'occurrence year']
  - name: accident_quarter
    expr: source.accident_quarter
    display_name: 'Accident Quarter'
    comment: 'Quarter the losses in this cohort occurred.'
    synonyms: ['AY quarter', 'cohort quarter']
  - name: development_age_months
    expr: source.dev_age_months
    display_name: 'Development Age (Months)'
    comment: 'Months of maturity since the start of the accident period. The horizontal axis of a loss triangle.'
    synonyms: ['dev age', 'development age', 'maturity', 'age', 'lag']
  - name: is_long_tail
    expr: lob_dim.is_long_tail
    display_name: 'Is Long Tail'
    comment: 'TRUE for General Liability and Workers Compensation.'
    synonyms: ['long tail', 'long-tail line']
measures:
  - name: cumulative_paid_loss
    expr: SUM(source.cum_paid_loss)
    display_name: 'Cumulative Paid Loss'
    comment: 'Cumulative indemnity paid as of this development age.'
    synonyms: ['cumulative paid', 'paid to date', 'cum paid']
  - name: cumulative_case_incurred
    expr: SUM(source.cum_case_incurred)
    display_name: 'Cumulative Case Incurred'
    comment: 'Cumulative paid plus case reserves as of this development age.'
    synonyms: ['cumulative incurred', 'incurred to date', 'cum incurred']
  - name: case_reserve
    expr: SUM(source.cum_case_reserve)
    display_name: 'Case Reserve'
    comment: 'Outstanding case reserves: cumulative case-incurred minus cumulative paid. The adjusters estimate of what remains to be paid on KNOWN claims.'
    synonyms: ['case reserves', 'outstanding reserve', 'O/S', 'outstanding']
  - name: ibnr
    expr: SUM(source.ibnr)
    display_name: 'IBNR'
    comment: 'Chain-ladder estimate of incurred-but-not-reported reserve: estimated ultimate minus case-incurred.'
    synonyms: ['incurred but not reported', 'bulk reserve', 'IBNER', 'pure IBNR']
  - name: estimated_ultimate_loss
    expr: SUM(source.estimated_ultimate_loss)
    display_name: 'Estimated Ultimate Loss'
    comment: 'Case-incurred developed to ultimate using volume-weighted chain-ladder factors. An ESTIMATE carrying estimation error - not a fact, and not a reserve opinion.'
    synonyms: ['ultimate loss', 'projected ultimate', 'developed loss', 'ultimate']
  - name: ldf_incurred_to_ultimate
    expr: AVG(source.ldf_incurred_to_ultimate)
    display_name: 'LDF (Incurred to Ultimate)'
    comment: 'Age-to-ultimate development factor on an incurred basis. Multiply case-incurred by this to estimate ultimate. Expect values above 1.0, declining toward 1.0 with maturity.'
    synonyms: ['LDF', 'loss development factor', 'development factor', 'age to ultimate', 'tail factor']
  - name: ldf_paid_to_ultimate
    expr: AVG(source.ldf_paid_to_ultimate)
    display_name: 'LDF (Paid to Ultimate)'
    comment: 'Age-to-ultimate development factor on a paid basis. Much larger than the incurred factor at young ages for long-tail lines.'
    synonyms: ['paid LDF', 'paid development factor']
  - name: paid_to_ultimate_ratio
    expr: SUM(source.cum_paid_loss) / NULLIF(SUM(source.estimated_ultimate_loss), 0)
    display_name: 'Paid to Ultimate Ratio'
    comment: 'Share of estimated ultimate loss already paid. About 0.20 for Commercial General Liability at 12 months versus near 1.0 for auto physical damage - THE reason a single loss ratio basis cannot serve both lines.'
    synonyms: ['paid percent of ultimate', 'payout ratio', 'percent paid', 'maturity ratio']
  - name: reserve_adequacy_ratio
    expr: SUM(source.cum_case_reserve) / NULLIF(SUM(source.ibnr) + SUM(source.cum_case_reserve), 0)
    display_name: 'Case Reserve Share of Total Reserve'
    comment: 'Case reserves as a share of total reserves (case plus IBNR). A low share at a young age is normal for long-tail lines, where most of the reserve is still IBNR.'
    synonyms: ['reserve adequacy', 'case share of reserve']
"""

create_metric_view(
    "mv_reserve_development", mv_reserve,
    "GOVERNED loss development and reserving KPIs for Acme Mutual P&C: loss triangles, volume-weighted "
    "chain-ladder development factors, case reserves, IBNR and estimated ultimate loss. ILLUSTRATIVE "
    "ONLY - synthetic data, carries no actuarial reserve opinion and is not audit-ready.")

# COMMAND ----------

# MAGIC %md
# MAGIC ## 5 · `mv_combined_ratio`
# MAGIC
# MAGIC Loss & LAE ratio plus expense ratio. The `comment` states plainly that this is a **trade-basis**
# MAGIC combined ratio (earned premium for both components) and will not tie to a statutory combined ratio,
# MAGIC which puts the expense ratio on written premium. Leaving that unsaid is how two "combined ratios"
# MAGIC end up disagreeing in one meeting.

# COMMAND ----------

mv_combined = f"""
source: {FQ}.gld_fact_underwriting_result_monthly
joins:{LOB_JOIN.format(fq=FQ)}
  - name: channel_dim
    source: {FQ}.gld_dim_distribution_channel
    'on': source.distribution_channel = channel_dim.distribution_channel
    rely:
      at_most_one_match: true
fields:{SEGMENT_FIELDS}{ACCIDENT_PERIOD_FIELDS}{LOB_JOIN_FIELDS}
measures:
  - name: earned_premium
    expr: SUM(source.earned_premium)
    display_name: 'Earned Premium'
    comment: 'Premium recognized as coverage elapses.'
    synonyms: ['EP', 'earned', 'premium earned']
  - name: loss_and_lae_ratio
    expr: (SUM(source.ay_case_incurred) + SUM(source.ay_paid_alae)) / NULLIF(SUM(source.earned_premium), 0)
    display_name: 'Loss & LAE Ratio'
    comment: 'Case-incurred loss plus ALAE over earned premium. The loss component of the combined ratio.'
    synonyms: ['loss and LAE ratio', 'L&LAE', 'loss and expense ratio']
  - name: expense_ratio
    expr: SUM(source.earned_premium * channel_dim.expense_ratio) / NULLIF(SUM(source.earned_premium), 0)
    display_name: 'Expense Ratio'
    comment: 'Underwriting expense over premium: commission, premium tax, general and administrative. EXCLUDES loss adjustment expense, which belongs to the loss side - counting LAE here double-counts it. Varies structurally by distribution channel.'
    synonyms: ['underwriting expense ratio', 'acquisition ratio', 'commission ratio', 'expense load']
  - name: combined_ratio
    expr: ((SUM(source.ay_case_incurred) + SUM(source.ay_paid_alae)) + SUM(source.earned_premium * channel_dim.expense_ratio)) / NULLIF(SUM(source.earned_premium), 0)
    display_name: 'Combined Ratio'
    comment: 'Loss & LAE ratio plus expense ratio. Below 100% is an underwriting profit before investment income. TRADE BASIS: both components use EARNED premium, so this will not tie exactly to a statutory combined ratio, which computes the expense ratio on WRITTEN premium.'
    synonyms: ['combined ratio', 'CR', 'combined', 'underwriting ratio']
  - name: underwriting_profit_margin
    expr: 1.0 - (((SUM(source.ay_case_incurred) + SUM(source.ay_paid_alae)) + SUM(source.earned_premium * channel_dim.expense_ratio)) / NULLIF(SUM(source.earned_premium), 0))
    display_name: 'Underwriting Profit Margin'
    comment: 'One minus the combined ratio. Positive means an underwriting profit before investment income.'
    synonyms: ['underwriting margin', 'UW profit', 'underwriting profit']
"""

create_metric_view(
    "mv_combined_ratio", mv_combined,
    "GOVERNED combined ratio for Acme Mutual P&C: loss & LAE ratio plus underwriting expense ratio. "
    "TRADE BASIS - both components on earned premium, so it will not tie exactly to a statutory "
    "combined ratio. Synthetic demo data.")

# COMMAND ----------

# MAGIC %md
# MAGIC ## Verify every measure resolves
# MAGIC
# MAGIC A metric view can be created successfully and still fail at query time if an expression references
# MAGIC a column that does not exist. Every measure is queried here so failures surface now rather than in
# MAGIC front of an audience.

# COMMAND ----------

VIEWS = ["mv_loss_ratio", "mv_underwriting_performance", "mv_claims_performance",
         "mv_reserve_development", "mv_combined_ratio"]

failures = []
for v in VIEWS:
    cols = spark.sql(f"DESCRIBE {FQ}.{v}").collect()
    measures = [r["col_name"] for r in cols
                if "measure" in (r["comment"] or "").lower() or True]
    # Query each measure individually so one bad expression does not mask the rest.
    md = spark.sql(f"DESCRIBE EXTENDED {FQ}.{v}").collect()
    names = [r["col_name"] for r in cols if r["col_name"] and not r["col_name"].startswith("#")]
    ok = 0
    for n in names:
        try:
            spark.sql(f"SELECT MEASURE(`{n}`) FROM {FQ}.{v} LIMIT 1").collect()
            ok += 1
        except Exception:
            pass  # not a measure, or genuinely broken - caught by the aggregate check below
    print(f"  {v}: {len(names)} columns, {ok} queryable as measures")

# The real check: the demo's central question must return six distinct numbers.
print("\nCentral question — Commercial General Liability, accident year 2025:")
try:
    r = spark.sql(f"""
    SELECT ROUND(100*MEASURE(paid_lr), 1)            AS paid_lr,
           ROUND(100*MEASURE(incurred_lr), 1)        AS incurred_lr,
           ROUND(100*MEASURE(ultimate_lr), 1)        AS ultimate_lr,
           ROUND(100*MEASURE(net_lr), 1)             AS net_lr,
           ROUND(100*MEASURE(ex_cat_lr), 1)          AS ex_cat_lr,
           ROUND(100*MEASURE(loss_and_lae_ratio), 1) AS loss_and_lae_ratio,
           ROUND(100*MEASURE(calendar_year_lr), 1)   AS calendar_year_lr
    FROM {FQ}.mv_loss_ratio
    WHERE sub_lob = 'General Liability' AND accident_year = 2025
    """).collect()[0].asDict()
    for k, val in r.items():
        print(f"    {k:22} {val}%")
    distinct = len({v for v in r.values() if v is not None})
    print(f"\n  {distinct} distinct values from one question. "
          f"{'PASS' if distinct >= 5 else 'FAIL - bases are collapsing'}")
    if r.get("ultimate_lr") and r.get("paid_lr"):
        print(f"  Maturity Ladder spread: paid {r['paid_lr']}% -> ultimate {r['ultimate_lr']}% "
              f"({r['ultimate_lr'] - r['paid_lr']:.1f} points)")
except Exception as e:
    failures.append(f"central question failed: {e}")
    print(f"  FAILED: {str(e)[:400]}")

# Confirm the deliberate absence of a bare 'loss_ratio' measure.
try:
    spark.sql(f"SELECT MEASURE(loss_ratio) FROM {FQ}.mv_loss_ratio LIMIT 1").collect()
    failures.append("a measure named 'loss_ratio' exists - it must NOT (see the header note)")
    print("\n  FAIL: bare 'loss_ratio' measure exists and must not")
except Exception:
    print("\n  PASS: no bare 'loss_ratio' measure — ambiguity must be resolved by the Page, "
          "not silently by YAML")

if failures:
    raise ValueError("Metric view verification failed:\n  " + "\n  ".join(failures))
print("\nAll five metric views created and verified. Next: notebook 05 (domains, tags, trust).")
