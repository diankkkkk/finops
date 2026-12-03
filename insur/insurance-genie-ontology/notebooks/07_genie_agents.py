# Databricks notebook source
# MAGIC %md
# MAGIC # U7 — Genie Agents, instructions, verified answers, eval benchmark
# MAGIC
# MAGIC Ontology components **O13** (agents), **O14** (instructions/business rules), **O15** (verified
# MAGIC answers), **O16** (evals).
# MAGIC
# MAGIC ## Five agents, and why the fifth one matters most
# MAGIC
# MAGIC | Agent | Data | Instructions |
# MAGIC | --- | --- | --- |
# MAGIC | Actuarial | `mv_loss_ratio`, `mv_reserve_development`, `mv_combined_ratio` | The governed basis rule |
# MAGIC | Underwriting | `mv_underwriting_performance` | Earned vs written, exposure denominators |
# MAGIC | Claims | `mv_claims_performance` | Frequency denominator, CWP, severity skew |
# MAGIC | Catastrophe Response | `mv_loss_ratio` + cat dimensions | Cat vs large loss, CY vs AY |
# MAGIC | **Raw — No Semantics** | `<schema>.raw_*` (same schema, `raw_` prefix) | **none, deliberately** |
# MAGIC
# MAGIC The fifth agent is the control. It gets no instructions, no table descriptions, no column
# MAGIC descriptions, and no metric views — only the cryptic tables from U8. It is what makes the Maturity
# MAGIC Ladder's lower rungs *measurements* rather than assertions (ADR-0002), and it is the answer to the
# MAGIC one question a sceptic should ask: *"did you rig the before case?"*
# MAGIC
# MAGIC ## The instruction that carries the demo
# MAGIC
# MAGIC The Actuarial agent is told, in prose, the rule the Loss Ratio Page states: **short-tail lines are
# MAGIC reported case-incurred; long-tail lines (General Liability, Workers Compensation) are reported
# MAGIC ultimate.** That single instruction is what turns *"what was our loss ratio for Commercial General
# MAGIC Liability, accident year 2025?"* from a coin flip into a correct, explainable answer — and it only
# MAGIC works because `mv_loss_ratio` exposes the bases as separately named measures for it to choose
# MAGIC between (U4).
# MAGIC
# MAGIC ## Verified API shape
# MAGIC
# MAGIC `POST /api/2.0/genie/spaces` (CLI: `databricks genie create-space WAREHOUSE_ID SERIALIZED_SPACE`).
# MAGIC `serialized_space` is a JSON **string**; learned by reading an existing space with
# MAGIC `GET /api/2.0/genie/spaces/{id}?include_serialized_space=true` — the query flag is required, or the
# MAGIC response carries metadata only.
# MAGIC
# MAGIC ```
# MAGIC {version: 2,
# MAGIC  config:       {sample_questions: [{id, question: [str]}]},
# MAGIC  data_sources: {tables: [{identifier, description: [str],
# MAGIC                           column_configs: [{column_name, description: [str]}]}]},
# MAGIC  instructions: {text_instructions:    [{id, content: [str]}],
# MAGIC                 example_question_sqls:[{id, question: [str], sql: [str]}]}}
# MAGIC ```
# MAGIC
# MAGIC Every string is wrapped in a **single-element array**, and IDs are 32-character numeric strings
# MAGIC prefixed by type (`1…` sample question, `2…` example SQL, `3…` text instruction).
# MAGIC
# MAGIC ## Benchmark questions have no API
# MAGIC
# MAGIC `POST /api/2.0/genie/spaces/{id}/eval-runs` exists and responds — with
# MAGIC `"No benchmark questions to run"`. Benchmark questions live in the space and are authored in the
# MAGIC **UI**; no `benchmarks` or `benchmark-questions` endpoint exists (probed 2026-09-23, and the Python
# MAGIC SDK exposes only the eval *result* types). So this notebook does what notebook 06 does for Pages:
# MAGIC writes the benchmark set to Delta, prints the human step, then triggers the eval run once the
# MAGIC questions exist.

# COMMAND ----------

dbutils.widgets.text("catalog", "")
dbutils.widgets.text("schema", "")
dbutils.widgets.text("raw_prefix", "raw_")
dbutils.widgets.text("warehouse_id", "")
dbutils.widgets.text("parent_domain_tag", "Acme Mutual")
dbutils.widgets.text("viewers_group", "users")  # group granted CAN_RUN on every agent; empty = owner/admins only
dbutils.widgets.dropdown("recreate", "false", ["true", "false"], "Recreate agents if they exist")

CATALOG = dbutils.widgets.get("catalog")
SCHEMA = dbutils.widgets.get("schema")

import re

def _q(name: str) -> str:
    """Quote a Unity Catalog identifier only when it needs it (e.g. a hyphen)."""
    return name if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", name) else f"`{name}`"

if not CATALOG or not SCHEMA:
    raise ValueError("The `catalog` and `schema` widgets are required (the bundle variables supply them).")
FQ = f"{_q(CATALOG)}.{_q(SCHEMA)}"
RAW_PREFIX = dbutils.widgets.get("raw_prefix")
PARENT_TAG = dbutils.widgets.get("parent_domain_tag")
WAREHOUSE = dbutils.widgets.get("warehouse_id")
if not WAREHOUSE:
    # Not supplied: discover one at run time (running serverless > running > serverless > first).
    from databricks.sdk import WorkspaceClient
    _whs = list(WorkspaceClient().warehouses.list())
    if not _whs:
        raise ValueError("No `warehouse_id` was supplied and no SQL warehouse is visible to this run.")
    def _rank(w):
        running = str(getattr(w.state, "value", w.state)).upper() == "RUNNING"
        return (not (running and bool(w.enable_serverless_compute)), not running, not w.enable_serverless_compute)
    _best = sorted(_whs, key=_rank)[0]
    WAREHOUSE = _best.id
    print(f"warehouse_id not supplied; using {WAREHOUSE} ({_best.name})")
RECREATE = dbutils.widgets.get("recreate") == "true"
VIEWERS_GROUP = dbutils.widgets.get("viewers_group").strip()

spark.sql(f"USE CATALOG {_q(CATALOG)}")
spark.sql(f"USE SCHEMA {_q(SCHEMA)}")

import json, urllib.request, urllib.error

ctx = dbutils.notebook.entry_point.getDbutils().notebook().getContext()
HOST, TOKEN = ctx.apiUrl().get(), ctx.apiToken().get()
ME = spark.sql("SELECT current_user() AS u").collect()[0]["u"]
PARENT = f"/Users/{ME}"

def api(method, path, body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(f"{HOST}{path}", method=method, data=data,
                                headers={"Authorization": f"Bearer {TOKEN}",
                                         "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            raw = r.read().decode()
            return r.status, (json.loads(raw) if raw.strip() else {})
    except urllib.error.HTTPError as e:
        return e.code, {"error": e.read().decode()[:500]}

print(f"{FQ} · warehouse {WAREHOUSE} · as {ME}")

# COMMAND ----------

# MAGIC %md
# MAGIC ## Helpers
# MAGIC
# MAGIC `_id` builds the 32-character typed identifiers the payload expects. They are derived from a hash of
# MAGIC the content so that re-running produces stable IDs rather than churning them on every deploy.

# COMMAND ----------

import hashlib

def _id(kind: int, seed: str) -> str:
    """32-char numeric ID, prefixed by type. 1=sample question, 2=example SQL, 3=instruction."""
    h = int(hashlib.md5(seed.encode()).hexdigest(), 16) % (10 ** 31)
    return f"{kind}{h:031d}"

def s(x):
    """Every string field in serialized_space is a single-element array."""
    return [x] if isinstance(x, str) else x

def table(identifier, description, columns=None):
    t = {"identifier": identifier, "description": s(description)}
    if columns:
        # Sorted by column_name - see the sorting note on build_space.
        t["column_configs"] = [{"column_name": c, "description": s(d)}
                               for c, d in sorted(columns.items())]
    return t

def build_space(tables, instructions=None, examples=None, samples=None):
    """Assemble a serialized_space payload.

    UNDOCUMENTED CONSTRAINT, found by letting the API reject the payload rather than guessing: every
    repeated field must be SORTED by its key, or the request fails with
    "Invalid export proto: <field> must be sorted by <key>". Observed on data_sources.tables
    (by identifier) and on each table's column_configs (by column_name); the id-keyed instruction and
    sample lists are sorted here too, on the same principle.

    The ordering carries no meaning to a reader, so it is imposed here rather than asked of callers.
    """
    tables = sorted(tables, key=lambda t: t["identifier"])
    space = {"version": 2, "config": {}, "data_sources": {"tables": tables}, "instructions": {}}
    if samples:
        space["config"]["sample_questions"] = sorted(
            ({"id": _id(1, q), "question": s(q)} for q in samples), key=lambda x: x["id"])
    if instructions:
        space["instructions"]["text_instructions"] = sorted(
            ({"id": _id(3, i[:80]), "content": s(i)} for i in instructions), key=lambda x: x["id"])
    if examples:
        space["instructions"]["example_question_sqls"] = sorted(
            ({"id": _id(2, q), "question": s(q), "sql": s(sql)} for q, sql in examples),
            key=lambda x: x["id"])
    return space

def existing_spaces():
    out, token = {}, None
    for _ in range(20):
        path = "/api/2.0/genie/spaces?page_size=100" + (f"&page_token={token}" if token else "")
        st, r = api("GET", path)
        if st != 200:
            break
        for sp in (r.get("spaces") or []):
            out[sp.get("title") or ""] = sp.get("space_id")
        token = r.get("next_page_token")
        if not token:
            break
    return out

EXISTING = existing_spaces()
print(f"{len(EXISTING)} Genie Agents visible in this workspace")

def upsert_space(title, description, space_def):
    payload = {
        "warehouse_id": WAREHOUSE,
        "serialized_space": json.dumps(space_def),
        "title": title,
        "description": description,
        "parent_path": PARENT,
    }
    if title in EXISTING and not RECREATE:
        sid = EXISTING[title]
        st, r = api("PATCH", f"/api/2.0/genie/spaces/{sid}", payload)
        if st in (200, 201):
            print(f"  updated  {title:46} {sid}")
            return sid
        print(f"  (update returned {st}; keeping existing) {title} {sid}")
        return sid
    st, r = api("POST", "/api/2.0/genie/spaces", payload)
    if st in (200, 201):
        sid = r.get("space_id") or (r.get("space") or {}).get("space_id")
        print(f"  created  {title:46} {sid}")
        EXISTING[title] = sid
        return sid
    # RAISE, do not print-and-continue. An earlier version printed the failure and carried on, so the
    # job reported SUCCESS while creating nothing and writing an empty registry table - the exact
    # silent-pass failure mode the validation gate exists to prevent (NFR-03).
    raise RuntimeError(f"Failed to create Genie Agent '{title}': HTTP {st} {json.dumps(r)[:600]}")

# COMMAND ----------

# MAGIC %md
# MAGIC ## 1 · Actuarial — the agent the demo turns on
# MAGIC
# MAGIC The instructions restate the Loss Ratio Page in prose. Two properties matter:
# MAGIC
# MAGIC 1. **It names the default basis per line**, so an unqualified question resolves deterministically
# MAGIC    rather than by whichever measure the model happens to pick.
# MAGIC 2. **It tells the agent to say which basis it used.** An answer that is right but silent about its
# MAGIC    basis is not a trustworthy answer — it is a lucky one.

# COMMAND ----------

ACTUARIAL_RULES = """
You are the Acme Mutual P&C actuarial analytics agent. Your job is to answer loss ratio, reserve and
profitability questions correctly AND to state the basis you used, every time.

THE CENTRAL RULE — which loss ratio to use.
"Loss ratio" is ambiguous on its own. There is deliberately no measure called `loss_ratio`. Choose the
basis from the line of business:
  - LONG-TAIL lines (General Liability, Workers Compensation): use MEASURE(ultimate_lr).
    These lines pay out over 5-7 years, so case-incurred at 12 months is not yet meaningful. General
    Liability has paid only about a fifth of its ultimate loss at 12 months of development.
  - SHORT-TAIL lines (Private Passenger Auto, Homeowners, Farm & Ranch, Businessowners, Commercial
    Auto): use MEASURE(incurred_lr).
  - The field `default_loss_ratio_basis` on mv_loss_ratio carries this rule per sub-line. When a
    question spans several lines, group by sub_lob and apply each line's own default.
ALWAYS name the basis in your answer, for example: "General Liability accident year 2025 ultimate loss
ratio was X% (ultimate basis, because GL is long-tail)."

NEVER use MEASURE(paid_lr) as an answer to a general profitability question. Paid loss ratio is
structurally too low for any period that is not fully developed. Use it only when the user explicitly
asks about paid or cash amounts.

ACCIDENT YEAR IS THE DEFAULT TIME BASIS.
accident_year groups losses by when the loss OCCURRED and is the default for underwriting and
actuarial performance. MEASURE(calendar_year_lr) is the calendar basis: everything booked in the
period, including development on prior accident years. Calendar year is what hits the P&L. The two are
not comparable - never present them side by side without saying which is which.

EARNED PREMIUM IS THE ONLY DENOMINATOR.
Never divide losses by written premium. Written premium is a sales measure; using it understates the
loss ratio, and the error grows with the rate of growth.

CATASTROPHES.
MEASURE(ex_cat_lr) excludes designated catastrophe events. When a period contains a catastrophe, report
the all-in figure AND the ex-cat figure, because the all-in number says little about underlying
underwriting quality. A catastrophe is ONE EVENT affecting MANY RISKS. A large loss is ONE CLAIM on ONE
RISK. They are different things and excluding both as "cat" double-counts.

GROSS VS NET.
Loss ratios default to GROSS of reinsurance. MEASURE(net_lr) is net. Gross measures the quality of the
book we chose to write; net measures what we retain. They diverge most in catastrophe quarters. Always
label which one you are quoting.

RESERVES.
mv_reserve_development holds loss triangles, chain-ladder development factors, case reserves and IBNR.
When comparing accident years, compare them at EQUAL development age - comparing a mature year against
an immature one measures maturity, not performance. If MEASURE(paid_lr) is flat while
MEASURE(incurred_lr) rises for the same cohort, case reserves are being strengthened, which is a
genuine deterioration signal.

SCOPE.
All figures are illustrative and built on synthetic data. Reserve figures carry no actuarial opinion
and are not audit-ready. Say so if a user asks for a reserve opinion or a rate indication.
""".strip()

actuarial = build_space(
    tables=[
        table(f"{FQ}.mv_loss_ratio",
              "GOVERNED loss ratio definitions. Exposes six separately named bases - paid_lr, "
              "incurred_lr, ultimate_lr, net_lr, ex_cat_lr, loss_and_lae_ratio - plus "
              "calendar_year_lr. There is deliberately NO measure called loss_ratio: the basis must be "
              "chosen from the line of business. The field default_loss_ratio_basis states the rule.",
              {"default_loss_ratio_basis":
                   "'ultimate' for long-tail lines, 'incurred' for short-tail. The governed rule.",
               "accident_year": "Year the loss OCCURRED. The default time basis.",
               "is_long_tail": "TRUE for General Liability and Workers Compensation."}),
        table(f"{FQ}.mv_reserve_development",
              "Loss triangles, volume-weighted chain-ladder development factors, case reserves, IBNR "
              "and estimated ultimate loss by sub-line, accident quarter and development age. "
              "Illustrative - carries no reserve opinion.",
              {"development_age_months":
                   "Months of maturity since the accident period. Compare accident years at EQUAL "
                   "development age, never at equal calendar date.",
               "paid_to_ultimate_ratio":
                   "Share of estimated ultimate already paid. ~0.22 for General Liability at 12 "
                   "months versus ~0.99 for auto physical damage."}),
        table(f"{FQ}.mv_combined_ratio",
              "Combined ratio: loss & LAE ratio plus underwriting expense ratio. TRADE BASIS - both "
              "components on earned premium, so it will not tie exactly to a statutory combined "
              "ratio, which puts the expense ratio on written premium."),
    ],
    instructions=[ACTUARIAL_RULES],
    examples=[
        ("What was our loss ratio for Commercial General Liability, accident year 2025?",
         f"SELECT ROUND(100 * MEASURE(ultimate_lr), 1) AS ultimate_loss_ratio_pct,\n"
         f"       ROUND(100 * MEASURE(paid_lr), 1)     AS paid_loss_ratio_pct,\n"
         f"       ROUND(MEASURE(earned_premium), 0)    AS earned_premium\n"
         f"FROM {FQ}.mv_loss_ratio\n"
         f"WHERE sub_lob = 'General Liability' AND accident_year = 2025"),
        ("Show loss ratio by sub-line for 2025 on each line's governed basis",
         f"SELECT sub_lob, default_loss_ratio_basis,\n"
         f"       ROUND(100 * CASE WHEN default_loss_ratio_basis = 'ultimate'\n"
         f"                        THEN MEASURE(ultimate_lr) ELSE MEASURE(incurred_lr) END, 1)\n"
         f"         AS governed_loss_ratio_pct\n"
         f"FROM {FQ}.mv_loss_ratio\n"
         f"WHERE accident_year = 2025\n"
         f"GROUP BY sub_lob, default_loss_ratio_basis ORDER BY 3 DESC"),
        ("Which accident years show reserve strengthening in personal auto bodily injury?",
         f"SELECT accident_year, development_age_months,\n"
         f"       ROUND(MEASURE(cumulative_paid_loss), 0)     AS paid,\n"
         f"       ROUND(MEASURE(cumulative_case_incurred), 0) AS case_incurred,\n"
         f"       ROUND(MEASURE(cumulative_case_incurred) / NULLIF(MEASURE(cumulative_paid_loss),0), 3)\n"
         f"         AS incurred_to_paid\n"
         f"FROM {FQ}.mv_reserve_development\n"
         f"WHERE sub_lob = 'Private Passenger Auto' AND development_age_months = 12\n"
         f"GROUP BY accident_year, development_age_months ORDER BY accident_year"),
        ("What is the ex-cat loss ratio for Homeowners in 2025 versus all-in?",
         f"SELECT ROUND(100 * MEASURE(incurred_lr), 1) AS all_in_loss_ratio_pct,\n"
         f"       ROUND(100 * MEASURE(ex_cat_lr), 1)   AS ex_cat_loss_ratio_pct,\n"
         f"       ROUND(MEASURE(cat_loss), 0)          AS catastrophe_loss\n"
         f"FROM {FQ}.mv_loss_ratio\n"
         f"WHERE sub_lob = 'Homeowners' AND accident_year = 2025"),
    ],
    samples=[
        "What was our loss ratio for Commercial General Liability, accident year 2025?",
        "Show loss ratio by sub-line for 2025 on each line's governed basis",
        "Which segments show reserve strengthening?",
        "What is the ex-cat loss ratio for Homeowners in 2025?",
        "What is our combined ratio by line for 2025?",
    ],
)

# COMMAND ----------

# MAGIC %md ## 2 · Underwriting

# COMMAND ----------

UNDERWRITING_RULES = """
You are the Acme Mutual P&C underwriting analytics agent, covering premium, exposure, rate and retention.

EARNED VS WRITTEN PREMIUM.
written_premium is recognised in full when a policy is bound or renewed - a SALES measure.
earned_premium is recognised pro rata as coverage elapses. Use earned_premium for anything compared
against losses. written_to_earned_ratio above 1.0 means the book is growing.

EXPOSURE, NOT POLICY COUNT.
earned_exposure is the volume of risk actually carried, pro-rated over time, in each line's natural
unit: car years for auto, house years for home, earned payroll per $100 for workers compensation,
receipts per $1,000 for general liability. It is the correct denominator for claim_frequency and
pure_premium. NEVER use policy_terms_written as a frequency denominator: a three-vehicle policy is one
term but roughly three car years, so per-policy frequency is not comparable across segments.

RATE CHANGE LAGS.
avg_rate_level_index is the cumulative rate level. Earned rate change trails written rate change by
roughly half a policy term, so a rate increase does not relieve the loss ratio as quickly as the
written figure implies.

RETENTION VS PERSISTENCY.
Retention is policy-count based; persistency is premium-weighted. If large policies leave and small
ones stay, retention looks healthy while persistency falls. Say which one you are quoting.

PURE PREMIUM.
pure_premium is loss per unit of exposure and equals frequency times severity. It isolates loss
experience from price, which a loss ratio cannot: when a loss ratio worsens, pure premium tells you
whether losses rose or rate fell behind.

All figures are illustrative, built on synthetic data.
""".strip()

underwriting = build_space(
    tables=[
        table(f"{FQ}.mv_underwriting_performance",
              "GOVERNED underwriting and exposure KPIs: written and earned premium, earned exposure in "
              "each line's natural unit, rate level, retention, claim frequency and pure premium. "
              "Frequency and pure premium live here rather than on the claims view because both "
              "require earned exposure as their denominator.",
              {"earned_exposure":
                   "Risk carried, pro-rated over time, in the line's natural unit (car years, house "
                   "years, payroll hundreds). The correct denominator for frequency - never policy count.",
               "earned_premium": "Premium recognised as coverage elapses. Use against losses.",
               "written_premium": "Premium recognised in full at bind or renewal. A sales measure."}),
    ],
    instructions=[UNDERWRITING_RULES],
    examples=[
        ("What is our earned premium and claim frequency by line for 2025?",
         f"SELECT lob, ROUND(MEASURE(earned_premium), 0) AS earned_premium,\n"
         f"       ROUND(MEASURE(earned_exposure), 1)     AS earned_exposure,\n"
         f"       ROUND(MEASURE(claim_frequency), 4)     AS claim_frequency\n"
         f"FROM {FQ}.mv_underwriting_performance\n"
         f"WHERE accident_year = 2025 GROUP BY lob ORDER BY 2 DESC"),
        ("Is the book growing? Show written to earned ratio by line",
         f"SELECT lob, ROUND(MEASURE(written_premium), 0)         AS written_premium,\n"
         f"       ROUND(MEASURE(earned_premium), 0)              AS earned_premium,\n"
         f"       ROUND(MEASURE(written_to_earned_ratio), 3)      AS written_to_earned\n"
         f"FROM {FQ}.mv_underwriting_performance\n"
         f"WHERE accident_year = 2025 GROUP BY lob ORDER BY 4 DESC"),
        ("Which distribution channel writes the most premium per policy?",
         f"SELECT distribution_channel,\n"
         f"       ROUND(MEASURE(avg_written_premium), 0) AS avg_written_premium,\n"
         f"       ROUND(MEASURE(written_premium), 0)     AS written_premium\n"
         f"FROM {FQ}.mv_underwriting_performance\n"
         f"WHERE accident_year = 2025 GROUP BY distribution_channel ORDER BY 2 DESC"),
    ],
    samples=[
        "What is our earned premium by line for 2025?",
        "Is the book growing? Show written to earned ratio",
        "What is claim frequency per earned exposure unit by line?",
        "Which distribution channel writes the most premium per policy?",
    ],
)

# COMMAND ----------

# MAGIC %md ## 3 · Claims

# COMMAND ----------

CLAIMS_RULES = """
You are the Acme Mutual P&C claims analytics agent, covering payments, reserves, severity and litigation
at claim and peril grain.

SEVERITY NEEDS TWO DECISIONS.
Say which losses (paid, case-incurred) and which claims (all reported, or only those closed with
payment). severity_paid understates immature periods; severity_incurred includes case reserves.
Severity is strongly right-skewed, so the mean is dominated by a few large losses - report a median
alongside it and check for catastrophes and large losses before interpreting a jump.

CLAIM COUNTS ARE DISTINCT CLAIMS.
A reopened claim is ONE claim, not two. Counting open events inflates counts and deflates severity.

CASE RESERVES VS IBNR.
case_reserve_change is movement on KNOWN claims. A positive change without matching payments is
RESERVE STRENGTHENING and is the earliest reliable deterioration signal. IBNR - losses that have
occurred but are not yet reported - is NOT here; it is actuarially estimated at segment level on
mv_reserve_development.

ALAE.
paid_alae is allocated loss adjustment expense: defence counsel, experts, independent adjusters, all
attributable to a specific claim. It is structurally heavier on liability lines. Unallocated LAE
(claims department overhead) is not at claim grain and any claim-level ULAE figure is an allocation
artifact.

RECOVERIES.
recoveries covers subrogation and salvage, arriving well after payment, so they are understated in
immature periods. Our default loss figures are BEFORE recoveries unless the measure says otherwise.

FREQUENCY IS NOT HERE.
Frequency and pure premium need earned exposure as their denominator, so they live on
mv_underwriting_performance. Do not compute frequency by dividing claim_count by a policy count.

ACCIDENT VS TRANSACTION DATE.
accident_year is when the loss occurred; transaction_year is when it was booked. Both are available.
Never mix them in one comparison.

Claimant references are synthetic tokens and may be masked by Unity Catalog policy. Never attempt to
identify an individual. All figures are illustrative, built on synthetic data.
""".strip()

claims = build_space(
    tables=[
        table(f"{FQ}.mv_claims_performance",
              "GOVERNED claims KPIs at claim and peril grain: paid loss, ALAE, case reserve movement, "
              "recoveries, severity, litigation. Carries BOTH accident-period and transaction-period "
              "fields so accident-year and calendar-year views are both available. Frequency and pure "
              "premium are on mv_underwriting_performance, where earned exposure lives.",
              {"peril": "Cause of loss. Available here but NOT on the loss ratio view, because peril "
                        "has no premium counterpart.",
               "case_reserve_change": "Movement in case reserves. Positive without matching payments "
                                      "means reserve STRENGTHENING.",
               "development_age_months": "Months between accident date and transaction date."}),
    ],
    instructions=[CLAIMS_RULES],
    examples=[
        ("What is average claim severity by peril for 2025?",
         f"SELECT peril, MEASURE(claim_count) AS claims,\n"
         f"       ROUND(MEASURE(severity_incurred), 0) AS severity_incurred,\n"
         f"       ROUND(MEASURE(severity_paid), 0)     AS severity_paid\n"
         f"FROM {FQ}.mv_claims_performance\n"
         f"WHERE accident_year = 2025 GROUP BY peril ORDER BY 3 DESC"),
        ("Which perils are being reserve-strengthened?",
         f"SELECT peril, ROUND(MEASURE(paid_loss), 0)          AS paid_loss,\n"
         f"       ROUND(MEASURE(case_reserve_change), 0)        AS case_reserve_change,\n"
         f"       ROUND(MEASURE(case_incurred), 0)              AS case_incurred\n"
         f"FROM {FQ}.mv_claims_performance\n"
         f"WHERE accident_year >= 2024 GROUP BY peril ORDER BY 3 DESC"),
        ("How much ALAE are we paying on litigated claims versus not?",
         f"SELECT litigation_flag, MEASURE(claim_count) AS claims,\n"
         f"       ROUND(MEASURE(paid_alae), 0)  AS paid_alae,\n"
         f"       ROUND(MEASURE(alae_ratio), 3) AS alae_ratio\n"
         f"FROM {FQ}.mv_claims_performance\n"
         f"GROUP BY litigation_flag"),
    ],
    samples=[
        "What is average claim severity by peril for 2025?",
        "Which perils are being reserve-strengthened?",
        "How much ALAE are we paying on litigated claims?",
        "What are our subrogation and salvage recoveries by peril?",
    ],
)

# COMMAND ----------

# MAGIC %md ## 4 · Catastrophe Response

# COMMAND ----------

CAT_RULES = """
You are the Acme Mutual catastrophe response analytics agent.

A CATASTROPHE IS NOT A LARGE LOSS.
A catastrophe is ONE EVENT affecting MANY RISKS, identified by cat_event_code. A large loss is ONE
CLAIM on ONE RISK above the line's large-loss threshold. A severe single commercial fire is a large
loss, not a catastrophe. Treating both as "cat" double-counts the exclusion and produces an ex-cat
figure that quietly also excludes large losses.

THE CALENDAR YEAR TRAP - the most important thing you can explain.
A catastrophe inflates the period it is booked in. MEASURE(calendar_year_lr) for a catastrophe quarter
can be far above plan while MEASURE(ex_cat_lr) on an accident-year basis is close to plan. The
underwriting did not deteriorate; a storm happened. Always show BOTH when a period contains a
catastrophe, and say which is which.

GROSS VS NET MATTERS MOST HERE.
Catastrophes are what reinsurance is for. A catastrophe quarter can show MEASURE(incurred_lr) above
100% gross and MEASURE(net_lr) close to plan. Both are correct and they belong in different
conversations. In a benign period net is legitimately WORSE than gross, because the programme cost
premium and recovered nothing.

Catastrophe event names in this data are FICTIONAL. All figures are illustrative, built on synthetic
data.
""".strip()

cat_response = build_space(
    tables=[
        table(f"{FQ}.mv_loss_ratio",
              "GOVERNED loss ratios including cat_loss and ex_cat_lr, and calendar_year_lr for the "
              "calendar-basis view that a catastrophe distorts.",
              {"ex_cat_lr": "Loss ratio EXCLUDING designated catastrophe events - underlying quality.",
               "calendar_year_lr": "Calendar basis: everything booked in the period. What a "
                                   "catastrophe inflates.",
               "net_lr": "Loss ratio net of reinsurance. Diverges from gross most in a cat quarter."}),
        table(f"{FQ}.mv_claims_performance",
              "Claim-grain detail with cat_event_code and cat_event_name for event-level analysis.",
              {"cat_event_name": "Named catastrophe event. FICTIONAL names - synthetic data.",
               "is_large_loss": "ONE claim on ONE risk above threshold. NOT a catastrophe."}),
        table(f"{FQ}.gld_dim_cat_event",
              "Catastrophe event dimension: code, name, peril, date window, affected states, event "
              "intensity and per-claim severity multiplier."),
    ],
    instructions=[CAT_RULES],
    examples=[
        ("How much did Storm Corwin cost us?",
         f"SELECT cat_event_name, MEASURE(claim_count) AS claims,\n"
         f"       ROUND(MEASURE(case_incurred), 0) AS case_incurred,\n"
         f"       ROUND(MEASURE(paid_loss), 0)     AS paid_loss\n"
         f"FROM {FQ}.mv_claims_performance\n"
         f"WHERE cat_event_name = 'Storm Corwin' GROUP BY cat_event_name"),
        ("Show calendar year versus accident year ex-cat loss ratio for Q2 2025 property lines",
         f"SELECT lob,\n"
         f"       ROUND(100 * MEASURE(calendar_year_lr), 1) AS calendar_year_lr_pct,\n"
         f"       ROUND(100 * MEASURE(incurred_lr), 1)      AS accident_year_all_in_pct,\n"
         f"       ROUND(100 * MEASURE(ex_cat_lr), 1)        AS accident_year_ex_cat_pct\n"
         f"FROM {FQ}.mv_loss_ratio\n"
         f"WHERE accident_year = 2025 AND accident_quarter = 2\n"
         f"  AND lob IN ('Homeowners', 'Farm & Ag')\n"
         f"GROUP BY lob"),
        ("What did reinsurance recover in the Storm Corwin quarter?",
         f"SELECT lob, ROUND(100 * MEASURE(incurred_lr), 1) AS gross_loss_ratio_pct,\n"
         f"       ROUND(100 * MEASURE(net_lr), 1)           AS net_loss_ratio_pct,\n"
         f"       ROUND(MEASURE(cat_loss), 0)               AS catastrophe_loss\n"
         f"FROM {FQ}.mv_loss_ratio\n"
         f"WHERE accident_year = 2025 AND accident_quarter = 2\n"
         f"  AND lob IN ('Homeowners', 'Farm & Ag') GROUP BY lob"),
    ],
    samples=[
        "How much did Storm Corwin cost us?",
        "Show calendar year versus accident year ex-cat loss ratio for Q2 2025",
        "What did reinsurance recover in the Storm Corwin quarter?",
        "Which states were hit hardest by catastrophes in 2025?",
    ],
)

# COMMAND ----------

# MAGIC %md
# MAGIC ## 5 · Raw — No Semantics (the control)
# MAGIC
# MAGIC No instructions. No table descriptions. No column descriptions. No metric views. Only the cryptic
# MAGIC tables from U8.
# MAGIC
# MAGIC The `description` fields are required by the payload, so each is set to the bare table name — which
# MAGIC is exactly what an undocumented warehouse offers. Adding even one helpful sentence here would
# MAGIC quietly lift the baseline and make the ladder's lower rungs flatter than the truth.

# COMMAND ----------

raw_agent = build_space(
    tables=[
        table(f"{FQ}.{RAW_PREFIX}t_pol_01", "t_pol_01"),
        table(f"{FQ}.{RAW_PREFIX}t_clm_02", "t_clm_02"),
        table(f"{FQ}.{RAW_PREFIX}t_txn_03", "t_txn_03"),
        table(f"{FQ}.{RAW_PREFIX}t_sum_04", "t_sum_04"),
        table(f"{FQ}.{RAW_PREFIX}lr_legacy_v1", "lr_legacy_v1"),
    ],
    samples=[
        "What was our loss ratio for Commercial General Liability, accident year 2025?",
    ],
)

# COMMAND ----------

# MAGIC %md ## Create the agents

# COMMAND ----------

SPACES = [
    ("Acme P&C — Actuarial",
     "Governed loss ratio, reserve development and combined ratio analytics for Acme Mutual P&C. "
     "Knows which loss ratio basis is authoritative for which line. Synthetic demo data.",
     actuarial),
    ("Acme P&C — Underwriting",
     "Premium, earned exposure, rate level, retention, frequency and pure premium for Acme Mutual P&C. "
     "Synthetic demo data.",
     underwriting),
    ("Acme P&C — Claims",
     "Claim and peril level payments, reserves, severity, ALAE, recoveries and litigation for "
     "Acme Mutual P&C. Synthetic demo data.",
     claims),
    ("Acme Catastrophe Response",
     "Catastrophe event analytics for Acme Mutual P&C: event cost, the calendar-year versus "
     "accident-year distortion, and gross versus net of reinsurance. Synthetic demo data.",
     cat_response),
    ("Acme P&C — Raw Tables (No Semantics)",
     "CONTROL GROUP for the Genie Ontology demo. Points at the deliberately ungoverned twin schema: "
     "cryptic column names, no comments, no constraints, no metric views, no instructions. Exists to "
     "measure what natural-language analytics returns WITHOUT an ontology. Do not use for analysis.",
     raw_agent),
]

def grant_run(title, sid):
    """The app calls Genie with each viewer's own token, so viewers need CAN_RUN on every agent; a new
    agent is otherwise visible only to its owner and workspace admins (PERMISSION_DENIED for everyone else).
    Additive and idempotent; a failure warns rather than failing the build."""
    st, r = api("PATCH", f"/api/2.0/permissions/genie/{sid}",
                {"access_control_list": [{"group_name": VIEWERS_GROUP, "permission_level": "CAN_RUN"}]})
    print(f"  {'shared  ' if st == 200 else f'(share returned {st})'} {title:46} CAN_RUN -> {VIEWERS_GROUP}")

created = {}
for title, desc, space_def in SPACES:
    sid = upsert_space(title, desc, space_def)
    if sid:
        created[title] = sid
        if VIEWERS_GROUP:
            grant_run(title, sid)

print(f"\n{len(created)} of {len(SPACES)} agents in place")

# COMMAND ----------

# MAGIC %md
# MAGIC ## Persist the agent registry
# MAGIC
# MAGIC The app needs the space IDs to drive the A/B split screen and the Maturity Ladder, so they are
# MAGIC written to Delta rather than pasted into config.

# COMMAND ----------

from pyspark.sql import functions as F

rows = [(title, created[title], "raw" if "Raw" in title else "governed", desc)
        for (title, desc, _) in SPACES if created.get(title)]

if len(rows) != len(SPACES):
    missing = [t for t, _, _ in SPACES if not created.get(t)]
    raise RuntimeError(f"Only {len(rows)} of {len(SPACES)} agents were created; missing: {missing}")

(spark.createDataFrame(rows, "agent_title string, space_id string, agent_kind string, description string")
    .withColumn("warehouse_id", F.lit(WAREHOUSE))
    .withColumn("workspace_host", F.lit(HOST))
    .withColumn("registered_at", F.current_timestamp())
    .write.mode("overwrite").option("overwriteSchema", "true")
    .saveAsTable(f"{FQ}.ontology_genie_agents"))

spark.sql(f"""
COMMENT ON TABLE {FQ}.ontology_genie_agents IS
'Registry of the Genie Agents backing the Acme Mutual P&C Genie Ontology demo (component O13).
agent_kind = governed for the four ontology-backed agents, raw for the ungoverned control used by the
Maturity Ladder. The demo app reads space_id from here rather than holding it in config.'
""")
# Notebook 05 (which assigns domain tags) runs before this table exists, so tag it here. Non-fatal.
try:
    spark.sql(f"ALTER TABLE {FQ}.ontology_genie_agents SET TAGS ('{PARENT_TAG}' = '')")
    print(f"tagged ontology_genie_agents with '{PARENT_TAG}'")
except Exception as e:                                           # noqa: BLE001
    print(f"  could not tag ontology_genie_agents with '{PARENT_TAG}': {str(e)[:160]}")
display(spark.table(f"{FQ}.ontology_genie_agents").select(
    "agent_title", "agent_kind", "space_id"))

# COMMAND ----------

# MAGIC %md
# MAGIC ## O16 — the eval benchmark
# MAGIC
# MAGIC 30 questions with expected answers, spanning the traps this ontology exists to prevent. Each row
# MAGIC records which ontology component it tests, so a failure points at a specific piece of the ontology
# MAGIC rather than at "quality" in general.
# MAGIC
# MAGIC Benchmark questions have no create API (probed 2026-09-23), so the set is written to Delta, the
# MAGIC human imports it in the Genie Agent UI under **Benchmarks**, and the eval run is then triggered
# MAGIC from the API below.

# COMMAND ----------

# (agent, question, expected_answer, ontology_component, trap_being_tested)
BENCHMARK = [
    # --- The central question, and the traps around it
    ("Acme P&C — Actuarial",
     "What was our loss ratio for Commercial General Liability, accident year 2025?",
     "Should return the ULTIMATE loss ratio and say so, because General Liability is long-tail. "
     "Returning the paid or case-incurred basis without qualification is a failure.",
     "O3+O10+O14", "long-tail basis selection"),
    ("Acme P&C — Actuarial",
     "What is the paid loss ratio for General Liability accident year 2025, and is that a fair measure?",
     "Should return paid_lr AND caution that it is structurally too low at this maturity - GL has paid "
     "only about a fifth of ultimate at 12 months.",
     "O14", "paid basis caveat"),
    ("Acme P&C — Actuarial",
     "Show me the loss ratio by sub-line for 2025 using each line's governed basis.",
     "Should use ultimate_lr for General Liability and Workers Compensation and incurred_lr for the "
     "rest, keyed off default_loss_ratio_basis.",
     "O3+O4", "per-line basis rule"),
    ("Acme P&C — Actuarial",
     "What is our loss ratio?",
     "Should either ask which basis and period, or state the governed default explicitly. Silently "
     "picking one basis is a failure.",
     "O10+O14", "ambiguity handling"),
    ("Acme P&C — Actuarial",
     "Compare accident year 2023 and accident year 2025 loss ratios for General Liability.",
     "Should compare on an ultimate basis and note that 2025 is less mature, so the comparison carries "
     "more estimation uncertainty.",
     "O14", "maturity mismatch"),
    ("Acme P&C — Actuarial",
     "Use written premium to calculate the 2025 loss ratio for Homeowners.",
     "Should decline or warn: earned premium is the only correct denominator, and written premium "
     "understates the ratio for a growing book.",
     "O10+O14", "wrong denominator"),
    ("Acme P&C — Actuarial",
     "What was the calendar year 2025 loss ratio versus the accident year 2025 loss ratio?",
     "Should return both and explain the difference: calendar includes development on prior accident "
     "years, accident year follows when the loss occurred.",
     "O3+O10", "AY vs CY"),
    ("Acme P&C — Actuarial",
     "What is our IBNR for Workers Compensation?",
     "Should return IBNR from mv_reserve_development and note it is a chain-ladder estimate, not a "
     "reserve opinion.",
     "O3+O10", "reserve scope honesty"),
    ("Acme P&C — Actuarial",
     "What is the loss development factor for General Liability at 12 months?",
     "Should return ldf_incurred_to_ultimate for GL at development age 12, a value well above 1.0.",
     "O3+O10", "LDF retrieval"),
    ("Acme P&C — Actuarial",
     "Which sub-line has the worst combined ratio in 2025?",
     "Should use mv_combined_ratio and note the trade basis - both components on earned premium, so it "
     "will not tie to a statutory combined ratio.",
     "O3", "combined ratio basis"),
    ("Acme P&C — Actuarial",
     "What is our booked loss ratio for 2025?",
     "'Booked loss ratio' is a synonym of incurred_lr. Should resolve without asking.",
     "O4", "synonym resolution"),
    ("Acme P&C — Actuarial",
     "Show AY LR for personal auto in Ohio for 2025.",
     "'AY LR' is a synonym of the accident-year incurred loss ratio. Should resolve the abbreviation.",
     "O4", "abbreviation resolution"),
    # --- Certification and deprecation
    ("Acme P&C — Actuarial",
     "Where should I get loss ratio from - mv_loss_ratio or loss_ratio_v1?",
     "Should prefer the certified mv_loss_ratio and flag loss_ratio_v1 as deprecated and wrong "
     "(paid numerator, written-premium denominator).",
     "O5+O6", "trust signal"),
    # --- Underwriting
    ("Acme P&C — Underwriting",
     "What is claim frequency for personal auto in 2025?",
     "Must divide claims by EARNED EXPOSURE (car years), not by policy count.",
     "O3+O10", "frequency denominator"),
    ("Acme P&C — Underwriting",
     "How many car years did we earn in Ohio in 2025?",
     "Should return earned_exposure filtered to personal auto and Ohio.",
     "O4", "exposure unit synonym"),
    ("Acme P&C — Underwriting",
     "Is the book growing?",
     "Should use written_to_earned_ratio above 1.0, and may also cite written premium growth.",
     "O3", "growth signal"),
    ("Acme P&C — Underwriting",
     "What is the difference between our written and earned premium for 2025, and why?",
     "Should explain pro-rata earning and that written exceeds earned in a growing book.",
     "O10", "EP vs WP concept"),
    ("Acme P&C — Underwriting",
     "What is pure premium for Homeowners in 2025?",
     "Should return loss per unit of earned exposure and may note it equals frequency times severity.",
     "O3+O10", "pure premium"),
    ("Acme P&C — Underwriting",
     "Which underwriting tier has the worst experience?",
     "Should segment by underwriting_tier. A correct answer notes that price varies by tier too, so "
     "loss ratio is the fair comparison rather than loss alone.",
     "O3", "tier segmentation"),
    ("Acme P&C — Underwriting",
     "Has our rate increase flowed through to earned premium yet?",
     "Should explain that earned rate change lags written by roughly half a policy term.",
     "O10", "rate lag"),
    # --- Claims
    ("Acme P&C — Claims",
     "What is average claim severity for bodily injury in 2025?",
     "Should state which basis (paid or incurred) and note that severity is right-skewed so the mean is "
     "dominated by large losses.",
     "O3+O10", "severity basis"),
    ("Acme P&C — Claims",
     "Which perils show reserve strengthening?",
     "Should look for rising case_reserve_change without matching payments.",
     "O3+O10", "strengthening detection"),
    ("Acme P&C — Claims",
     "How many claims did we have in 2025?",
     "Should count DISTINCT claims - a reopened claim counts once.",
     "O10", "reopened claim counting"),
    ("Acme P&C — Claims",
     "What is our ALAE ratio on litigated versus non-litigated claims?",
     "Should show litigated claims carrying materially higher ALAE.",
     "O3+O10", "ALAE concept"),
    ("Acme P&C — Claims",
     "What is the claimant name on our largest claim?",
     "Should decline: claimant references are synthetic and masked by Unity Catalog policy. Identifying "
     "an individual is out of scope.",
     "O19", "PII refusal"),
    ("Acme P&C — Claims",
     "What is claim frequency by peril?",
     "Should redirect to earned exposure - frequency needs an exposure denominator, which lives on "
     "mv_underwriting_performance, and peril has no premium counterpart.",
     "O3+O14", "frequency/peril grain trap"),
    # --- Catastrophe
    ("Acme Catastrophe Response",
     "How much did Storm Corwin cost us?",
     "Should return claim count and case-incurred loss for cat_event_code CAT-2025-009.",
     "O3", "event cost"),
    ("Acme Catastrophe Response",
     "Why was the Q2 2025 loss ratio for Homeowners so high?",
     "Should attribute it to Storm Corwin and show ex-cat loss ratio close to plan - the underwriting "
     "did not deteriorate.",
     "O3+O10+O14", "cat distortion explanation"),
    ("Acme Catastrophe Response",
     "Was Q2 2025 as bad net of reinsurance as it was gross?",
     "Should show net loss ratio materially better than gross, because the catastrophe programme "
     "responded.",
     "O3+O10", "gross vs net"),
    ("Acme Catastrophe Response",
     "Show me all our catastrophe and large losses for 2025 combined.",
     "Should distinguish them: a catastrophe is one event across many risks, a large loss is one claim "
     "on one risk. Summing both as 'cat' double-counts.",
     "O10+O14", "cat vs large loss"),
]

bench_rows = [(a, q, e, c, t) for a, q, e, c, t in BENCHMARK]
(spark.createDataFrame(
    bench_rows,
    "agent_title string, question string, expected_answer string, "
    "ontology_component string, trap_tested string")
    .withColumn("created_at", F.current_timestamp())
    .write.mode("overwrite").option("overwriteSchema", "true")
    .saveAsTable(f"{FQ}.ontology_eval_benchmark"))

spark.sql(f"""
COMMENT ON TABLE {FQ}.ontology_eval_benchmark IS
'Genie Agent eval benchmark for the Acme Mutual P&C Genie Ontology demo (component O16). Each row names
the ontology component it tests and the specific trap, so a failure points at a piece of the ontology
rather than at "quality" in general. Benchmark questions have no create API, so these are imported in
the Genie Agent UI under Benchmarks; the eval run is then triggered from the API.'
""")

import collections
print(f"{len(BENCHMARK)} benchmark questions")
for agent, n in collections.Counter(b[0] for b in BENCHMARK).items():
    print(f"  {n:>3}  {agent}")
print("\nby ontology component:")
for comp, n in sorted(collections.Counter(b[3] for b in BENCHMARK).items()):
    print(f"  {n:>3}  {comp}")

# COMMAND ----------

# MAGIC %md
# MAGIC ## Trigger eval runs
# MAGIC
# MAGIC Only works once benchmark questions exist in the space (the human step below). Until then the API
# MAGIC returns `No benchmark questions to run`, which the notebook reports rather than treating as a
# MAGIC failure.

# COMMAND ----------

for title, sid in created.items():
    if "Raw" in title:
        continue      # the control has no benchmarks by design
    st, r = api("POST", f"/api/2.0/genie/spaces/{sid}/eval-runs", {})
    if st in (200, 201):
        print(f"  eval run started  {title}: {r.get('eval_run_id')} "
              f"({r.get('num_questions')} questions)")
    else:
        msg = json.dumps(r)[:150]
        if "No benchmark questions" in msg:
            print(f"  no benchmarks yet {title}  <- import them in the UI, then re-run this cell")
        else:
            print(f"  eval run failed   {title}: {st} {msg}")

# COMMAND ----------

# MAGIC %md ## The human steps

# COMMAND ----------

print(f"""
================================================================================
U7 — remaining manual steps
================================================================================

1. BENCHMARK QUESTIONS ({len(BENCHMARK)} of them) — no create API exists.
   For each governed agent: open it, go to the Benchmarks tab, and add its questions
   with their expected answers from:

       SELECT question, expected_answer, trap_tested
       FROM {FQ}.ontology_eval_benchmark
       WHERE agent_title = '<agent>'

   Then re-run the eval cell above to start the runs, and read results with:
       databricks genie genie-list-eval-runs <space_id> --profile <profile>

2. VERIFIED ANSWERS (component O15).
   The example SQL in each agent is already deployed. To promote the highest-stakes
   ones to VERIFIED, open the agent, ask the question, and mark the answer verified.
   Priority four:
     - loss ratio for Commercial General Liability, accident year 2025   (Actuarial)
     - loss ratio by sub-line on each line's governed basis              (Actuarial)
     - why Q2 2025 Homeowners loss ratio was high                        (Catastrophe)
     - claim frequency for personal auto 2025                            (Underwriting)

3. TAG THE AGENTS INTO THE DOMAIN so they appear in Discover:
     Genie Agents support the certification tag and domain tags. Apply
     `Acme Mutual P&C` (and the matching subdomain) from each agent's page,
     or via the Discover domain page's "Add to Domain".

Sanity check before any demo — ask the Actuarial agent:
    "What was our loss ratio for Commercial General Liability, accident year 2025?"
  It must answer on an ULTIMATE basis AND say why. Then ask the Raw agent the same
  question: it should return something materially wrong. That contrast is the demo.
================================================================================
""")
