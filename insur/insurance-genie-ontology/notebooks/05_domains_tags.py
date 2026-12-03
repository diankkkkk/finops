# Databricks notebook source
# MAGIC %md
# MAGIC # U5 — Subdomains, governed tags, trust signals, ABAC
# MAGIC
# MAGIC Ontology components **O5** (certification), **O6** (deprecation), **O7** (domains),
# MAGIC **O8** (subdomains), **O9** (governed tags), **O19** (ABAC).
# MAGIC
# MAGIC ## The parent domain: attach if it exists, create it once if it does not
# MAGIC
# MAGIC It attaches to the **shared `Acme Mutual` domain**, which several Acme Mutual demos in this account
# MAGIC use. That changes two things versus the original design (ADR-0008):
# MAGIC
# MAGIC 1. **An existing parent is read, never written.** Another demo may own its title, subtitle and
# MAGIC    description, so it is left exactly as found. If it is absent and `create_parent_domain` is
# MAGIC    `true` (the bundle default), the notebook creates it once: one governed tag policy and one
# MAGIC    top-level domain, after checking that the whole hierarchy fits under the account cap. With the
# MAGIC    widget `false` it stops instead. **This notebook has no delete calls**, and never edits or removes
# MAGIC    any existing tag policy or domain other than refreshing the description of its own subdomains.
# MAGIC 2. **Subdomains are namespaced `Acme Mutual/P&C …`.** A bare `Acme Mutual/Claims` would squat a name
# MAGIC    that an annuities or a claims-ops demo has an equal claim to. The `P&C ` prefix keeps this demo's
# MAGIC    subdomains unambiguous inside a shared parent.
# MAGIC
# MAGIC ## Domains are a scarce shared resource in this account
# MAGIC
# MAGIC Domains are **account-level**, and the account enforces a combined cap of **1000 domains and
# MAGIC subdomains**. It is currently at 1000, so every create returns `RESOURCE_EXHAUSTED` — subdomains
# MAGIC count against the same cap as top-level domains.
# MAGIC
# MAGIC This design therefore spends the minimum that still demonstrates O7/O8 honestly: **four
# MAGIC subdomains**, down from the seven the original design needed. The catastrophe story no longer gets
# MAGIC its own top-level domain; instead the catastrophe assets are tagged into **two** subdomains, which
# MAGIC demonstrates many-to-many asset membership for free.
# MAGIC
# MAGIC If the cap blocks a create, the notebook stops with the exact number of slots needed rather than
# MAGIC printing a warning and reporting success. An earlier version of this notebook did print-and-continue
# MAGIC and reported SUCCESS having created nothing.
# MAGIC
# MAGIC ## Verified mechanics
# MAGIC
# MAGIC - Subdomain = the governed tag `{parentTag}/{subdomainName}`, with `parent_domain_id` set.
# MAGIC   One level of nesting only; the subdomain name itself cannot contain `/`.
# MAGIC - **Tagging an asset `Acme Mutual/P&C Claims` does NOT also tag it `Acme Mutual`** — the parent and
# MAGIC   child tags are independent tags. The asset still appears in the parent domain's browse results.
# MAGIC   We tag some assets with a subdomain tag only, on purpose, so the app can show this.
# MAGIC - Governed tags: **`/api/2.1/tag-policies`**. The 2.0 path is deprecated and returns
# MAGIC   `FEATURE_DISABLED`. The CLI (`databricks tag-policies create-tag-policy`) uses 2.1.
# MAGIC - Domains: `POST /api/2.0/domains` with a **flat** body — `{tag_key, subtitle, description,
# MAGIC   parent_domain_id}`, *not* wrapped in `{"domain": {...}}`.
# MAGIC - The tag policy must exist **before** the domain create; that check runs before the quota check,
# MAGIC   so a missing tag policy masks a quota problem as `NOT_FOUND`.
# MAGIC - Certification: the `system.certification_status` system tag, values `certified` / `deprecated`,
# MAGIC   applied with ``SET TAG ON <object> `system.certification_status` = `certified` ``.

# COMMAND ----------

dbutils.widgets.text("catalog", "")
dbutils.widgets.text("schema", "")
dbutils.widgets.text("parent_domain_tag", "Acme Mutual")
dbutils.widgets.text("subdomain_prefix", "P&C")
dbutils.widgets.dropdown("apply_abac", "true", ["true", "false"])
dbutils.widgets.dropdown("fail_on_quota", "true", ["true", "false"])
dbutils.widgets.dropdown("create_parent_domain", "false", ["true", "false"])

CATALOG = dbutils.widgets.get("catalog")
SCHEMA = dbutils.widgets.get("schema")

import re

def _q(name: str) -> str:
    """Quote a Unity Catalog identifier only when it needs it (e.g. a hyphen)."""
    return name if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", name) else f"`{name}`"

if not CATALOG or not SCHEMA:
    raise ValueError("The `catalog` and `schema` widgets are required (the bundle variables supply them).")
FQ = f"{_q(CATALOG)}.{_q(SCHEMA)}"
PARENT_TAG = dbutils.widgets.get("parent_domain_tag")
SUB_PREFIX = dbutils.widgets.get("subdomain_prefix")
APPLY_ABAC = dbutils.widgets.get("apply_abac") == "true"
FAIL_ON_QUOTA = dbutils.widgets.get("fail_on_quota") == "true"
CREATE_PARENT = dbutils.widgets.get("create_parent_domain") == "true"

spark.sql(f"USE CATALOG {_q(CATALOG)}")
spark.sql(f"USE SCHEMA {_q(SCHEMA)}")

import json, time, urllib.request, urllib.error, urllib.parse

ctx = dbutils.notebook.entry_point.getDbutils().notebook().getContext()
HOST, TOKEN = ctx.apiUrl().get(), ctx.apiToken().get()
ME = spark.sql("SELECT current_user() AS u").collect()[0]["u"]

# CAREFUL: the domains and tag-policies APIs return HTTP 429 with error_code RESOURCE_EXHAUSTED for
# TWO unrelated conditions, and only the message text distinguishes them:
#
#   "Too many requests. Please wait a moment..."              -> rate limiting. Retryable.
#   "...reached the maximum allowed number of domains (1000)" -> account quota. NOT retryable.
#
# Branching on error_code alone therefore either retries a permanent failure forever or reports a
# transient blip as a hard quota wall. Both happened here before this was pinned down.
def is_rate_limited(status, resp):
    return status == 429 and "too many requests" in json.dumps(resp).lower()

def is_quota_exhausted(status, resp):
    return status == 429 and "maximum allowed number" in json.dumps(resp).lower()

def api(method, path, body=None, *, retries=5):
    data = json.dumps(body).encode() if body is not None else None
    delay = 2.0
    for attempt in range(retries + 1):
        req = urllib.request.Request(f"{HOST}{path}", method=method, data=data,
                                    headers={"Authorization": f"Bearer {TOKEN}",
                                             "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                raw = r.read().decode()
                return r.status, (json.loads(raw) if raw.strip() else {})
        except urllib.error.HTTPError as e:
            raw = e.read().decode()
            try:
                resp = json.loads(raw)
            except Exception:                                    # noqa: BLE001
                resp = {"error": raw[:400]}
            if is_rate_limited(e.code, resp) and attempt < retries:
                time.sleep(delay)
                delay = min(delay * 2, 30.0)
                continue
            return e.code, resp

print(f"{FQ} · as {ME}\nparent domain tag: '{PARENT_TAG}' · subdomain prefix: '{SUB_PREFIX} '")

# COMMAND ----------

# MAGIC %md
# MAGIC ## Locate the parent domain (read-only)
# MAGIC
# MAGIC The `Acme Mutual` domain is shared with other demos, so an existing one is only ever read. If it is
# MAGIC missing we either stop or, with `create_parent_domain=true`, create it in the cell below once we know
# MAGIC how many slots the whole hierarchy needs.

# COMMAND ----------

def list_domains():
    out, token = [], None
    for _ in range(30):
        path = "/api/2.0/domains?page_size=1000" + (f"&page_token={token}" if token else "")
        st, r = api("GET", path)
        if st != 200:
            raise RuntimeError(f"could not list domains: {st} {json.dumps(r)[:300]}")
        batch = r.get("domains") or []
        out.extend(batch)
        token = r.get("next_page_token")
        if not token or not batch:
            break
    return out

ALL_DOMAINS = list_domains()
BY_TAG = {d.get("tag_key"): d for d in ALL_DOMAINS}
print(f"account holds {len(ALL_DOMAINS)} domains and subdomains (combined cap is 1000)")

parent = BY_TAG.get(PARENT_TAG)
if parent:
    PARENT_ID = parent["domain_id"]
    print(f"parent domain '{PARENT_TAG}' -> {PARENT_ID} "
          f"(draft={bool(parent.get('effective_draft'))})")
    print(f"  subtitle: {parent.get('subtitle')!r}   <- left exactly as found, not modified here")
elif CREATE_PARENT:
    PARENT_ID = None     # created below, once the slot count for the whole hierarchy is known
    print(f"parent domain '{PARENT_TAG}' does not exist; it will be created (create_parent_domain=true)")
else:
    raise RuntimeError(
        f"Parent domain '{PARENT_TAG}' does not exist and create_parent_domain is false. Re-run with "
        f"create_parent_domain=true, or create '{PARENT_TAG}' on the Discover page first (ADR-0008).")

# COMMAND ----------

# MAGIC %md
# MAGIC ## The four subdomains
# MAGIC
# MAGIC Four, not seven. Slots are scarce and shared, and four is the minimum that still shows the whole
# MAGIC O8 story: hierarchy under a parent, per-persona asset scoping, many-to-many membership, and the
# MAGIC parent/child tag-independence gotcha.
# MAGIC
# MAGIC Reinsurance keeps its own subdomain because gross-versus-net is a distinct governed concept with
# MAGIC its own Page, and the demo's fourth planted insight turns on it.

# COMMAND ----------

SUBDOMAINS = {
    "Underwriting": (
        "Policy, exposure, premium, rate change and retention",
        "Premium and exposure analytics for Acme Mutual P&C: written and earned premium, earned exposure "
        "in each line's natural unit (car years, house years, earned payroll), rate level history, "
        "retention and persistency.\n\n"
        "**Governed asset:** `mv_underwriting_performance`.\n\n"
        "**Why frequency lives here and not in Claims:** frequency and pure premium both require earned "
        "exposure as their denominator, and exposure is a premium concept. Dividing claims by policy "
        "count instead is the classic error — a three-vehicle policy is one policy but roughly three "
        "car years.\n\n"
        "_Synthetic, illustrative data for a Databricks demonstration._"),
    "Claims": (
        "Claims, payments, reserves, perils and litigation",
        "Claim and peril level analytics for Acme Mutual P&C: paid loss, ALAE, case reserve movement, "
        "subrogation and salvage, severity, litigation and closed-without-payment behaviour.\n\n"
        "**Governed asset:** `mv_claims_performance`.\n\n"
        "**Catastrophe assets live here and in Actuarial.** That is deliberate: domain membership is "
        "many-to-many, so one asset can serve two audiences without being duplicated.\n\n"
        "Claimant references are synthetic tokens and are masked by a Unity Catalog column mask.\n\n"
        "_Synthetic, illustrative data for a Databricks demonstration._"),
    "Actuarial": (
        "Loss ratios, triangles, development factors, IBNR",
        "The authoritative home of loss ratio definitions for Acme Mutual P&C.\n\n"
        "**The rule this subdomain exists to govern:** \"loss ratio\" is ambiguous until a basis is "
        "named. `mv_loss_ratio` exposes six separately named bases — paid, case-incurred, ultimate, "
        "net, ex-cat, and loss & LAE — and deliberately defines **no** measure called `loss_ratio`. "
        "Short-tail lines are reported case-incurred; **long-tail lines (General Liability, Workers "
        "Compensation) are reported ultimate**, because they pay out over five to seven years and "
        "case-incurred at twelve months is not yet meaningful.\n\n"
        "**Governed assets:** `mv_loss_ratio` (certified), `mv_reserve_development`, "
        "`mv_combined_ratio`.\n\n"
        "Reserve figures are illustrative, carry no actuarial opinion, and are not audit-ready.\n\n"
        "_Synthetic, illustrative data for a Databricks demonstration._"),
    "Reinsurance": (
        "Treaties, ceded premium, recoveries, gross vs net",
        "Treaty structure and the gross-versus-net view for Acme Mutual P&C.\n\n"
        "**Why both views are reported:** gross measures the quality of the book we chose to write; net "
        "measures what we retain. They diverge most in catastrophe quarters — which is exactly when the "
        "distinction matters. In a benign period net is legitimately **worse** than gross, because the "
        "programme cost premium and recovered nothing.\n\n"
        "**Governed assets:** `gld_dim_reinsurance_treaty`, and the `net_lr` measure on `mv_loss_ratio`.\n\n"
        "_Synthetic, illustrative data for a Databricks demonstration._"),
}

SUB_TAGS = {name: f"{PARENT_TAG}/{SUB_PREFIX} {name}" for name in SUBDOMAINS}

# A subdomain name cannot itself contain a slash - only one level of nesting is supported.
for name, tag in SUB_TAGS.items():
    assert tag.count("/") == 1, f"subdomain tag '{tag}' has more than one level of nesting"
    print(f"  {tag}")

existing_subs = {t: BY_TAG[t] for t in SUB_TAGS.values() if t in BY_TAG}
need = len(SUB_TAGS) - len(existing_subs)
print(f"\n{len(existing_subs)} already exist · {need} slot(s) needed")

# COMMAND ----------

# MAGIC %md
# MAGIC ## Create the parent domain, only if it is missing
# MAGIC
# MAGIC Does nothing when the parent exists. Otherwise it first checks that the parent plus the missing
# MAGIC subdomains fit under the account cap, so a half-built tree cannot be left behind, then creates the
# MAGIC governed tag policy and the top-level domain. An existing tag policy of the same key is accepted
# MAGIC as-is and not edited. Create-only: nothing here edits or deletes a domain or tag policy.

# COMMAND ----------

DOMAIN_CAP = 1000
PARENT_TAG_DESC = ("Governed tag backing the shared '{tag}' parent domain (Acme Mutual P&C Genie Ontology "
                   "demo). Synthetic demo asset.")
PARENT_SUBTITLE = "Acme Mutual demos"
PARENT_DESCRIPTION = ("Shared parent domain for Acme Mutual demonstrations. Each demo adds its own namespaced "
                      "subdomains beneath it.\n\n_Synthetic, illustrative data for a Databricks demonstration._")

if PARENT_ID is None:
    slots = 1 + need
    if len(ALL_DOMAINS) + slots > DOMAIN_CAP:
        raise RuntimeError(
            f"Cannot create the '{PARENT_TAG}' hierarchy: it needs {slots} domain slot(s) (1 parent + {need} "
            f"subdomain(s)) but the account holds {len(ALL_DOMAINS)} of {DOMAIN_CAP}. Nothing was created. "
            f"Free slots (a human decision; this notebook never deletes) and re-run.")

    # The governed tag must exist before the domain; a missing tag fails the domain create with a
    # misleading NOT_FOUND. Tag policies do not consume domain quota.
    st, r = api("POST", "/api/2.1/tag-policies",
                {"tag_key": PARENT_TAG, "description": PARENT_TAG_DESC.format(tag=PARENT_TAG)})
    if st in (200, 201):
        print(f"  created tag policy   {PARENT_TAG}")
    elif st == 409 or "ALREADY_EXISTS" in json.dumps(r):
        print(f"  tag policy exists    {PARENT_TAG}  (left as found)")
    else:
        raise RuntimeError(f"Could not create the governed tag policy '{PARENT_TAG}': {st} {json.dumps(r)[:300]}")

    time.sleep(1.5)
    st, r = api("POST", "/api/2.0/domains",
                {"tag_key": PARENT_TAG, "subtitle": PARENT_SUBTITLE, "description": PARENT_DESCRIPTION})
    if st in (200, 201):
        PARENT_ID = r.get("domain_id")
        BY_TAG[PARENT_TAG] = {"domain_id": PARENT_ID, "tag_key": PARENT_TAG}
        ALL_DOMAINS.append(BY_TAG[PARENT_TAG])
        print(f"  created  parent domain '{PARENT_TAG}' -> {PARENT_ID}")
    elif is_quota_exhausted(st, r):
        raise RuntimeError(f"Account domain quota exhausted while creating '{PARENT_TAG}'. Nothing else was "
                           f"created. {json.dumps(r)[:300]}")
    else:
        raise RuntimeError(f"Failed to create parent domain '{PARENT_TAG}': {st} {json.dumps(r)[:400]}")
else:
    print(f"parent domain '{PARENT_TAG}' already exists ({PARENT_ID}); not touched")

# COMMAND ----------

# MAGIC %md
# MAGIC ## Governed tags (O9)
# MAGIC
# MAGIC A domain requires a governed tag with the same key — that is the primitive domains are built on.
# MAGIC Creating a tag policy is what makes a key governed, and it is why domains inherit real governance
# MAGIC rather than being free-form labels.
# MAGIC
# MAGIC Tag policies do **not** consume domain quota, so these succeed even when domain creation cannot.

# COMMAND ----------

TAG_DESC = ("Governed tag backing the '{tag}' subdomain of the shared Acme Mutual domain "
            "(Acme Mutual P&C Genie Ontology demo). Synthetic demo asset.")

# The 2.1 body is FLAT - {tag_key, description} - NOT wrapped in {"tag_policy": {...}}. The wrapped
# form is rejected with the confusing "Field 'tag_policy.tag_key' is required" even when tag_key is
# present. Confirmed by reading the CLI's own request with --debug. Same flat shape as /api/2.0/domains.
tag_failures = []
for name, tag in SUB_TAGS.items():
    time.sleep(1.5)      # pace the account-level API; it rate-limits a tight create loop
    st, r = api("POST", "/api/2.1/tag-policies",
                {"tag_key": tag, "description": TAG_DESC.format(tag=tag)})
    if st in (200, 201):
        print(f"  created tag policy   {tag}")
        continue
    blob = json.dumps(r)
    if st == 409 or "ALREADY_EXISTS" in blob:
        # Refresh the description: an exploratory run may have left a placeholder such as "probe" on a
        # governed tag that is visible account-wide.
        enc = urllib.parse.quote(tag, safe="")
        api("PATCH", f"/api/2.1/tag-policies/{enc}?update_mask=description",
            {"tag_key": tag, "description": TAG_DESC.format(tag=tag)})
        print(f"  tag policy exists    {tag}  (description refreshed)")
    else:
        tag_failures.append(f"{tag}: {st} {blob[:200]}")
        print(f"  FAILED tag policy    {tag}: {st} {blob[:200]}")

# A missing tag policy makes the domain create fail with a misleading NOT_FOUND, because the tag
# existence check runs BEFORE the quota check. Stop here so that error cannot masquerade as a quota
# problem (or vice versa).
if tag_failures:
    raise RuntimeError("Governed tag policies could not be created; a subdomain cannot exist without "
                       "its tag:\n  " + "\n  ".join(tag_failures))

# COMMAND ----------

# MAGIC %md
# MAGIC ## Subdomains (O7, O8)
# MAGIC
# MAGIC Raises on quota exhaustion. A warning here would let the job go green having built nothing, which
# MAGIC is the failure mode this project has already hit once.

# COMMAND ----------

QUOTA_HELP = """
Domain quota exhausted. Domains are ACCOUNT-level and this account enforces a combined cap of 1000
domains and subdomains; subdomains count against the same cap.

  slots needed by this demo: {need}
  currently in the account:  {total}

Per docs.databricks.com/aws/en/resources/limits the 'Discover Page / Domain' limit is marked
Fixed = Yes, so there is no standard account-team quota-increase path; the documented value (300)
is also stale against the enforced value (1000).

Options, in order of preference:
  1. Free {need} slot(s) in the account. Of the 1000, a substantial number are in DRAFT state
     (invisible to consumers anyway) and some carry throwaway names. Deleting other teams' domains
     is NOT something this notebook or the agent will do - it is a shared namespace (NFR-06).
  2. Ask the team that owns Discover / Unity Catalog semantics to raise the account cap.
  3. Run with fail_on_quota=false to build everything else, and let the app render the intended
     subdomain hierarchy from the repo spec, clearly labelled as not yet provisioned.
""".strip()


def create_subdomain(name, tag, subtitle, description):
    if tag in BY_TAG:
        did = BY_TAG[tag]["domain_id"]
        st, r = api("PATCH", f"/api/2.0/domains/{did}?update_mask=subtitle,description",
                    {"subtitle": subtitle, "description": description})
        if st not in (200, 201):
            # Non-fatal: the subdomain exists, which is what downstream work needs.
            print(f"  exists (metadata refresh returned {st})  {tag} -> {did}")
        else:
            print(f"  updated  {tag:44} {did}")
        return did

    time.sleep(1.5)
    st, r = api("POST", "/api/2.0/domains", {
        "tag_key": tag,
        "subtitle": subtitle,
        "description": description,
        "parent_domain_id": PARENT_ID,
    })
    if st in (200, 201):
        did = r.get("domain_id")
        print(f"  created  {tag:44} {did}")
        BY_TAG[tag] = {"domain_id": did, "tag_key": tag}
        return did
    if is_quota_exhausted(st, r):
        raise MemoryError(QUOTA_HELP.format(need=need, total=len(ALL_DOMAINS)))
    raise RuntimeError(f"Failed to create subdomain '{tag}': {st} {json.dumps(r)[:400]}")


sub_ids, quota_blocked = {}, False
try:
    for name, (subtitle, desc) in SUBDOMAINS.items():
        sub_ids[name] = create_subdomain(name, SUB_TAGS[name], subtitle, desc)
except MemoryError as quota:
    quota_blocked = True
    print(f"\n{'=' * 78}\n{quota}\n{'=' * 78}")
    if FAIL_ON_QUOTA:
        raise RuntimeError("Subdomain creation blocked by account domain quota. "
                           "See the guidance above.") from None

print(f"\nsubdomains in place: {len(sub_ids)} of {len(SUBDOMAINS)}")

# COMMAND ----------

# MAGIC %md
# MAGIC ## Assign assets to the domain and subdomains
# MAGIC
# MAGIC Note the deliberate asymmetry, which the app's domain browser puts on screen:
# MAGIC
# MAGIC - **Metric views** get the parent tag **and** their subdomain tag. They are genuinely Acme Mutual
# MAGIC   assets and belong in the parent domain's browse results in their own right.
# MAGIC - **Gold facts** get their subdomain tag **only** — proving that a subdomain tag does not imply the
# MAGIC   parent tag, even though the asset still surfaces under the parent domain.
# MAGIC - **Catastrophe assets** get **two** subdomain tags — many-to-many membership, which is what
# MAGIC   replaced the separate top-level catastrophe domain the original design wanted.

# COMMAND ----------

S = SUB_TAGS
ASSIGNMENTS = [
    # (object_type, object_name, [tag keys])
    ("VIEW",  "mv_loss_ratio",               [PARENT_TAG, S["Actuarial"]]),
    ("VIEW",  "mv_reserve_development",      [PARENT_TAG, S["Actuarial"]]),
    ("VIEW",  "mv_combined_ratio",           [PARENT_TAG, S["Actuarial"]]),
    ("VIEW",  "mv_underwriting_performance", [PARENT_TAG, S["Underwriting"]]),
    ("VIEW",  "mv_claims_performance",       [PARENT_TAG, S["Claims"]]),
    # Subdomain tag ONLY - demonstrates parent/child tag independence.
    ("TABLE", "gld_fact_underwriting_result_monthly", [S["Actuarial"]]),
    ("TABLE", "gld_fact_premium_earned_monthly",      [S["Underwriting"]]),
    ("TABLE", "gld_fact_loss_transaction",            [S["Claims"]]),
    ("TABLE", "gld_fact_loss_triangle",               [S["Actuarial"]]),
    ("TABLE", "gld_loss_development_factor",          [S["Actuarial"]]),
    ("TABLE", "gld_dim_reinsurance_treaty",           [S["Reinsurance"]]),
    ("TABLE", "gld_dim_line_of_business",             [PARENT_TAG]),
    # Many-to-many: catastrophe assets serve both Claims and Actuarial.
    ("TABLE", "gld_dim_cat_event", [S["Claims"], S["Actuarial"]]),
    ("TABLE", "slv_claim",         [S["Claims"], S["Actuarial"]]),
    ("TABLE", "validation_result",      [PARENT_TAG]),
    # ontology_pages and ontology_genie_agents are created by notebooks 06 and 07, which run AFTER this one,
    # so each of those notebooks tags its own table with the parent domain right after writing it.
]

applied, skipped = 0, []
for obj_type, obj_name, tags in ASSIGNMENTS:
    for tag in tags:
        # These governed tags are created without allowed values, so a non-empty value such as 'assigned'
        # is rejected (UC_TAG_POLICY_VALUE_NOT_ALLOWED). The key-only form is the one that works, so try it
        # first: a failure reported below then shows the real cause, not that expected rejection.
        try:
            spark.sql(f"ALTER {obj_type} {FQ}.{obj_name} SET TAGS ('{tag}' = '')")
            applied += 1
        except Exception as e:                                   # noqa: BLE001
            try:
                spark.sql(f"SET TAG ON {obj_type} {FQ}.{obj_name} `{tag}` = `assigned`")
                applied += 1
            except Exception:                                    # noqa: BLE001
                skipped.append(f"{obj_name} <- {tag}: {str(e)[:160]}")

print(f"applied {applied} tag assignments")
for s_ in skipped[:12]:
    print(f"  SKIPPED {s_}")

# COMMAND ----------

# MAGIC %md
# MAGIC ## O6 — the deprecated trap
# MAGIC
# MAGIC `loss_ratio_v1` exists so deprecation has something real to steer Genie away from. Its logic is
# MAGIC **genuinely wrong** in the two most common ways: paid losses as the numerator and **written**
# MAGIC premium as the denominator. Both errors push the ratio down, so it reads as good news.
# MAGIC
# MAGIC Labelling a table that happens to be correct proves nothing. This one has to actually mislead.

# COMMAND ----------

spark.sql(f"""
CREATE OR REPLACE VIEW {FQ}.loss_ratio_v1 AS
SELECT lob, sub_lob, state, period_year AS year,
       SUM(written_premium)                                AS premium,
       SUM(ay_paid_loss)                                   AS losses,
       SUM(ay_paid_loss) / NULLIF(SUM(written_premium), 0)  AS loss_ratio
FROM {FQ}.gld_fact_underwriting_result_monthly
GROUP BY lob, sub_lob, state, period_year
""")
spark.sql(f"""
COMMENT ON VIEW {FQ}.loss_ratio_v1 IS
'DEPRECATED - DO NOT USE. Legacy 2023 loss ratio logic, wrong in two ways: it uses PAID losses as the
numerator (understating every immature period, severely for long-tail lines) and WRITTEN premium as the
denominator (understating further for any growing book). Both errors push the ratio down, so it reads as
good news. Superseded by mv_loss_ratio, which exposes six correctly named bases. Retained only to
demonstrate that deprecation steers Genie away from plausible-looking but wrong assets.'
""")

TRUST = [
    ("VIEW", "loss_ratio_v1", "deprecated"),
    ("VIEW", "mv_loss_ratio", "certified"),
    ("VIEW", "mv_underwriting_performance", "certified"),
    ("VIEW", "mv_claims_performance", "certified"),
    ("VIEW", "mv_reserve_development", "certified"),
    ("VIEW", "mv_combined_ratio", "certified"),
]
for obj_type, obj_name, status in TRUST:
    try:
        spark.sql(f"SET TAG ON {obj_type} {FQ}.{obj_name} "
                  f"`system.certification_status` = `{status}`")
        print(f"  {status:11} {obj_name}")
    except Exception as e:                                       # noqa: BLE001
        print(f"  WARN {status} {obj_name}: {str(e)[:180]}")

print("\nWhat the deprecated view says vs the certified one — Commercial General Liability, 2025:")
try:
    display(spark.sql(f"""
    SELECT 'loss_ratio_v1 (DEPRECATED)' AS source,
           ROUND(100 * SUM(losses) / NULLIF(SUM(premium), 0), 1) AS loss_ratio_pct
    FROM {FQ}.loss_ratio_v1 WHERE sub_lob = 'General Liability' AND year = 2025
    UNION ALL
    SELECT 'mv_loss_ratio.ultimate_lr (CERTIFIED)', ROUND(100 * MEASURE(ultimate_lr), 1)
    FROM {FQ}.mv_loss_ratio WHERE sub_lob = 'General Liability' AND accident_year = 2025
    """))
except Exception as e:                                           # noqa: BLE001
    print(f"  (comparison unavailable: {str(e)[:200]})")

# COMMAND ----------

# MAGIC %md
# MAGIC ## O19 — ABAC: column mask and row filter
# MAGIC
# MAGIC The objection that matters most at a regulated carrier: *does our governance survive the AI layer?*
# MAGIC These are applied to the **real** tables Genie reads, so the answer is demonstrated, not asserted.
# MAGIC
# MAGIC **Safety note.** Both functions grant full access to the deploying user, so applying them cannot
# MAGIC lock the presenter out of their own demo. What any *other* principal sees is the restricted view —
# MAGIC which is the comparison the demo makes.
# MAGIC
# MAGIC The `COMMENT` goes **inside** `CREATE FUNCTION`, after the parameter list. `COMMENT ON FUNCTION …
# MAGIC IS …` is not valid Databricks SQL and fails with `PARSE_SYNTAX_ERROR`.

# COMMAND ----------

if APPLY_ABAC:
    spark.sql(f"""
    CREATE OR REPLACE FUNCTION {FQ}.mask_claimant_ref(claimant STRING)
    RETURNS STRING
    COMMENT 'Column mask for claimant references. Returns the value only to the demo owner or members of acme_pc_claims_pii_readers; everything else sees a masked token. Demonstrates that Unity Catalog masking applies to Genie-generated SQL, not only to the UI.'
    RETURN CASE
      WHEN current_user() = '{ME}' THEN claimant
      WHEN is_account_group_member('acme_pc_claims_pii_readers') THEN claimant
      ELSE 'CLMT-***MASKED***'
    END
    """)
    try:
        spark.sql(f"ALTER TABLE {FQ}.slv_claim "
                  f"ALTER COLUMN claimant_ref SET MASK {FQ}.mask_claimant_ref")
        print("  column mask applied to slv_claim.claimant_ref")
    except Exception as e:                                       # noqa: BLE001
        print(f"  WARN column mask: {str(e)[:220]}")

    spark.sql(f"""
    CREATE OR REPLACE FUNCTION {FQ}.rls_midwest_states(state STRING)
    RETURNS BOOLEAN
    COMMENT 'Row filter scoping a regional persona to Midwest states. The demo owner and members of acme_pc_all_states see every state. Demonstrates that the SAME Genie question returns two legitimately different answers for two personas - governance surviving the AI layer.'
    RETURN current_user() = '{ME}'
        OR is_account_group_member('acme_pc_all_states')
        OR state IN ('OH', 'IN', 'KY', 'MI')
    """)
    try:
        spark.sql(f"ALTER TABLE {FQ}.gld_fact_underwriting_result_monthly "
                  f"SET ROW FILTER {FQ}.rls_midwest_states ON (state)")
        print("  row filter applied to gld_fact_underwriting_result_monthly ON (state)")
    except Exception as e:                                       # noqa: BLE001
        print(f"  WARN row filter: {str(e)[:220]}")
else:
    print("  apply_abac=false — skipped")

# COMMAND ----------

# MAGIC %md
# MAGIC ## Persist the domain spec
# MAGIC
# MAGIC The app's domain browser reads this table. It records what each subdomain *should* be, and whether
# MAGIC it is actually provisioned — so if the quota blocks a create, the app can render the intended
# MAGIC hierarchy while labelling it honestly as not yet provisioned (NFR-03) rather than pretending.

# COMMAND ----------

from pyspark.sql import functions as F

rows = [(PARENT_TAG, None, PARENT_ID, "domain",
         parent.get("subtitle") or "", "Shared Acme Mutual domain, owned outside this demo.", True)]
for name, (subtitle, desc) in SUBDOMAINS.items():
    tag = SUB_TAGS[name]
    did = sub_ids.get(name) or (BY_TAG.get(tag) or {}).get("domain_id")
    rows.append((tag, PARENT_TAG, did, "subdomain", subtitle, desc, did is not None))

(spark.createDataFrame(
    rows,
    "tag_key string, parent_tag_key string, domain_id string, kind string, "
    "subtitle string, description string, provisioned boolean")
    .withColumn("captured_at", F.current_timestamp())
    .write.mode("overwrite").option("overwriteSchema", "true")
    .saveAsTable(f"{FQ}.ontology_domains"))

spark.sql(f"""
COMMENT ON TABLE {FQ}.ontology_domains IS
'Intended domain and subdomain hierarchy for the Acme Mutual P&C Genie Ontology demo (components
O7/O8), with a provisioned flag. The parent "Acme Mutual" domain is shared with other demos and is
read-only to this project (ADR-0008). provisioned=false means the account domain quota blocked the
create, and the app must label that subdomain as not yet provisioned rather than render it as live.'
""")
display(spark.table(f"{FQ}.ontology_domains").select(
    "kind", "tag_key", "parent_tag_key", "provisioned", "domain_id"))

# COMMAND ----------

# MAGIC %md ## Verify

# COMMAND ----------

after = {d.get("tag_key"): d for d in list_domains()}
print(f"Our domains and subdomains under '{PARENT_TAG}':")
print(f"  DOMAIN    {PARENT_TAG:44} {PARENT_ID}  (shared, not ours to modify)")
for name, tag in SUB_TAGS.items():
    d = after.get(tag)
    if d:
        draft = " [DRAFT]" if d.get("effective_draft") else " [published]"
        print(f"  subdomain {tag:44} {d.get('domain_id')}{draft}")
    else:
        print(f"  subdomain {tag:44} NOT PROVISIONED (quota)")

print(f"""
PUBLICATION STATE: a subdomain created under an ALREADY-PUBLISHED parent comes out PUBLISHED, not
draft - verified on this account, where all four subdomains reported effective_draft=false straight
from the API. The docs describe new domains as starting in draft, which holds for top-level domains;
a subdomain appears to inherit its parent's published state.

Check the 'published' column above before demoing anyway. A draft subdomain is visible only to users
holding MANAGE DISCOVERY, so it would silently not appear for anyone else presenting. If any row
above says DRAFT: open it on the Discover page, click Edit Sections, then Publish. There is no
publish API.

Next: notebook 06 (Pages bulk import).
""")
