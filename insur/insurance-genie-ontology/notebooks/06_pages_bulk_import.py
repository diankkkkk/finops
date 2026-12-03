# Databricks notebook source
# MAGIC %md
# MAGIC # U6 — Genie Ontology Pages: authoring & bulk import
# MAGIC
# MAGIC **Acme Mutual P&C Genie Ontology demo** · ontology component group **O10–O12**
# MAGIC
# MAGIC ## Read this first: why this notebook does not call a Pages API
# MAGIC
# MAGIC Pages are Beta and have **no programmatic create surface**. Verified three independent ways on
# MAGIC 2026-09-22, *after* the Pages Beta preview was enabled on this account:
# MAGIC
# MAGIC | Surface | Result |
# MAGIC | --- | --- |
# MAGIC | REST — ~40 candidate paths under `/api/2.0/*` and `/ajax-api/2.0/*` | all `404`. `/api/2.0/domains/pages` returns `Domain not found: pages`, proving `/domains/{id}` is the only route the domains service owns |
# MAGIC | Databricks CLI v1.17.0 | a `domains` command group exists; there is no `pages` group |
# MAGIC | Databricks Python SDK 0.140.0 | ships `domains`, `dataclassification`, `tags` services — no pages/semantics service |
# MAGIC
# MAGIC The documented authoring paths are both UI-driven: hand-authoring in the Page editor, or
# MAGIC **Genie Code → Bulk import pages**, which reads source material you attach, extracts terms, and
# MAGIC returns proposed Pages for review. See `docs.databricks.com/aws/en/uc-semantics/pages`.
# MAGIC
# MAGIC ## So what this notebook actually does
# MAGIC
# MAGIC It does every part of the job except the final click, and it makes that click as close to
# MAGIC one-pass-correct as possible:
# MAGIC
# MAGIC 1. **Holds the glossary as governed data** — all Pages defined once, in `PAGES` below.
# MAGIC 2. **Validates** — required fields, synonym collisions across Pages, subdomain values, and a
# MAGIC    PII/secret scan (Pages are stored in plain text and replicated globally — see the warning in the
# MAGIC    Databricks docs; this check is not optional).
# MAGIC 3. **Resolves related assets against live Unity Catalog** — so every `@`-mention we ask Genie Code to
# MAGIC    make points at an object that actually exists, and we get told now if one is missing.
# MAGIC 4. **Writes `ontology_pages`** — a Delta table the demo app reads for its Pages gallery, so the app
# MAGIC    and the real Pages never drift.
# MAGIC 5. **Renders the bulk-import source material** to a UC Volume in the two shapes Genie Code accepts:
# MAGIC    one consolidated glossary document, and one file per term.
# MAGIC 6. **Re-probes the API** and prints a ready-to-run creation path that stays dormant until the day an
# MAGIC    endpoint appears. When it does, flip `ATTEMPT_API_CREATE` and this notebook becomes a real
# MAGIC    bulk importer with no rewrite.
# MAGIC
# MAGIC **Human step (~2 min):** Discover → Pages → Create page → Genie Code pane → **Bulk import pages** →
# MAGIC attach the Volume files this notebook wrote → review → create as drafts → publish.
# MAGIC Full walkthrough printed by the last cell.

# COMMAND ----------

# MAGIC %md ## Configuration

# COMMAND ----------

dbutils.widgets.text("catalog", "")
dbutils.widgets.text("schema", "")
dbutils.widgets.text("volume_name", "ontology_sources")
dbutils.widgets.text("raw_prefix", "raw_")
dbutils.widgets.text("parent_domain_tag", "Acme Mutual")
dbutils.widgets.text("subdomain_prefix", "P&C")

CATALOG = dbutils.widgets.get("catalog")
SCHEMA = dbutils.widgets.get("schema")
VOLUME = dbutils.widgets.get("volume_name")
RAW_PREFIX = dbutils.widgets.get("raw_prefix")
VOLUME_SUBDIR = "pages"

import re

def _q(name: str) -> str:
    """Quote a Unity Catalog identifier only when it needs it (e.g. a hyphen)."""
    return name if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", name) else f"`{name}`"

if not CATALOG or not SCHEMA:
    raise ValueError("The `catalog` and `schema` widgets are required (the bundle variables supply them).")
if not RAW_PREFIX:
    raise ValueError("`raw_prefix` must not be empty: it is what keeps the ungoverned twin apart from the governed tables.")
FQ = f"{_q(CATALOG)}.{_q(SCHEMA)}"

# Attaches to the SHARED `Acme Mutual` parent domain (notebook 05 creates it if missing), with subdomains
# namespaced `Acme Mutual/P&C <name>` (ADR-0008). A bare `Acme Mutual/Claims` would squat a name that an
# annuities or claims-operations demo has an equal claim to. Same parameters as notebook 05, so they agree.
PARENT_TAG = dbutils.widgets.get("parent_domain_tag")
SUB_PREFIX = dbutils.widgets.get("subdomain_prefix")

def SUB(name: str) -> str:
    """Subdomain tag key. A subdomain is literally the governed tag `{parent}/{name}`."""
    return f"{PARENT_TAG}/{SUB_PREFIX} {name}"

# Four subdomains, not five: domains are a scarce shared account resource, and Commercial Lines folds
# into Actuarial because the long-tail rule it carries IS the loss-ratio basis rule.
SUBDOMAINS = [SUB(n) for n in ("Underwriting", "Claims", "Actuarial", "Reinsurance")]
DOMAIN_TAG = PARENT_TAG   # retained so existing references keep working

# Flip to True only once a Pages create API exists. See the probe cell near the end.
ATTEMPT_API_CREATE = False

VOL_PATH = f"/Volumes/{CATALOG}/{SCHEMA}/{VOLUME}/{VOLUME_SUBDIR}"

# The schema is provisioned outside this demo; fail clearly rather than create one.
try:
    spark.sql(f"DESCRIBE SCHEMA {FQ}")
except Exception as e:
    raise ValueError(f"Schema {FQ} does not exist or is not visible to this run. "
                     "It is provisioned outside the demo; create or request it first.") from e
spark.sql(f"CREATE VOLUME IF NOT EXISTS {FQ}.{_q(VOLUME)}")
dbutils.fs.mkdirs(VOL_PATH)
print(f"Volume target: {VOL_PATH}")

# COMMAND ----------

# MAGIC %md
# MAGIC ## The glossary
# MAGIC
# MAGIC Each entry becomes one Page. Fields map 1:1 onto the Page schema documented at
# MAGIC `docs.databricks.com/aws/en/uc-semantics/pages`: `Domain`, `Owner`, `Synonyms`, `Description`,
# MAGIC `Page body`, `Related assets`, `Sources`.
# MAGIC
# MAGIC Two authoring rules, both load-bearing for the demo:
# MAGIC
# MAGIC - **A Page must earn its place.** Every entry here maps to a falsification test —
# MAGIC   remove the Page and a specific demo answer degrades. Pages that merely restate a column name are noise; they dilute retrieval.
# MAGIC - **Say which basis is authoritative.** The demo's whole argument is that "loss ratio" is ambiguous
# MAGIC   until someone governs it. A Page that lists definitions without naming the default resolves nothing.

# COMMAND ----------

PAGES = [
    # ---------------------------------------------------------------- the master page
    {
        "term": "Loss Ratio",
        "synonyms": ["LR", "loss ratio", "booked loss ratio", "LR%"],
        "subdomain": SUB("Actuarial"),
        "description": (
            "Losses as a percentage of earned premium. Acme Mutual P&C reports six distinct loss ratios; "
            "'loss ratio' alone is not a well-formed request until a basis is named."
        ),
        "body": """
## Definition

Loss ratio = losses ÷ **earned** premium, expressed as a percentage. Never written premium — see
@Earned Premium vs Written Premium.

## This term is ambiguous by itself

A loss ratio is only defined once you fix **six** independent choices. The same book of business
reports anywhere from the high 50s to the low 80s depending on how these are set — and every one of
those numbers is defensible:

| Choice | Options | Our default |
| --- | --- | --- |
| Numerator | paid · case-incurred · incurred + IBNR · ultimate | **ultimate** for long-tail, **case-incurred** for short-tail |
| LAE treatment | excluded · + ALAE · + ALAE + ULAE | **+ ALAE** (see @Loss Adjustment Expense) |
| Reinsurance | gross · net of ceded | **gross**, unless the question says net (see @Gross vs Net of Reinsurance) |
| Time basis | accident year · calendar year · policy year · report year | **accident year** (see @Accident Year vs Calendar Year) |
| Catastrophe treatment | all-in · ex-cat · ex-cat and ex-large-loss | **all-in**, with ex-cat reported alongside |
| Denominator | earned · written · in-force premium | **earned** |

## The governed default

When a request does not name a basis, the authoritative answer is **all-in, gross, accident-year,
case-incurred + ALAE loss ratio on earned premium** — except for long-tail Commercial lines
(General Liability, Workers Compensation), which are reported on an **ultimate** basis because
case-incurred at 12 months is not yet meaningful. See @Ultimate Loss Ratio and
@Loss Development Factor.

## How to get the number

Use the `@mv_loss_ratio` metric view. Each basis is a **separately named measure** —
`paid_lr`, `incurred_lr`, `ultimate_lr`, `net_lr`, `ex_cat_lr`, `loss_and_lae_ratio` — so the
ambiguity above is resolved by construction rather than by convention. Do not compute a loss ratio
by dividing two columns from the base tables; that route silently skips the basis decision.

## Common error

Comparing a **paid** loss ratio on a long-tail line against an **incurred** loss ratio on a
short-tail line and concluding the long-tail line is more profitable. At 12 months of development,
Commercial General Liability has paid out roughly a fifth of what it will ultimately pay. Auto
physical damage is nearly fully paid. The comparison is meaningless without a common basis.
""",
        "related_assets": ["mv_loss_ratio", "mv_combined_ratio", "gld_fact_underwriting_result_monthly"],
        "sources": ["mv_loss_ratio"],
    },
    {
        "term": "Paid Loss Ratio",
        "synonyms": ["paid LR", "paid loss ratio", "cash loss ratio"],
        "subdomain": SUB("Actuarial"),
        "description": "Loss ratio using only cash actually paid out, with no reserves. Understates immature periods.",
        "body": """
## Definition

Paid losses ÷ earned premium. Counts only money out the door. Excludes @Case Reserve and @IBNR.

## When it is the right measure

Cash-flow and liquidity work, reinsurance recovery timing, and reconciling to the general ledger.

## When it misleads

For any period that is not fully developed, and for any long-tail line, paid loss ratio is
**structurally too low** — not wrong, just incomplete. It rises for years after the period closes
purely through payment timing, with no change in underlying experience.

Measure: `paid_lr` on `@mv_loss_ratio`. Pair it with `incurred_lr` whenever the audience might read
it as profitability.
""",
        "related_assets": ["mv_loss_ratio", "mv_reserve_development"],
        "sources": ["mv_loss_ratio"],
    },
    {
        "term": "Incurred Loss Ratio",
        "synonyms": ["incurred LR", "case incurred loss ratio", "reported loss ratio"],
        "subdomain": SUB("Actuarial"),
        "description": "Paid losses plus case reserves, over earned premium. The default basis for short-tail lines.",
        "body": """
## Definition

(Paid losses + @Case Reserve) ÷ earned premium. Also called *case-incurred* or *reported*. Reflects
everything adjusters know about claims already reported; excludes @IBNR.

## Why it is our short-tail default

For Personal Auto physical damage and most Homeowners property claims, claims are reported and
settled quickly, so case-incurred is close to ultimate within a few quarters.

## What it still misses

Claims that have happened but are not yet reported, and future development on known claims. On
long-tail Commercial lines that gap is large and persistent — use @Ultimate Loss Ratio there.

## Reading a rising incurred loss ratio

If `paid_lr` is flat while `incurred_lr` climbs, adjusters are **strengthening case reserves** on
known claims. That is a genuine deterioration signal and it shows up here months before it shows up
in paid. See @Reserve Strengthening.

Measure: `incurred_lr` on `@mv_loss_ratio`.
""",
        "related_assets": ["mv_loss_ratio", "mv_reserve_development", "mv_claims_performance"],
        "sources": ["mv_loss_ratio"],
    },
    {
        "term": "Ultimate Loss Ratio",
        "synonyms": ["ultimate LR", "projected loss ratio", "developed loss ratio", "a priori loss ratio"],
        "subdomain": SUB("Actuarial"),
        "description": "Projected final loss ratio once every claim in the period is closed. The only fair basis for long-tail lines.",
        "body": """
## Definition

(Paid + @Case Reserve + @IBNR) ÷ earned premium — equivalently, case-incurred losses developed to
ultimate using @Loss Development Factor, then divided by earned premium.

## Why long-tail lines require it

Commercial General Liability and Workers Compensation pay out over five to seven years. A GL
accident year at 12 months of maturity has paid roughly 20% of its ultimate loss. Judging that year
on a paid or even case-incurred basis makes a bad year look excellent.

This is the single largest source of loss-ratio misreading at a multi-line carrier, and it is the
question the Maturity Ladder demo is built around.

## It is an estimate

Ultimate loss ratio carries estimation uncertainty and moves as development emerges. It is the best
available view of a period's true cost — not a fact. Always label it as projected.

Measure: `ultimate_lr` on `@mv_loss_ratio`. Development factors in `@mv_reserve_development`.
""",
        "related_assets": ["mv_loss_ratio", "mv_reserve_development", "gld_fact_loss_triangle"],
        "sources": ["mv_reserve_development"],
    },
    {
        "term": "Loss and LAE Ratio",
        "synonyms": ["loss & LAE ratio", "loss and expense ratio", "L&LAE"],
        "subdomain": SUB("Actuarial"),
        "description": "Loss ratio including loss adjustment expense. Higher than the pure loss ratio by roughly the LAE load.",
        "body": """
## Definition

(Losses + @Loss Adjustment Expense) ÷ earned premium, where LAE includes ALAE and, in the fuller
form, ULAE.

## Why it exists separately

Quoting a pure loss ratio against a competitor's loss-and-LAE ratio understates our expense by the
LAE load. Liability lines carry materially heavier LAE than property lines because of legal defence
cost, so the gap between the two ratios is itself line-dependent.

Measure: `loss_and_lae_ratio` on `@mv_loss_ratio`. Feeds @Combined Ratio.
""",
        "related_assets": ["mv_loss_ratio", "mv_combined_ratio"],
        "sources": ["mv_loss_ratio"],
    },
    # ---------------------------------------------------------------- time bases
    {
        "term": "Accident Year vs Calendar Year",
        "synonyms": ["AY", "CY", "accident year", "calendar year", "accident year basis"],
        "subdomain": SUB("Actuarial"),
        "description": "Two ways to assign a loss to a period. Accident year follows when the loss occurred; calendar year follows when it was booked.",
        "body": """
## The distinction

- **Accident year (AY)** groups losses by the date the loss **occurred**, regardless of when it was
  reported, paid, or re-reserved. Answers *"how good was the business we wrote and exposed in that year?"*
- **Calendar year (CY)** groups every transaction **booked** in the period, including reserve changes
  on losses from earlier accident years. Answers *"what hit the P&L this year?"*

Both are correct. They answer different questions and they are not comparable to each other.

## Why the difference can be dramatic

A reserve strengthening on accident year 2023, booked in 2025, lands in **CY2025** and in **AY2023**.
CY2025 looks worse; AY2025 is untouched. An underwriting leader reading CY and an actuary reading AY
will disagree about the same book, and both will be right.

The same effect runs through catastrophes: a single large @Catastrophe Loss inflates the calendar
year it is booked in, while accident-year ex-cat results show the underlying book was fine.

## Our convention

Underwriting and actuarial performance is reported on **accident year**. Financial and statutory
reporting is **calendar year**. When a request does not say, assume accident year and label it.

Dimensions: `accident_year`, `accident_quarter`, `calendar_year`, `calendar_month` on
`@mv_loss_ratio`. Never mix an AY numerator with a CY denominator.
""",
        "related_assets": ["mv_loss_ratio", "gld_fact_underwriting_result_monthly", "gld_fact_loss_transaction"],
        "sources": ["mv_loss_ratio"],
    },
    {
        "term": "Policy Year",
        "synonyms": ["PY", "policy year", "underwriting year", "treaty year"],
        "subdomain": SUB("Actuarial"),
        "description": "Groups premium and losses by the policy's effective date. Standard for reinsurance and Commercial Lines pricing.",
        "body": """
## Definition

All premium and all losses are attributed to the year the **policy incepted**. A policy effective
2025-07-01 contributes its full term — and every loss under it — to policy year 2025, including
losses that occur in 2026.

## Why it exists

It is the only basis that matches losses to the exact rate level and terms that were sold. That makes
it the natural basis for rate adequacy and for reinsurance treaties, which attach by policy inception.

## Trade-off

Policy year takes longest to mature — a 12-month policy year is not fully earned until 24 months
after inception, before development even begins. Slowest signal, cleanest attribution.

Dimension: `policy_year` on `@mv_loss_ratio` and `@mv_underwriting_performance`.
""",
        "related_assets": ["mv_underwriting_performance", "mv_loss_ratio"],
        "sources": ["mv_underwriting_performance"],
    },
    # ---------------------------------------------------------------- premium & exposure
    {
        "term": "Earned Premium vs Written Premium",
        "synonyms": ["EP", "WP", "earned premium", "written premium", "NEP", "NWP", "DWP"],
        "subdomain": SUB("Underwriting"),
        "description": "Written premium is what was sold; earned premium is the portion whose coverage period has elapsed. Loss ratio always uses earned.",
        "body": """
## The distinction

- **Written premium** is recognized in full when the policy is bound or renewed. A measure of *sales*.
- **Earned premium** recognizes premium pro rata as coverage elapses. A 12-month policy written
  2025-10-01 for $1,200 is $1,200 written in 2025 but only **$300 earned** in 2025.

## Why loss ratio must use earned

Losses only occur while coverage is in force. Dividing losses by written premium mismatches numerator
and denominator, and the error scales with growth: a fast-growing book shows an **artificially low**
loss ratio on a written basis. This is one of the most common errors in ungoverned analysis, and it is
exactly what rung 0 of the Maturity Ladder demonstrates.

## Growth distortion

In a growing book, written > earned; in a shrinking book, earned > written. The ratio of the two is a
growth signal in its own right.

Measures: `written_premium`, `earned_premium` on `@mv_underwriting_performance`. The loss ratio
denominator is always `earned_premium`.
""",
        "related_assets": ["mv_underwriting_performance", "mv_loss_ratio", "gld_fact_premium_earned_monthly"],
        "sources": ["mv_underwriting_performance"],
    },
    {
        "term": "Earned Exposure",
        "synonyms": ["earned car years", "earned house years", "earned payroll", "exposure units", "earned exposure", "car year", "house year"],
        "subdomain": SUB("Underwriting"),
        "description": "The volume of risk actually carried, pro-rated over time. The correct denominator for frequency and pure premium — never policy count.",
        "body": """
## Definition

Exposure measured in the natural unit of each line, pro-rated for the fraction of the period the
coverage was in force:

| Line of business | Exposure unit |
| --- | --- |
| Personal Auto | earned **car years** (one vehicle insured for one year) |
| Homeowners | earned **house years** |
| Farm & Ag | earned farm-policy years; insured acres for crop exposure |
| Commercial — Workers Comp | earned **payroll** (per $100) |
| Commercial — General Liability | earned payroll or receipts, per exposure basis |

## Why not policy count

A policy insuring three vehicles for six months is 1 policy but **1.5 car years**. Using policy count
as a denominator conflates growth in policy size with growth in risk, and makes @Frequency
uninterpretable across segments with different vehicles-per-policy.

## Where it comes from

`slv_exposure_earned` is built at policy-term × month grain precisely so exposure is correctly
pro-rated rather than approximated. Measures: `earned_exposure`, `earned_car_years`,
`earned_house_years`, `earned_payroll_hundreds` on `@mv_underwriting_performance`.
""",
        "related_assets": ["mv_underwriting_performance", "slv_exposure_earned", "mv_claims_performance"],
        "sources": ["slv_exposure_earned"],
    },
    {
        "term": "Rate Change",
        "synonyms": ["rate change", "written rate change", "earned rate change", "rate level", "rate action"],
        "subdomain": SUB("Underwriting"),
        "description": "The average change in price for the same risk. Written rate change leads earned rate change by roughly half a policy term.",
        "body": """
## Definition

The percentage change in premium for an **identical** risk between two points in time. Isolating rate
means holding exposure, mix, and coverage constant — a premium increase driven by insuring more cars
is not a rate change.

## Written vs earned rate change

- **Written** rate change applies at the moment a policy is written or renewed.
- **Earned** rate change is what has flowed into @Earned Premium vs Written Premium.

Earned lags written by roughly half a policy term for a uniformly distributed 12-month book. When
rate is rising, the earned rate change — and therefore the loss-ratio benefit — arrives materially
later than the written rate change suggests. Reading a written rate increase as immediate loss-ratio
relief is a standard error.

Measures: `written_rate_change_pct`, `earned_rate_change_pct` on `@mv_underwriting_performance`.
""",
        "related_assets": ["mv_underwriting_performance", "mv_loss_ratio"],
        "sources": ["mv_underwriting_performance"],
    },
    {
        "term": "Retention and Persistency",
        "synonyms": ["retention", "persistency", "renewal rate", "policy retention", "PIF retention"],
        "subdomain": SUB("Underwriting"),
        "description": "Retention is the share of policies up for renewal that renew. Persistency is the premium-weighted equivalent — the two can move opposite ways.",
        "body": """
## Two different measures

- **Retention** — policy count renewed ÷ policy count available to renew.
- **Persistency** — premium retained ÷ premium available to renew.

## Why the gap matters

If large policies leave and small ones stay, retention looks healthy while persistency falls. Quoting
retention alone hides that the book is shrinking in premium. Report both, or say which one you mean.

## Interaction with rate

Retention falls as @Rate Change rises. A retention decline during a rate action is expected; the
question is whether the business that left was the business we wanted to keep. Segment retention by
tier and by loss ratio before drawing a conclusion.

Measures: `policy_retention_rate`, `premium_persistency_rate` on `@mv_underwriting_performance`.
""",
        "related_assets": ["mv_underwriting_performance"],
        "sources": ["mv_underwriting_performance"],
    },
    # ---------------------------------------------------------------- reserves
    {
        "term": "Case Reserve",
        "synonyms": ["case reserve", "case reserves", "outstanding reserve", "adjuster reserve", "O/S"],
        "subdomain": SUB("Claims"),
        "description": "The adjuster's estimate of remaining payment on a specific reported claim. Claim-level, and it moves as facts emerge.",
        "body": """
## Definition

For each **reported** claim, the estimated amount still to be paid. Set and revised by the adjuster
as facts develop. Case-incurred = paid to date + case reserve.

## What it is not

Case reserve covers only **known** claims. Claims that occurred but have not been reported are
@IBNR and are never in a case reserve.

## Reserve strengthening and weakening

An increase in case reserves without new payments is **strengthening**. It is the earliest reliable
signal that a segment is deteriorating, and it appears in @Incurred Loss Ratio while
@Paid Loss Ratio stays flat. Social inflation in bodily injury litigation typically shows up here
first.

Measures: `case_reserve`, `case_incurred` on `@mv_claims_performance`; transaction-level history in
`@gld_fact_loss_transaction`.
""",
        "related_assets": ["mv_claims_performance", "mv_reserve_development", "gld_fact_loss_transaction"],
        "sources": ["mv_claims_performance"],
    },
    {
        "term": "IBNR",
        "synonyms": ["IBNR", "incurred but not reported", "bulk reserve", "IBNER", "pure IBNR"],
        "subdomain": SUB("Actuarial"),
        "description": "Actuarial reserve for losses that have occurred but are not yet in the claim system, plus future development on known claims.",
        "body": """
## Definition

An actuarially estimated reserve, held in aggregate rather than per claim, covering:

1. **Pure IBNR** — losses that have occurred but have not yet been reported.
2. **IBNER** (incurred but not enough reported) — expected future development on claims already known.

## Why it is not claim-level

By construction, nobody knows which claims these are. IBNR is estimated at segment level from
historical reporting and development patterns, usually via @Loss Development Factor applied to
case-incurred losses.

## Where it shows up

Case-incurred + IBNR = ultimate loss, the numerator of @Ultimate Loss Ratio. IBNR is largest for
long-tail Commercial liability lines at early maturities and small for short-tail property.

Measures: `ibnr`, `ultimate_loss` on `@mv_reserve_development`.

**Scope note:** the IBNR in this demo is generated from plausible development patterns for
illustration. It is not a reserve estimate and carries no actuarial opinion.
""",
        "related_assets": ["mv_reserve_development", "gld_fact_loss_triangle", "mv_loss_ratio"],
        "sources": ["mv_reserve_development"],
    },
    {
        "term": "Loss Development Factor",
        "synonyms": ["LDF", "loss development factor", "age-to-age factor", "link ratio", "development factor", "ATA"],
        "subdomain": SUB("Actuarial"),
        "description": "The multiplier that grows losses at a given maturity toward their ultimate value. Derived from loss triangles.",
        "body": """
## Definition

An **age-to-age** factor is the ratio of cumulative losses at one maturity to the previous maturity —
for example 24 months ÷ 12 months. Multiplying the remaining age-to-age factors together gives an
**age-to-ultimate** factor, which converts case-incurred losses at today's maturity into an estimate
of ultimate loss.

## Reading them

Age-to-age factors are normally **greater than 1.0** and decline toward 1.0 as a period matures. A
factor below 1.0 means losses developed downward — possible after a large claim closes for less than
reserved, but persistent sub-1.0 factors mean over-reserving or a data problem.

## Line dependence

This is where short-tail and long-tail diverge sharply. Auto physical damage is close to fully
developed at 12 months, so its 12-to-ultimate factor is near 1.0. Commercial General Liability at 12
months may carry a factor above 4, which is precisely why @Paid Loss Ratio on a young GL accident
year is so misleading.

Source: `@gld_fact_loss_triangle` at accident period × development age. Measures `ldf_age_to_age`,
`ldf_age_to_ultimate` on `@mv_reserve_development`.

**Scope note:** illustrative factors from synthetic development patterns. Not a reserving analysis.
""",
        "related_assets": ["mv_reserve_development", "gld_fact_loss_triangle"],
        "sources": ["gld_fact_loss_triangle"],
    },
    {
        "term": "Reserve Strengthening",
        "synonyms": ["reserve strengthening", "adverse development", "reserve charge", "unfavorable development", "reserve weakening", "favorable development"],
        "subdomain": SUB("Actuarial"),
        "description": "An increase in held reserves for prior periods. Lands in the calendar year booked and the accident year it belongs to.",
        "body": """
## Definition

Increasing reserves on losses from an earlier period because they are now expected to cost more.
Also called **adverse development**. The reverse — releasing reserves — is weakening or favorable
development.

## Where it lands

A 2025 strengthening on accident year 2023 hits **CY2025** and **AY2023**. This is the clearest
practical reason @Accident Year vs Calendar Year matters: the calendar year takes the charge, the
accident year takes the truth.

## How to detect it early

Watch `paid_lr` against `incurred_lr` by accident-year cohort over successive valuations. Flat paid
with rising incurred means case reserves are being strengthened on known claims — see @Case Reserve.
In this demo, Personal Auto bodily injury in three states shows exactly this pattern.

Measures: `incurred_lr` by `valuation_period` on `@mv_reserve_development`.
""",
        "related_assets": ["mv_reserve_development", "mv_loss_ratio", "mv_claims_performance"],
        "sources": ["mv_reserve_development"],
    },
    # ---------------------------------------------------------------- claims
    {
        "term": "Frequency",
        "synonyms": ["frequency", "claim frequency", "claims frequency", "freq", "claim rate"],
        "subdomain": SUB("Claims"),
        "description": "Claims per unit of earned exposure. Must use earned exposure, not policy count.",
        "body": """
## Definition

Claim count ÷ @Earned Exposure. Conventionally expressed per 100 or per 1,000 exposure units.

## Denominator discipline

Frequency per **policy** is not comparable across segments whose policies differ in size. A
three-vehicle auto policy carries roughly three times the claim opportunity of a one-vehicle policy.
Always use earned car years, house years, or earned payroll.

## Numerator discipline

Decide and state whether the count includes claims closed without payment. Reported frequency and
paid frequency differ materially on liability lines, where a meaningful share of reported claims
close at zero. See @Closed Without Payment.

Identity worth remembering: @Pure Premium = frequency × @Severity.

Measure: `claim_frequency` on `@mv_claims_performance`.
""",
        "related_assets": ["mv_claims_performance", "mv_underwriting_performance"],
        "sources": ["mv_claims_performance"],
    },
    {
        "term": "Severity",
        "synonyms": ["severity", "average claim size", "claim severity", "avg severity", "sev"],
        "subdomain": SUB("Claims"),
        "description": "Average cost per claim. Highly sensitive to the basis chosen and to whether catastrophes and zero-payment claims are included.",
        "body": """
## Definition

Losses ÷ claim count. Requires two decisions before it means anything:

1. **Which losses** — paid, case-incurred, or ultimate. Severity on a paid basis is understated for
   immature periods, exactly as in @Paid Loss Ratio.
2. **Which claims** — all reported claims, or only those that closed with payment. Including
   zero-payment closures drags average severity down and mixes two different phenomena.

## Distribution, not average

Claim severity is strongly right-skewed. A mean is dominated by a handful of large losses, so a
single average severity can move sharply on one claim. Report a median or a trimmed severity
alongside it, and check @Large Loss Threshold and @Catastrophe Loss before interpreting a jump.

Measures: `severity_paid`, `severity_incurred`, `severity_cwp` on `@mv_claims_performance`.
""",
        "related_assets": ["mv_claims_performance"],
        "sources": ["mv_claims_performance"],
    },
    {
        "term": "Pure Premium",
        "synonyms": ["pure premium", "loss cost", "burning cost", "expected loss cost"],
        "subdomain": SUB("Actuarial"),
        "description": "Expected loss per unit of exposure — frequency times severity. The loss component of price, before expense and profit.",
        "body": """
## Definition

Pure premium = losses ÷ @Earned Exposure = @Frequency × @Severity.

## Why it is useful

It removes price from the picture. A loss ratio blends loss experience with rate adequacy; pure
premium isolates loss experience alone. When a loss ratio deteriorates, pure premium tells you
whether losses rose or whether rate fell behind.

## In pricing

Pure premium is the starting point of a rate indication: load it for @Loss Adjustment Expense,
underwriting expense, and profit to reach an indicated rate. This demo does not produce rate
indications — see the scope note in @Loss Ratio.

Measure: `pure_premium` on `@mv_claims_performance`.
""",
        "related_assets": ["mv_claims_performance", "mv_underwriting_performance"],
        "sources": ["mv_claims_performance"],
    },
    {
        "term": "Closed Without Payment",
        "synonyms": ["CWP", "closed without payment", "closed with payment", "CWOP", "zero payment claim", "denied claim"],
        "subdomain": SUB("Claims"),
        "description": "A reported claim closed with no indemnity paid. Its share shapes both frequency and severity.",
        "body": """
## Definition

A claim that was reported, handled, and closed with **zero** indemnity payment — no coverage, below
deductible, withdrawn, or denied. Note that a CWP claim can still carry @Loss Adjustment Expense:
investigating and denying a claim costs money.

## Why it matters to other measures

- Including CWP claims in the @Frequency numerator raises frequency and lowers @Severity.
- Excluding them raises severity and makes it comparable to a claims-department view.

Neither is wrong; they must not be mixed within one comparison.

## As a signal

A rising CWP share can mean tightening claims discipline, or a rise in non-meritorious reporting, or
a coverage change working through the book. It is not by itself good or bad.

Measures: `closed_with_payment_ratio`, `cwp_claim_count` on `@mv_claims_performance`.
""",
        "related_assets": ["mv_claims_performance"],
        "sources": ["mv_claims_performance"],
    },
    {
        "term": "Loss Adjustment Expense",
        "synonyms": ["LAE", "ALAE", "ULAE", "allocated loss adjustment expense", "unallocated loss adjustment expense", "DCC", "A&O"],
        "subdomain": SUB("Claims"),
        "description": "The cost of investigating, defending, and settling claims. ALAE attaches to a specific claim; ULAE does not.",
        "body": """
## The two kinds

- **ALAE — allocated.** Assignable to a specific claim: outside counsel, independent adjusters,
  experts, court costs, surveillance.
- **ULAE — unallocated.** Claims-department overhead that cannot be tied to one claim: staff adjuster
  salaries, systems, management. Allocated to segments by formula, not by claim.

## Why the split matters

ALAE lives at claim grain and can be sliced by peril, state, or litigation status. ULAE cannot —
any ULAE figure at claim grain is an allocation artifact and should not be read as a claim fact.

## Effect on the loss ratio

@Loss and LAE Ratio includes LAE; @Loss Ratio on its own does not. Liability lines carry
substantially heavier ALAE than property lines because of defence cost, so the gap between the two
ratios varies by line and is not a constant load.

Measures: `alae_paid`, `ulae_allocated`, `loss_and_lae_ratio` on `@mv_loss_ratio` and
`@mv_claims_performance`.
""",
        "related_assets": ["mv_loss_ratio", "mv_claims_performance"],
        "sources": ["mv_claims_performance"],
    },
    {
        "term": "Subrogation and Salvage",
        "synonyms": ["subrogation", "salvage", "subro", "recoveries", "S&S", "net of recoveries"],
        "subdomain": SUB("Claims"),
        "description": "Amounts recovered after paying a claim — from a liable third party (subrogation) or by selling damaged property (salvage).",
        "body": """
## The two kinds

- **Subrogation** — recovery from the party actually at fault, or their insurer, after we have paid
  our insured.
- **Salvage** — proceeds from disposing of damaged property we took title to, most commonly a
  total-loss vehicle.

## Effect on losses

Recoveries reduce net losses. Whether a loss figure is **gross or net of recoveries** is a reporting
decision that must be stated, in the same way as @Gross vs Net of Reinsurance. A loss ratio quoted
net of recoveries against one quoted gross is not a like-for-like comparison.

## Timing

Recoveries arrive well after payment, often quarters later. In an immature period, recovery credit is
understated, which understates the benefit in the same direction that @Paid Loss Ratio understates
cost.

Measures: `subrogation_recovered`, `salvage_recovered`, `net_paid_loss` on `@mv_claims_performance`.
Our default loss figures are **before** recoveries unless the measure name says otherwise.
""",
        "related_assets": ["mv_claims_performance", "gld_fact_loss_transaction"],
        "sources": ["mv_claims_performance"],
    },
    {
        "term": "Reopened Claim",
        "synonyms": ["reopened claim", "reopen", "claim reopening", "reopen rate"],
        "subdomain": SUB("Claims"),
        "description": "A closed claim returned to open status. Distorts claim counts and closure rates if counted twice.",
        "body": """
## Definition

A claim previously closed that is reopened because new information, further treatment, or litigation
emerged.

## Counting rule

A reopened claim is **one claim**, not two. Counting each open event separately inflates claim counts,
depresses @Severity, and overstates @Frequency. Our claim counts are distinct claim identifiers.

## As a signal

A rising reopen rate can indicate premature closure, which flatters closure-rate metrics while
degrading outcomes and ultimately raising @Case Reserve. Read closure rate and reopen rate together
or neither.

Measures: `reopen_rate`, `claim_closure_rate` on `@mv_claims_performance`.
""",
        "related_assets": ["mv_claims_performance"],
        "sources": ["mv_claims_performance"],
    },
    # ---------------------------------------------------------------- catastrophe & large loss
    {
        "term": "Catastrophe Loss",
        "synonyms": ["cat loss", "catastrophe", "CAT", "cat event", "PCS event", "catastrophe losses"],
        "subdomain": SUB("Actuarial"),
        "description": "Losses from a designated catastrophe event. Separated from non-cat results because cat is volatile and priced differently.",
        "body": """
## Definition

Losses arising from an event formally designated a catastrophe — in this demo, an internal cat event
code assigned to a named storm with a defined date range and affected states. Real carriers key off
an industry designation such as a PCS number.

## Why it is always shown separately

Catastrophe loss is high-severity and low-frequency. A single event can dominate a quarter, so a
blended loss ratio containing a cat event says almost nothing about underlying underwriting quality.
Standard practice is to report all-in **and** ex-cat and let the reader see both.

## The calendar-year interaction

A cat event inflates the @Accident Year vs Calendar Year period it is booked in. In this demo, the
fictional hail event **Storm Corwin** (Q2 2025, Ohio and Texas) pushes Homeowners and Farm calendar-year
loss ratio far above target while accident-year ex-cat results stay near plan. Underwriting looks
broken and is not.

## Interaction with reinsurance

Cat events are exactly what @Gross vs Net of Reinsurance is for. A cat quarter can show a gross loss
ratio above 100% and a net loss ratio near plan.

Measures: `cat_loss`, `ex_cat_lr` on `@mv_loss_ratio`; dimension `cat_event_code`. Distinct from
@Large Loss Threshold — a large single-risk fire is not a catastrophe.
""",
        "related_assets": ["mv_loss_ratio", "gld_dim_cat_event", "gld_fact_loss_transaction"],
        "sources": ["mv_loss_ratio"],
    },
    {
        "term": "Large Loss Threshold",
        "synonyms": ["large loss", "large loss threshold", "shock loss", "excess loss", "capped loss"],
        "subdomain": SUB("Actuarial"),
        "description": "The dollar level above which a single claim is analysed separately so it does not distort segment averages.",
        "body": """
## Definition

A per-claim dollar threshold, set **by line of business**, above which a claim is treated as a large
loss. Losses are often analysed **capped** at the threshold, with the excess portion reviewed
separately.

## Why cap

One severe liability claim can exceed a small segment's entire expected annual loss. Uncapped, that
segment's loss ratio becomes a statement about one claim rather than about the segment.

## Not the same as catastrophe

@Catastrophe Loss is **one event affecting many risks**. A large loss is **one claim on one risk**. A
single large commercial fire is a large loss, not a cat. Conflating them double-counts exclusions and
produces an ex-cat figure that quietly also excludes large losses.

## Threshold discipline

The threshold must be stated with any capped figure, and held constant across compared periods. A
fixed nominal threshold becomes progressively tighter under severity inflation.

Measure: `capped_lr` on `@mv_loss_ratio` (each claim capped at the line's threshold). Dimensions:
`large_loss_threshold` on `@mv_loss_ratio`, and the claim-level flag `is_large_loss` on
`@mv_claims_performance`. The capped and excess amounts are the columns `ay_capped_case_incurred` and
`ay_excess_case_incurred` of `@gld_fact_underwriting_result_monthly`. The threshold by line is held in
`@gld_dim_line_of_business`.
""",
        "related_assets": ["mv_loss_ratio", "mv_claims_performance", "gld_fact_underwriting_result_monthly",
                           "gld_dim_line_of_business"],
        "sources": ["mv_loss_ratio"],
    },
    # ---------------------------------------------------------------- reinsurance
    {
        "term": "Gross vs Net of Reinsurance",
        "synonyms": ["gross", "net", "ceded", "gross of reinsurance", "net of reinsurance", "assumed", "retained"],
        "subdomain": SUB("Reinsurance"),
        "description": "Gross is before ceding risk to reinsurers; net is what Acme Mutual retains. Both are correct and they diverge most exactly when it matters most.",
        "body": """
## The distinction

- **Gross** — all premium and losses before any reinsurance cession. The view of the risk we
  originated.
- **Ceded** — the portion transferred to reinsurers.
- **Net** — gross minus ceded. What we actually retain, and what flows to the bottom line.

## Why both are reported

Gross measures underwriting quality: it is the book we chose to write. Net measures financial
outcome: it is what we keep. A carrier can write a poor gross book and report an acceptable net
result because reinsurance absorbed the difference — and that is important to see, not to hide.

## Where they diverge most

Catastrophe quarters. Excess-of-loss treaties attach precisely at the severities that cat events
produce. In this demo, a Farm & Ag cat quarter shows a gross loss ratio above 100% and a net loss
ratio near plan. Both figures are correct. They belong in different conversations, and mixing them is
how the same quarter gets described two incompatible ways in one meeting.

## Our convention

Loss ratios default to **gross** unless the measure name says net. `net_lr` on `@mv_loss_ratio` is
the net basis. Always label which one you are quoting.

Measures: `gross_earned_premium`, `ceded_premium`, `net_earned_premium`, `ceded_loss`, `net_lr`.
Treaty structure in `@gld_dim_reinsurance_treaty`.
""",
        "related_assets": ["mv_loss_ratio", "gld_dim_reinsurance_treaty"],
        "sources": ["mv_loss_ratio"],
    },
    # ---------------------------------------------------------------- results
    {
        "term": "Combined Ratio",
        "synonyms": ["combined ratio", "CR", "combined", "underwriting ratio"],
        "subdomain": SUB("Actuarial"),
        "description": "Loss and LAE ratio plus expense ratio. Below 100% means an underwriting profit before investment income.",
        "body": """
## Definition

Combined ratio = @Loss and LAE Ratio + @Expense Ratio.

Below 100% is an underwriting profit; above 100% is an underwriting loss, which can still be
acceptable overall once investment income on held reserves is counted — particularly on long-tail
lines where reserves are held for years.

## Basis inheritance

Every ambiguity in @Loss Ratio flows straight into combined ratio: accident vs calendar year, gross
vs net, all-in vs ex-cat. A combined ratio quoted without its basis is no better defined than a loss
ratio quoted without one.

## Denominator inconsistency to watch

Statutory convention computes the loss ratio on **earned** premium and the expense ratio on
**written** premium. Our `@mv_combined_ratio` uses earned premium for both components and labels the
result a trade-basis combined ratio. It will not tie exactly to a statutory combined ratio, by design.

Measure: `combined_ratio` on `@mv_combined_ratio`.
""",
        "related_assets": ["mv_combined_ratio", "mv_loss_ratio"],
        "sources": ["mv_combined_ratio"],
    },
    {
        "term": "Expense Ratio",
        "synonyms": ["expense ratio", "underwriting expense ratio", "acquisition ratio", "commission ratio"],
        "subdomain": SUB("Underwriting"),
        "description": "Underwriting expenses over premium. Excludes loss adjustment expense, which belongs to the loss side.",
        "body": """
## Definition

Underwriting expenses ÷ premium. Includes commission, premium tax, and general and administrative
cost. **Excludes** @Loss Adjustment Expense, which sits on the loss side of @Combined Ratio.

## The classification trap

LAE and underwriting expense are both "expense" in ordinary speech, so LAE gets double-counted —
once in @Loss and LAE Ratio and again in the expense ratio — producing a combined ratio that is too
high by the LAE load. This is one of the most common errors in ungoverned P&C reporting.

## Channel dependence

Independent agency business carries higher commission than direct, so expense ratio varies
structurally by distribution channel. Comparing expense ratios across channels without holding
channel mix constant measures the mix, not efficiency.

Measure: `expense_ratio` on `@mv_combined_ratio`; dimension `distribution_channel`.
""",
        "related_assets": ["mv_combined_ratio", "mv_underwriting_performance"],
        "sources": ["mv_combined_ratio"],
    },
]

print(f"{len(PAGES)} Pages defined")

# COMMAND ----------

# MAGIC %md
# MAGIC ## Validation
# MAGIC
# MAGIC Four gates. The PII/secret scan matters most: the Databricks docs warn that Page names,
# MAGIC descriptions, synonyms, and body text are **stored in plain text and may be replicated globally**,
# MAGIC so no PII or regulated data may go into a Page.

# COMMAND ----------

import re
from collections import Counter

errors, warnings = [], []
REQUIRED = ("term", "synonyms", "subdomain", "description", "body")

# Gate 1 — required fields, and Page-body length sanity.
for p in PAGES:
    for f in REQUIRED:
        if not p.get(f):
            errors.append(f"{p.get('term', '<unnamed>')}: missing required field '{f}'")
    if len(p.get("description", "")) > 280:
        errors.append(f"{p['term']}: description is {len(p['description'])} chars (Page subtitle limit is 280)")
    if len(p.get("body", "").strip()) < 200:
        warnings.append(f"{p['term']}: body is very short — a thin Page dilutes retrieval quality")

# Gate 2 — synonym collisions. Two Pages claiming one synonym makes retrieval non-deterministic,
# which would undermine the exact claim this demo makes.
owner_of = {}
for p in PAGES:
    for s in [p["term"]] + p["synonyms"]:
        k = s.strip().lower()
        if k in owner_of and owner_of[k] != p["term"]:
            errors.append(f"synonym collision: '{s}' claimed by both '{owner_of[k]}' and '{p['term']}'")
        owner_of[k] = p["term"]

# Gate 3 — subdomains must be ones we actually create in U5.
for p in PAGES:
    if p["subdomain"] not in SUBDOMAINS:
        errors.append(f"{p['term']}: subdomain '{p['subdomain']}' is not in SUBDOMAINS")

# Gate 4 — PII / secret scan. Pages are plain text and globally replicated.
PII_PATTERNS = {
    "email": r"[\w.+-]+@[\w-]+\.[\w.]+",
    "ssn": r"\b\d{3}-\d{2}-\d{4}\b",
    "phone": r"\b\d{3}[-.]\d{3}[-.]\d{4}\b",
    "credit_card": r"\b(?:\d[ -]*?){13,19}\b",
    "aws_key": r"\bAKIA[0-9A-Z]{16}\b",
    "bearer_token": r"\b(?:dapi|Bearer\s+)[A-Za-z0-9._-]{16,}",
    "private_ip": r"\b(?:10|192\.168|172\.(?:1[6-9]|2\d|3[01]))\.\d{1,3}\.\d{1,3}\b",
}
for p in PAGES:
    blob = " ".join([p["term"], p["description"], p["body"], " ".join(p["synonyms"])])
    for label, pat in PII_PATTERNS.items():
        if re.search(pat, blob):
            errors.append(f"{p['term']}: possible {label} in Page content — Pages are plain text, globally replicated")

print(f"Validated {len(PAGES)} Pages · {len(owner_of)} unique lookup keys "
      f"({len(owner_of) / len(PAGES):.1f} synonyms+term per Page)")
print(f"Distribution by subdomain: {dict(Counter(p['subdomain'].split('/')[-1] for p in PAGES))}")

if warnings:
    print("\nWARNINGS")
    for w in warnings:
        print(f"  ! {w}")
if errors:
    print("\nERRORS")
    for e in errors:
        print(f"  x {e}")
    raise ValueError(f"{len(errors)} validation error(s) — fix PAGES before importing")
print("\nAll gates passed.")

# COMMAND ----------

# MAGIC %md
# MAGIC ## Resolve related assets against live Unity Catalog
# MAGIC
# MAGIC Genie Code's bulk import proposes `Related assets` and `Sources` from the source material, so the
# MAGIC `@mentions` in the Page bodies should name objects that exist. Anything unresolved is reported here
# MAGIC rather than discovered during the review flow.
# MAGIC
# MAGIC Cross-Page `@mentions` (e.g. `@IBNR`) resolve to other Pages, not to UC objects, and are checked
# MAGIC against `PAGES` instead.

# COMMAND ----------

existing = {
    r.tableName.lower()
    for r in spark.sql(f"SHOW TABLES IN {FQ}").collect()
    if not r.tableName.lower().startswith(RAW_PREFIX.lower())
}
try:
    existing |= {
        r.tableName.lower()
        for r in spark.sql(f"SHOW VIEWS IN {FQ}").collect()
        if not r.viewName.lower().startswith(RAW_PREFIX.lower())
    }
except Exception:
    pass

page_terms = {p["term"].lower() for p in PAGES}
missing_uc, missing_pages, resolved = set(), set(), set()

for p in PAGES:
    for a in p.get("related_assets", []) + p.get("sources", []):
        (resolved if a.lower() in existing else missing_uc).add(a)
    for m in re.findall(r"@([A-Z][A-Za-z0-9&/ ]+?)(?=[.,;:\n`]|$)", p["body"]):
        m = m.strip()
        if m.lower().startswith(("mv_", "gld_", "slv_", "dim_", "brz_")):
            continue
        if m.lower() not in page_terms:
            missing_pages.add(m)

print(f"UC assets referenced and present : {len(resolved)}")
if missing_uc:
    print(f"\nUC assets referenced but NOT FOUND in {FQ} ({len(missing_uc)}):")
    for a in sorted(missing_uc):
        print(f"  - {a}")
if missing_pages:
    print(f"\nCross-Page @mentions with no matching Page ({len(missing_pages)}) — fix these, they will "
          f"become dead links in the Page body:")
    for m in sorted(missing_pages):
        print(f"  - @{m}")
if not missing_pages:
    print("\nAll cross-Page @mentions resolve to a defined Page.")

# In the pipeline the gold tables always exist before this task runs (it depends on notebooks 02 and 04), so a
# missing name is a mistake in PAGES, not a timing issue. It used to be reported as "expected until U3/U4 have
# run" and let through, which shipped three table names without their gld_ prefix. A Page that names a table the
# importer cannot find simply loses that link. If you run this notebook on its own, run 02 and 04 first.
if missing_uc:
    raise ValueError(f"{len(missing_uc)} asset name(s) in PAGES do not exist in {FQ}: {sorted(missing_uc)}. "
                     f"Fix the names in PAGES (or run notebooks 02 and 04 first if running this notebook alone).")

# COMMAND ----------

# MAGIC %md
# MAGIC ## Write `ontology_pages`
# MAGIC
# MAGIC The demo app's Pages gallery reads this table, so the app and the real Pages share one source and
# MAGIC cannot drift. `page_url` stays empty until a Pages API can list the live Pages, which is what would let
# MAGIC the app deep-link to them; the app works without it.

# COMMAND ----------

from pyspark.sql import functions as F
from pyspark.sql.types import StructType, StructField, StringType, ArrayType

schema = StructType([
    StructField("term", StringType(), False),
    StructField("synonyms", ArrayType(StringType()), False),
    StructField("domain_tag", StringType(), False),
    StructField("subdomain_tag", StringType(), False),
    StructField("description", StringType(), False),
    StructField("body_md", StringType(), False),
    StructField("related_assets", ArrayType(StringType()), True),
    StructField("sources", ArrayType(StringType()), True),
    StructField("page_url", StringType(), True),
])

rows = [(
    p["term"], p["synonyms"], DOMAIN_TAG, p["subdomain"],
    p["description"], p["body"].strip(),
    p.get("related_assets", []), p.get("sources", []), None,
) for p in PAGES]

(spark.createDataFrame(rows, schema)
    .withColumn("generated_at", F.current_timestamp())
    .write.mode("overwrite").option("overwriteSchema", "true")
    .saveAsTable(f"{FQ}.ontology_pages"))

spark.sql(f"""
COMMENT ON TABLE {FQ}.ontology_pages IS
'Authoritative source for the Acme Mutual P&C Genie Ontology Pages (demo component O10-O12).
Pages have no create API, so this table is the machine-readable source of truth and the demo app
reads it directly. Rendered to bulk-import source material by notebooks/06_pages_bulk_import.py.
Synthetic, illustrative content - not actuarial work product.'
""")

print(f"Wrote {len(rows)} rows to {FQ}.ontology_pages")

# Notebook 05 (which assigns domain tags) runs before this table exists, so tag it here. Non-fatal: the
# tag is a browse aid, not something the Pages content depends on.
try:
    spark.sql(f"ALTER TABLE {FQ}.ontology_pages SET TAGS ('{PARENT_TAG}' = '')")
    print(f"tagged ontology_pages with '{PARENT_TAG}'")
except Exception as e:                                           # noqa: BLE001
    print(f"  could not tag ontology_pages with '{PARENT_TAG}': {str(e)[:160]}")

# COMMAND ----------

# MAGIC %md
# MAGIC ## Render the bulk-import source material
# MAGIC
# MAGIC Two shapes, because they behave differently in the import flow:
# MAGIC
# MAGIC - **`glossary_all.md`** — one consolidated document. Fastest path; Genie Code extracts every term in
# MAGIC   a single pass.
# MAGIC - **`terms/<slug>.md`** — one file per term. Use when you want tighter control over an individual
# MAGIC   Page, or when re-importing a single corrected term without disturbing the others.
# MAGIC
# MAGIC Each rendered term carries an explicit `Domain:` line so the import proposes the right subdomain
# MAGIC rather than defaulting everything to the parent domain.

# COMMAND ----------

def slug(t):
    return re.sub(r"[^a-z0-9]+", "-", t.lower()).strip("-")

def render(p, level=2):
    h = "#" * level
    out = [
        f"{h} {p['term']}", "",
        f"**Domain:** {p['subdomain']}",
        f"**Synonyms:** {', '.join(p['synonyms'])}",
        f"**Description:** {p['description']}", "",
        p["body"].strip(), "",
    ]
    if p.get("related_assets"):
        out += [f"**Related assets:** {', '.join(p['related_assets'])}", ""]
    if p.get("sources"):
        out += [f"**Sources:** {', '.join(p['sources'])}", ""]
    return "\n".join(out)

HEADER = f"""# Acme Mutual P&C — Business Glossary

Authoritative definitions for property & casualty underwriting, claims, actuarial, and reinsurance
terms. Each entry below should become one governed Page in the **{DOMAIN_TAG}** domain, filed under
the subdomain named in its `Domain:` line.

**Import instructions for Genie Code:** create exactly {len(PAGES)} Pages, one per *entry*. An entry
starts with a `##` term heading that is immediately followed by a `**Domain:**` line. Other `##`
headings inside an entry (for example "Definition") are sections of that Page's body, not separate
Pages. Use the `Domain:`, `Synonyms:`, and `Description:` lines as the Page's structured fields, and
everything after them as the Page body. Preserve the tables — they carry the definitional content. Resolve `@Name` references
to the corresponding Page, and `@mv_*` / `@gld_*` / `@slv_*` / `@dim_*` references to the Unity
Catalog object of that name in `{FQ}`.

> Synthetic, illustrative content for a Databricks demonstration. Not actuarial work product and not
> a reserve estimate. Contains no PII or regulated data.

---
"""

combined = HEADER + "\n---\n\n".join(render(p, 2) for p in PAGES)
combined_path = f"{VOL_PATH}/glossary_all.md"
dbutils.fs.put(combined_path, combined, overwrite=True)

per_term = []
for p in PAGES:
    fp = f"{VOL_PATH}/terms/{slug(p['term'])}.md"
    dbutils.fs.put(
        fp,
        f"# {p['term']}\n\n> Synthetic demo content. Not actuarial work product.\n\n" + render(p, 2),
        overwrite=True,
    )
    per_term.append(fp)

print(f"Consolidated : {combined_path}  ({len(combined):,} chars, {len(PAGES)} terms)")
print(f"Per-term     : {VOL_PATH}/terms/  ({len(per_term)} files)")

# COMMAND ----------

# MAGIC %md
# MAGIC ## API re-probe, and the dormant creation path
# MAGIC
# MAGIC Re-probes the candidate endpoints on every run, so the day a Pages API ships we find out here
# MAGIC instead of by reading a changelog. If one responds, set `ATTEMPT_API_CREATE = True` in the config
# MAGIC cell and re-run: `create_pages_via_api` below already maps `PAGES` onto the documented Page schema
# MAGIC and needs only the real path and payload shape confirmed.

# COMMAND ----------

import json, urllib.request, urllib.error

ctx = dbutils.notebook.entry_point.getDbutils().notebook().getContext()
HOST = ctx.apiUrl().get()
TOKEN = ctx.apiToken().get()

CANDIDATES = [
    "/api/2.0/pages", "/api/2.0/domains/pages", "/api/2.0/semantics/pages",
    "/api/2.0/uc-semantics/pages", "/api/2.0/discovery/pages", "/api/2.0/discovery/v1/pages",
    "/api/2.0/data-discovery/v1/pages", "/api/2.0/glossary-pages", "/api/2.0/concepts",
]

def probe(path):
    req = urllib.request.Request(f"{HOST}{path}", headers={"Authorization": f"Bearer {TOKEN}"})
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            return r.status, r.read(160).decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, e.read(160).decode("utf-8", "replace")
    except Exception as e:
        return None, str(e)[:160]

print(f"Probing {len(CANDIDATES)} candidate Pages endpoints on {HOST}\n")
live = []
for path in CANDIDATES:
    code, body = probe(path)
    flag = ""
    if code and code not in (404, 405):
        live.append((path, code))
        flag = "   <-- INVESTIGATE"
    print(f"  {str(code):>4}  {path}{flag}")

if live:
    print("\n*** An endpoint responded with something other than 404/405. "
          "Confirm the payload shape, then set ATTEMPT_API_CREATE = True. ***")
    for path, code in live:
        print(f"      {code}  {path}")
else:
    print("\nNo Pages API present — as expected. Use the Genie Code bulk import below.")
    print("Re-confirmed: CLI v1.17.0 has no `pages` group; Python SDK 0.140.0 has no pages/semantics service.")


def create_pages_via_api(endpoint: str, pages=PAGES, dry_run: bool = True):
    """Dormant. Maps PAGES onto the documented Page schema for whenever a create API appears.

    Field names follow the Page fields documented at docs.databricks.com/aws/en/uc-semantics/pages
    (domain, owner, synonyms, description, page body, related assets, sources). The real request
    body may differ — confirm against the endpoint before trusting this.
    """
    payloads = [{
        "domain": p["subdomain"],
        "title": p["term"],
        "synonyms": p["synonyms"],
        "description": p["description"],
        "body": p["body"].strip(),
        "related_assets": p.get("related_assets", []),
        "sources": p.get("sources", []),
        "state": "DRAFT",
    } for p in pages]

    if dry_run:
        print(f"DRY RUN — would POST {len(payloads)} Pages to {endpoint}")
        print(json.dumps(payloads[0], indent=2)[:700])
        return payloads

    created, failed = [], []
    for pl in payloads:
        req = urllib.request.Request(
            f"{HOST}{endpoint}", method="POST", data=json.dumps(pl).encode(),
            headers={"Authorization": f"Bearer {TOKEN}", "Content-Type": "application/json"},
        )
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                created.append((pl["title"], r.status))
        except Exception as e:
            failed.append((pl["title"], str(e)[:120]))
    print(f"Created {len(created)} · failed {len(failed)}")
    for t, e in failed:
        print(f"  x {t}: {e}")
    return created, failed


if ATTEMPT_API_CREATE and live:
    create_pages_via_api(live[0][0], dry_run=True)

# COMMAND ----------

# MAGIC %md
# MAGIC ## The human step

# COMMAND ----------

print(f"""
================================================================================
BULK IMPORT — {len(PAGES)} Pages into the "{DOMAIN_TAG}" domain
================================================================================

Prerequisites
  - Previews on: "Domains and Discover Page" (account), "Discover Page" (workspace),
    "Pages" (Beta).                                          [confirmed 2026-09-22]
  - The "{DOMAIN_TAG}" domain and its {len(SUBDOMAINS)} subdomains exist  -> notebook 05 (U5)
  - MANAGE DISCOVERY on the domain. Workspace admins have it by default.

Source material written by this notebook
  Consolidated : {VOL_PATH}/glossary_all.md
  Per-term     : {VOL_PATH}/terms/   ({len(PAGES)} files)

Steps
  1. Discover -> Pages -> Create page.
  2. Open the Genie Code pane (upper right) -> Bulk import pages.
  3. Attach the source material. Genie Code accepts local files, so either:
       - download glossary_all.md from the Volume in Catalog Explorer and attach it, or
       - use "Add context" to attach the Volume directly.
  4. Tell Genie Code:
       "Create exactly {len(PAGES)} Pages, one per entry. An entry is a ## term heading that is
        immediately followed by a Domain: line; any other ## heading inside an entry (such as
        Definition) is a section of that Page's body, NOT a separate Page. File each Page
        under the subdomain named in its Domain: line. Use the Synonyms: and Description: lines as the Page's structured
        fields and the rest as the Page body. Keep the tables intact. Link @Name
        references to the matching Page, and @mv_/@gld_/@slv_/@dim_ references to the
        Unity Catalog object of that name in {FQ}."
  5. Review the proposed Pages. Resolve any conflict, duplicate, or low-confidence flag.
     Expect flags on "Gross vs Net of Reinsurance" and "Accident Year vs Calendar Year" —
     both are deliberately two-concept comparison Pages.
  6. Create all as drafts, then publish.

     Publication state controls retrieval:
       published -> available in ALL Genie One conversations
       draft     -> available ONLY to the Page owner
     An unpublished Page will not cite in a demo given by anyone else. Publish before the demo.

  7. (Optional) ontology_pages.page_url, which would let the app deep-link to each Page, stays empty
     for now: there is no Pages API to list Pages yet. The app works without it.

Verify
  - Discover -> Pages, filter State = Published -> expect {len(PAGES)}.
  - Ask Genie One (name the company: Pages are account-wide and other teams have a "Loss Ratio" Page too):
    "What was Acme Mutual's loss ratio for Commercial General Liability,
    accident year 2025?"  ->  the answer must CITE the "Loss Ratio" Page and explain
    the ultimate basis. That citation is the demo's trust moment (rung 5 of the ladder).
================================================================================
""")
