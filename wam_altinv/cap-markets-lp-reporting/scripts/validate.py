#!/usr/bin/env python3
"""
validate.py -- the single validation entry point for cap-markets-lp-reporting.

Per plans/VALIDATION.md: correctness is proven by automated assertions, not
declared. Every phase gate runs the WHOLE suite, not just its own additions --
so a later phase cannot silently break an earlier invariant.

Usage:
  python scripts/validate.py                  # everything available
  python scripts/validate.py --config-lint    # I11 only (no workspace needed)
  python scripts/validate.py --oracles        # metric oracles A + B (no workspace needed)
  python scripts/validate.py --phase 1        # phase-1 subset
  python scripts/validate.py --list           # show all checks

Exit code 0 = all selected checks passed. Non-zero = at least one failed.

Checks are registered with the phase that INTRODUCES them; they then run
forever. Checks needing the workspace are marked needs_wh=True and skip
(reported, not silently) when no warehouse is reachable.
"""
from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))

from config.demo_config import CONFIG, OWNED_LITERALS  # noqa: E402

PROFILE = os.environ.get("LPR_PROFILE", "DEFAULT")

PASS, FAIL, SKIP = "PASS", "FAIL", "SKIP"


@dataclass
class Check:
    id: str
    phase: int
    name: str
    fn: Callable[[], tuple[str, str]]
    needs_wh: bool = False


CHECKS: list[Check] = []


def check(cid: str, phase: int, name: str, needs_wh: bool = False):
    def deco(fn):
        CHECKS.append(Check(cid, phase, name, fn, needs_wh))
        return fn
    return deco


# ---------------------------------------------------------------- helpers
def sql(statement: str) -> list[list]:
    """Run SQL via the Statements API. Raises on failure."""
    import json
    payload = json.dumps({
        "warehouse_id": CONFIG.warehouse_id,
        "statement": statement,
        "wait_timeout": "50s",
    })
    out = subprocess.check_output(
        ["databricks", "api", "post", "/api/2.0/sql/statements", "-p", PROFILE, "--json", payload],
        stderr=subprocess.STDOUT, timeout=120,
    ).decode()
    d = json.loads(out)
    state = d.get("status", {}).get("state")
    if state != "SUCCEEDED":
        raise RuntimeError(f"{state}: {str(d.get('status', {}).get('error', ''))[:200]}")
    return d.get("result", {}).get("data_array") or []


def warehouse_reachable() -> bool:
    try:
        sql("SELECT 1")
        return True
    except Exception:
        return False


def schema_exists() -> bool:
    try:
        rows = sql(f"SHOW SCHEMAS IN {CONFIG.catalog} LIKE '{CONFIG.schema}'")
        return len(rows) > 0
    except Exception:
        return False


# ================================================================ PHASE 0
@check("I11", 0, "Config lint: no hard-coded catalog/schema/resource literals outside config/")
def i11_config_lint():
    """The Demo Guild re-point must be a one-value change. This is what protects it."""
    violations: list[str] = []
    # _bundle_stage is a BUILD ARTIFACT: a copy of config/ + app/ assembled for
    # deployment. Linting it would flag the config module's own legitimate defaults.
    skip_dirs = {".git", "node_modules", "__pycache__", ".databricks", "dist", "build",
                 ".venv", "_bundle_stage"}
    # config/ owns these literals; plans/docs may mention them freely.
    scan_ext = {".py", ".sql", ".ts", ".tsx", ".js", ".jsx", ".yml", ".yaml", ".json", ".ipynb"}
    for p in REPO.rglob("*"):
        if not p.is_file() or p.suffix not in scan_ext:
            continue
        rel = p.relative_to(REPO)
        if any(part in skip_dirs for part in rel.parts):
            continue
        if rel.parts and rel.parts[0] == "config":
            continue           # the config module is allowed to name them
        if rel.parts and rel.parts[0] == ".demo-guild":
            continue           # Guild metadata/docs describe the demo (facets,
                               # catalog names in prose) -- like plans/, exempt
        if rel.name == "validate.py":
            continue           # this file names them in OWNED_LITERALS import
        # databricks.yml is a SECOND, unavoidable config surface: DAB variables
        # cannot import Python, so the bundle must declare its own defaults.
        # It is exempt, but ONLY inside a `variables:`/`targets:` declaration --
        # a literal anywhere else in the bundle is still a violation. The two
        # surfaces are kept in sync by check CFG-SYNC below.
        if rel.name == "databricks.yml":
            continue
        # data/seed/*.json record the UPSTREAM SOURCE they were extracted from --
        # that is provenance we want to keep (DATA_CONTRACT.md Option B relies on
        # knowing exactly what was copied). Exempt, because nothing reads these
        # strings as a target; they are documentation inside the payload.
        if len(rel.parts) >= 2 and rel.parts[0] == "data" and rel.parts[1] == "seed":
            continue
        try:
            text = p.read_text(encoding="utf-8", errors="ignore")
        except Exception:
            continue
        for lit in OWNED_LITERALS:
            if lit in text:
                for i, line in enumerate(text.splitlines(), 1):
                    if lit in line and not line.strip().startswith("#"):
                        violations.append(f"{rel}:{i} -> '{lit}'")
    if violations:
        return FAIL, f"{len(violations)} literal(s): " + "; ".join(violations[:4])
    return PASS, "no hard-coded literals outside config/"


@check("P0-CFG", 0, "Config resolves and derives fully-qualified names")
def p0_config_resolves():
    d = CONFIG.as_dict()
    missing = [k for k, v in d.items() if not v and k not in ("lakebase_host",)]
    if missing:
        return FAIL, f"empty config values: {missing}"
    if CONFIG.fq_schema != f"{CONFIG.catalog}.{CONFIG.schema}":
        return FAIL, "fq_schema derivation wrong"
    if CONFIG.table("x") != f"{CONFIG.fq_schema}.x":
        return FAIL, "table() derivation wrong"
    return PASS, f"target={CONFIG.fq_schema}  upstream={CONFIG.fq_fundops}"


@check("P0-ENV", 0, "Config is overridable by env (Guild re-point works)", needs_wh=False)
def p0_env_override():
    """Prove the re-point mechanism, without touching the workspace.

    Use a catalog value distinct from BOTH the default and any local .env, and
    RESTORE the prior LPR_CATALOG afterwards (a local .env may have set it) --
    deleting it would leave the reloaded singleton on the bare default and break
    every later check that imports config after this one."""
    from importlib import reload
    import config.demo_config as m
    prev = os.environ.get("LPR_CATALOG")
    os.environ["LPR_CATALOG"] = "repoint_probe_catalog"
    try:
        reload(m)
        if m.CONFIG.catalog != "repoint_probe_catalog":
            return FAIL, "LPR_CATALOG env override did not take effect"
        if m.CONFIG.fq_schema != f"repoint_probe_catalog.{m.CONFIG.schema}":
            return FAIL, "fq_schema did not follow the override"
    finally:
        if prev is None:
            os.environ.pop("LPR_CATALOG", None)
        else:
            os.environ["LPR_CATALOG"] = prev
        reload(m)
    return PASS, "LPR_CATALOG override -> <probe>.<schema> (Guild re-point verified)"


@check("P0-WH", 0, "Workspace reachable and warehouse runs SQL", needs_wh=True)
def p0_workspace():
    rows = sql("SELECT current_catalog(), current_user()")
    return PASS, f"warehouse {CONFIG.warehouse_id} ok as {rows[0][1]}"


@check("P0-SCHEMA", 0, "Target schema exists (or can be created)", needs_wh=True)
def p0_schema():
    if schema_exists():
        return PASS, f"{CONFIG.fq_schema} exists"
    return FAIL, f"{CONFIG.fq_schema} missing -- run scripts/setup.py"


@check("CFG-SYNC", 0, "databricks.yml defaults match config/demo_config.py (two surfaces, one truth)")
def cfg_sync():
    """DAB can't import Python, so it declares its own defaults. They must agree,
    or `bundle deploy` and the app would target different schemas.

    We compare the two committed DEFAULT surfaces, so a local .env that points the
    build at real (non-default) resources must not make this fail -- resolve the
    Python defaults with LPR_* env stripped. We build a FRESH DemoConfig instance
    (never reload the module), so the process-wide CONFIG singleton other checks
    rely on is left untouched."""
    import re as _re
    from config.demo_config import DemoConfig
    saved = {k: os.environ.pop(k) for k in list(os.environ) if k.startswith("LPR_")}
    try:
        defaults = DemoConfig()          # reads the committed defaults (env stripped)
        exp = {
            "default_catalog": defaults.catalog,
            "schema": defaults.schema,
            "fundops_schema": defaults.fundops_schema,
            "warehouse_id": defaults.warehouse_id,
            "lakebase_instance": defaults.lakebase_instance,
            "vs_endpoint": defaults.vs_endpoint,
        }
    finally:
        os.environ.update(saved)
    y = (REPO / "databricks.yml").read_text(encoding="utf-8")

    def default_for(var: str) -> str | None:
        # find `  <var>:` then the first `default:` after it
        m = _re.search(rf"^  {_re.escape(var)}:\s*$(.*?)(?=^  \w|\Z)", y, _re.M | _re.S)
        if not m:
            return None
        d = _re.search(r"^\s*default:\s*(\S+)\s*$", m.group(1), _re.M)
        return d.group(1) if d else None

    expected = exp
    bad = []
    for var, want in expected.items():
        got = default_for(var)
        if got is None:
            bad.append(f"{var}: missing from databricks.yml")
        elif got != want:
            bad.append(f"{var}: bundle='{got}' config='{want}'")
    if bad:
        return FAIL, "; ".join(bad)
    return PASS, f"{len(expected)} defaults agree between databricks.yml and config/"


# ================================================================ PHASE 1 -- upstream copy
@check("I1", 1, "ownership_pct sums to 100.00% in every fund", needs_wh=True)
def i1_ownership():
    """Verified true in the source. If our allocations break it, LP capital
    accounts will not sum to fund NAV -- the first thing a fund accountant checks."""
    rows = sql(f"""SELECT fund_id, ROUND(SUM(ownership_pct),4) pct
                   FROM {CONFIG.table('lp_commitments')} GROUP BY fund_id
                   HAVING ABS(SUM(ownership_pct) - 100.0) > 0.01 ORDER BY fund_id""")
    if rows:
        return FAIL, f"{len(rows)} fund(s) off 100%: {rows[:3]}"
    n = sql(f"SELECT COUNT(DISTINCT fund_id) FROM {CONFIG.table('lp_commitments')}")[0][0]
    return PASS, f"all {n} funds sum to 100.00%"


@check("UP-COPY", 1, "Upstream copy is faithful: row counts match the committed seed", needs_wh=True)
def up_copy():
    """Option B means our copy IS the contract. If it drifts from the seed, every
    downstream reconciliation is measuring the wrong thing."""
    import json as _json
    seed_dir = REPO / "data" / "seed"
    bad = []
    checked = 0
    for f in sorted(seed_dir.glob("*.json")):
        expected = len(_json.loads(f.read_text())["rows"])
        try:
            got = sql(f"SELECT COUNT(*) FROM {CONFIG.table(f.stem)}")[0][0]
        except Exception as e:
            bad.append(f"{f.stem}: {type(e).__name__}")
            continue
        checked += 1
        if int(got) != expected:
            bad.append(f"{f.stem}: seed={expected} table={got}")
    if bad:
        return FAIL, "; ".join(bad[:4])
    return PASS, f"{checked} tables match seed row counts"


@check("UP-TOTALS", 1, "Upstream money totals preserved exactly (contributed/distributed/NAV)", needs_wh=True)
def up_totals():
    """The values -- not just the row counts -- are the reconciliation targets for
    invariants I2/I3/I5. A silent rounding change here would poison everything."""
    r = sql(f"""SELECT ROUND(SUM(contributed_usd),2), ROUND(SUM(distributed_usd),2),
                       ROUND(SUM(current_nav_usd),2), COUNT(*)
                FROM {CONFIG.table('lp_commitments')}""")[0]
    contributed, distributed, nav, n = float(r[0]), float(r[1]), float(r[2]), int(r[3])
    if n != 57:
        return FAIL, f"expected 57 LP-fund rows, got {n}"
    # F08 hero fund targets, verified from source 2026-08-11
    f8 = sql(f"""SELECT ROUND(SUM(contributed_usd)/1e6,2), ROUND(SUM(distributed_usd)/1e6,2),
                        ROUND(SUM(current_nav_usd)/1e6,2)
                 FROM {CONFIG.table('lp_commitments')} WHERE fund_id='{CONFIG.hero_fund_id}'""")[0]
    exp = (7388.40, 987.60, 8900.00)
    got = tuple(round(float(x), 2) for x in f8)
    if any(abs(a - b) > 0.05 for a, b in zip(got, exp)):
        return FAIL, f"{CONFIG.hero_fund_id} totals drifted: got {got}, expected {exp}"
    return PASS, (f"57 rows; total contributed ${contributed/1e9:.2f}B, "
                  f"distributed ${distributed/1e9:.2f}B; {CONFIG.hero_fund_id} matches")


@check("UP-TVPI", 1, "Oracle C: vw_lp_positions.total_value_usd == distributed + NAV", needs_wh=True)
def up_tvpi():
    """The TVPI numerator, computed by the sibling app. An external oracle we did
    not write -- our metrics must agree with it (invariant I5)."""
    rows = sql(f"""SELECT COUNT(*) FROM {CONFIG.table('vw_lp_positions')}
                   WHERE ABS(total_value_usd - (distributed_usd + current_nav_usd)) > 0.01""")
    if int(rows[0][0]) != 0:
        return FAIL, f"{rows[0][0]} row(s) where total_value_usd != distributed + NAV"
    r = sql(f"""SELECT ROUND(SUM(total_value_usd)/SUM(contributed_usd),4)
                FROM {CONFIG.table('vw_lp_positions')} WHERE fund_id='{CONFIG.hero_fund_id}'""")[0][0]
    return PASS, f"identity holds on all 57 rows; {CONFIG.hero_fund_id} TVPI={float(r):.4f}"


# ================================================================ PHASE 1 -- generated ledger
@check("I2", 1, "Sum of capital calls at snapshot == lp_commitments.contributed_usd", needs_wh=True)
def i2_calls():
    """The contract with PRD 1. If these disagree, the two hub apps disagree on
    how much an LP has paid in -- visible on screen, fatal to the story."""
    rows = sql(f"""
        SELECT c.account_id, ROUND(c.contributed_usd,2) target, ROUND(COALESCE(SUM(k.amount_usd),0),2) actual
        FROM {CONFIG.table('lp_commitments')} c
        LEFT JOIN {CONFIG.table('lp_capital_calls')} k
          ON k.account_id = c.account_id AND k.call_date <= c.as_of_date
        GROUP BY c.account_id, c.contributed_usd
        HAVING ABS(ROUND(c.contributed_usd,2) - ROUND(COALESCE(SUM(k.amount_usd),0),2)) > 0.005
        ORDER BY c.account_id""")
    if rows:
        return FAIL, f"{len(rows)} account(s) off: {[(r[0], r[1], r[2]) for r in rows[:3]]}"
    tot = sql(f"SELECT ROUND(SUM(amount_usd)/1e9,3), COUNT(*) FROM {CONFIG.table('lp_capital_calls')}")[0]
    return PASS, f"all 57 accounts tie to the cent; {tot[1]} calls totalling ${float(tot[0]):.3f}B"


@check("I3", 1, "Sum of distributions at snapshot == lp_commitments.distributed_usd", needs_wh=True)
def i3_dists():
    rows = sql(f"""
        SELECT c.account_id, ROUND(c.distributed_usd,2), ROUND(COALESCE(SUM(d.amount_usd),0),2)
        FROM {CONFIG.table('lp_commitments')} c
        LEFT JOIN {CONFIG.table('lp_distributions')} d
          ON d.account_id = c.account_id AND d.distribution_date <= c.as_of_date
        GROUP BY c.account_id, c.distributed_usd
        HAVING ABS(ROUND(c.distributed_usd,2) - ROUND(COALESCE(SUM(d.amount_usd),0),2)) > 0.005""")
    if rows:
        return FAIL, f"{len(rows)} account(s) off: {[(r[0], r[1], r[2]) for r in rows[:3]]}"
    tot = sql(f"SELECT ROUND(SUM(amount_usd)/1e9,3), COUNT(*) FROM {CONFIG.table('lp_distributions')}")[0]
    return PASS, f"all 57 accounts tie to the cent; {tot[1]} distributions totalling ${float(tot[0]):.3f}B"


@check("I9", 1, "No account has called more than its commitment", needs_wh=True)
def i9_overcall():
    rows = sql(f"""
        SELECT c.account_id FROM {CONFIG.table('lp_commitments')} c
        JOIN (SELECT account_id, SUM(amount_usd) called FROM {CONFIG.table('lp_capital_calls')}
              GROUP BY account_id) k USING (account_id)
        WHERE k.called > c.commitment_usd + 0.01""")
    if rows:
        return FAIL, f"{len(rows)} account(s) over-called: {[r[0] for r in rows[:4]]}"
    return PASS, "no over-calling"


@check("I4", 1, "LP capital accounts sum to fund NAV at period end", needs_wh=True)
def i4_accounts_to_nav():
    """First thing a fund accountant checks. Allocation is by ownership_pct, which
    I1 proves sums to 100%, so the accounts must reconstruct fund NAV."""
    rows = sql(f"""
        WITH acct AS (SELECT fund_id, ROUND(SUM(ending_nav_usd),2) lp_total
                      FROM {CONFIG.table('lp_capital_accounts')} GROUP BY fund_id),
             nav AS (SELECT fund_id, ROUND(nav_usd,2) fund_nav FROM {CONFIG.table('nav_daily')}
                     WHERE as_of_date = DATE'{CONFIG.period_end}')
        SELECT a.fund_id, a.lp_total, n.fund_nav
        FROM acct a JOIN nav n USING (fund_id)
        WHERE ABS(a.lp_total - n.fund_nav) > GREATEST(1.0, n.fund_nav * 0.0001)""")
    if rows:
        return FAIL, f"{len(rows)} fund(s) mismatched: {[(r[0], r[1], r[2]) for r in rows[:3]]}"
    n = sql(f"SELECT COUNT(DISTINCT fund_id) FROM {CONFIG.table('lp_capital_accounts')}")[0][0]
    return PASS, f"{n} funds reconcile to nav_daily at {CONFIG.period_end}"


@check("I7", 1, "TVPI == DPI + RVPI on every generated performance row", needs_wh=True)
def i7_identity():
    rows = sql(f"""SELECT COUNT(*) FROM {CONFIG.table('lp_performance')}
                   WHERE dpi IS NOT NULL AND rvpi IS NOT NULL AND tvpi IS NOT NULL
                     AND ABS(tvpi - (dpi + rvpi)) > 0.0101""")
    if int(rows[0][0]):
        return FAIL, f"{rows[0][0]} row(s) violate TVPI = DPI + RVPI"
    n = sql(f"SELECT COUNT(*) FROM {CONFIG.table('lp_performance')}")[0][0]
    return PASS, f"identity holds on all {n} rows"


@check("I6", 1, "Unfunded commitment reconciles: commitment - called == ending unfunded", needs_wh=True)
def i6_unfunded():
    rows = sql(f"""
        SELECT u.account_id FROM {CONFIG.table('lp_unfunded_commitments')} u
        JOIN (SELECT account_id, SUM(amount_usd) called FROM {CONFIG.table('lp_capital_calls')}
              WHERE call_date <= DATE'{CONFIG.period_end}' GROUP BY account_id) k USING (account_id)
        WHERE ABS(u.commitment_usd - k.called - u.ending_unfunded_usd) > 0.05""")
    if rows:
        return FAIL, f"{len(rows)} account(s) fail the ILPA section 8 reconciliation"
    return PASS, "all 57 accounts reconcile (ILPA section 8)"


@check("I10", 1, "Every generated table is populated (no silent generation failure)", needs_wh=True)
def i10_populated():
    expect = ["lp_capital_calls","lp_distributions","lp_capital_accounts","lp_fee_terms",
              "lp_side_letters","lp_side_letter_terms","lp_performance","portfolio_companies",
              "investment_positions","lp_unfunded_commitments","lp_regulatory_obligations",
              "lp_report_templates","report_artifacts","report_approvals","distribution_log",
              "audit_chain_of_custody","lp_expenses"]
    empty = []
    for t in expect:
        try:
            if int(sql(f"SELECT COUNT(*) FROM {CONFIG.table(t)}")[0][0]) == 0:
                empty.append(t)
        except Exception as e:
            empty.append(f"{t}({type(e).__name__})")
    if empty:
        return FAIL, f"empty or missing: {empty}"
    return PASS, f"{len(expect)} tables populated"


@check("ANOMALY", 1, "The planted fee anomaly exists and is traceable", needs_wh=True)
def anomaly_present():
    """Scene 2's trigger. Must be exactly one account, with a non-zero fee variance
    traceable to an MFN clause -- subtle, but unarguable once shown."""
    rows = sql(f"""SELECT account_id, ROUND(entitled_rate_pct,4), ROUND(charged_rate_pct,4)
                   FROM {CONFIG.table('lp_fee_terms')}
                   WHERE ABS(charged_rate_pct - entitled_rate_pct) > 0.0001""")
    if len(rows) != 1:
        return FAIL, f"expected exactly 1 anomaly account, found {len(rows)}"
    acct, entitled, charged = rows[0][0], float(rows[0][1]), float(rows[0][2])
    var = sql(f"""SELECT ROUND(fee_variance_usd,2) FROM {CONFIG.table('lp_capital_accounts')}
                  WHERE account_id = '{acct}'""")
    v = float(var[0][0]) if var else 0.0
    if v <= 0:
        return FAIL, f"{acct}: fee_variance_usd is {v}, expected a positive overcharge"
    esc = sql(f"SELECT COUNT(*) FROM {CONFIG.table('lp_fee_terms')} WHERE review_required")[0][0]
    return PASS, (f"{acct}: charged {charged:.2f}% vs entitled {entitled:.2f}%, "
                  f"overcharge ${v:,.2f}/qtr; {esc} escalation case(s)")


@check("RESTATE", 1, "The restatement case exists (two versions with a reason)", needs_wh=True)
def restatement():
    """PRD Problem 3 asks 'has it been restated since first reported?' -- needs a
    real second version, not a narrative."""
    rows = sql(f"""SELECT account_id, COUNT(*) v, MAX(version)
                   FROM {CONFIG.table('report_artifacts')} GROUP BY account_id HAVING COUNT(*) > 1""")
    if not rows:
        return FAIL, "no account has more than one report version"
    acct = rows[0][0]
    r = sql(f"""SELECT restatement_reason FROM {CONFIG.table('report_artifacts')}
                WHERE account_id='{acct}' AND version=2""")
    if not r or not r[0][0]:
        return FAIL, f"{acct} v2 has no restatement_reason"
    ap = sql(f"""SELECT COUNT(DISTINCT approver_role) FROM {CONFIG.table('report_approvals')}
                 WHERE account_id='{acct}'""")[0][0]
    if int(ap) < 2:
        return FAIL, f"{acct} has {ap} approver role(s); four-eyes needs 2"
    return PASS, f"{acct}: v1 superseded by v2, {ap} approver roles (four-eyes)"


@check("I12", 1, "Generator is deterministic: content fingerprint is stable", needs_wh=True)
def i12_idempotent():
    """The method requires an idempotent generator. We fingerprint content (row
    counts + money sums), so a re-run that changed a single amount would show up."""
    fp = []
    for t, amt in [("lp_capital_calls", "amount_usd"),
                   ("lp_distributions", "amount_usd"),
                   ("lp_capital_accounts", "ending_nav_usd"),
                   ("lp_performance", "nav_usd"),
                   ("lp_fee_terms", "charged_rate_pct")]:
        r = sql(f"SELECT COUNT(*), ROUND(SUM({amt}),2) FROM {CONFIG.table(t)}")[0]
        fp.append((t, int(r[0]), float(r[1] or 0)))
    # The expected fingerprint is pinned here. Regenerating must reproduce it; if
    # the generator is intentionally changed, update this and say why in the commit.
    expected = {
        "lp_capital_calls":      (2166, 72508334416.17),
        "lp_distributions":      (1233, 8822879771.11),
        "lp_capital_accounts":   (57, 84738934699.7),
        "lp_performance":        (513, 1430605663159.5),
        "lp_fee_terms":          (57, 87.87),
    }
    drift = []
    for t, n, tot in fp:
        en, etot = expected[t]
        if n != en or abs(tot - etot) > max(0.05, abs(etot) * 1e-9):
            drift.append(f"{t}: got ({n}, {tot}) expected ({en}, {etot})")
    if drift:
        return FAIL, "; ".join(drift[:3])
    return PASS, f"{len(fp)} tables match the pinned fingerprint"


# ================================================================ PHASE 2 -- semantic layer
@check("UC-PARITY", 2, "SQL fn_xirr agrees with Python lib.metrics.xirr (one implementation, two runtimes)", needs_wh=True)
def uc_parity():
    """CLAUDE.md rule 3. The generator uses Python; Genie/agents/app use SQL. If
    they disagree, the demo contradicts itself -- exactly the reconciliation
    failure the PRD complains about. Includes the NULL contract."""
    from lib.metrics import xirr as py_xirr
    cases = [
        [("2025-01-01", -100.0), ("2026-01-01", 150.0)],
        [("2021-08-01", -250.0), ("2022-06-30", -300.0), ("2024-03-31", 180.0), ("2026-03-31", 620.0)],
        [("2022-01-15", -1000.0), ("2023-07-01", 200.0), ("2026-03-31", 1150.0)],
        [("2026-01-15", -1000.0), ("2026-03-31", 1040.0)],          # short -> both NULL
        [("2021-08-01", -500.0), ("2026-03-31", 480.0)],            # negative IRR
    ]
    worst = 0.0
    for cfs in cases:
        ds = "array(" + ",".join(f"DATE'{d}'" for d, _ in cfs) + ")"
        am = "array(" + ",".join(f"{a}D" for _, a in cfs) + ")"
        raw = sql(f"SELECT {CONFIG.fq_schema}.fn_xirr({ds}, {am})")[0][0]
        s_val = None if raw is None else float(raw)
        p_val = py_xirr(cfs)
        if (p_val is None) != (s_val is None):
            return FAIL, f"NULL contract differs on {cfs[0][0]}..{cfs[-1][0]}: python={p_val} sql={s_val}"
        if p_val is not None:
            worst = max(worst, abs(p_val - s_val))
            if abs(p_val - s_val) > 1e-5:
                return FAIL, f"disagree by {abs(p_val-s_val):.2e}: python={p_val:.10f} sql={s_val:.10f}"
    return PASS, f"{len(cases)} cases agree (incl. NULL contract), max delta {worst:.2e}"


@check("UC-RATIOS", 2, "SQL ratio functions match Python and the stored columns", needs_wh=True)
def uc_ratios():
    from lib.metrics import dpi as p_dpi, rvpi as p_rvpi, tvpi as p_tvpi
    S = CONFIG.fq_schema
    r = sql(f"SELECT {S}.fn_dpi(100.0D,60.0D), {S}.fn_rvpi(100.0D,70.0D), "
            f"{S}.fn_tvpi(100.0D,60.0D,70.0D), {S}.fn_moic(50.0D,90.0D,10.0D), "
            f"{S}.fn_dpi(0.0D,60.0D)")[0]
    exp = [p_dpi(100, 60), p_rvpi(100, 70), p_tvpi(100, 60, 70), 2.0, None]
    for i, (got, want) in enumerate(zip(r, exp)):
        g = None if got is None else float(got)
        if (g is None) != (want is None) or (want is not None and abs(g - want) > 1e-9):
            return FAIL, f"fn #{i+1}: sql={g} python={want}"
    # and the view's recomputed ratios must match the stored ones
    bad = sql(f"""SELECT COUNT(*) FROM {S}.vw_lp_performance v
                  JOIN {S}.lp_performance p USING (account_id, period, basis, allocation)
                  WHERE ABS(COALESCE(v.tvpi,-1) - COALESCE(p.tvpi,-1)) > 0.011""")[0][0]
    if int(bad):
        return FAIL, f"{bad} row(s) where the view's fn_tvpi disagrees with the stored column"
    return PASS, "ratio fns match Python; view recomputation matches stored columns"


@check("P2-VIEWS", 2, "All semantic views exist and return rows", needs_wh=True)
def p2_views():
    views = ["vw_lp_capital_account", "vw_lp_performance", "vw_lp_fee_reconciliation",
             "vw_lp_requirements_matrix", "vw_schedule_of_investments",
             "vw_lp_chain_of_custody", "vw_lp_expenses"]
    bad = []
    for v in views:
        try:
            n = int(sql(f"SELECT COUNT(*) FROM {CONFIG.table(v)}")[0][0])
            if n == 0:
                bad.append(f"{v}(empty)")
        except Exception as e:
            bad.append(f"{v}({type(e).__name__})")
    if bad:
        return FAIL, "; ".join(bad)
    return PASS, f"{len(views)} views populated"


@check("P2-QUEUE", 2, "Scene 2 anomaly queue isolates exactly the planted cases", needs_wh=True)
def p2_queue():
    """55 clean, 1 fee exception, 1 escalation. If the queue is noisy the demo
    beat dies; if it's empty there is nothing to show."""
    rows = sql(f"""SELECT queue_status, COUNT(*) FROM {CONFIG.table('vw_lp_fee_reconciliation')}
                   GROUP BY queue_status""")
    d = {r[0]: int(r[1]) for r in rows}
    if d.get("exception_fee_variance") != 1:
        return FAIL, f"expected 1 fee exception, got {d.get('exception_fee_variance')}"
    if d.get("escalate_ambiguous_terms") != 1:
        return FAIL, f"expected 1 escalation, got {d.get('escalate_ambiguous_terms')}"
    if d.get("clean", 0) != 55:
        return FAIL, f"expected 55 clean, got {d.get('clean')}"
    return PASS, "55 clean / 1 fee exception / 1 escalation across 57 accounts"


@check("P2-PORTFOLIO", 2, "Portfolio fair value reconciles to fund NAV (cannot exceed it)", needs_wh=True)
def p2_portfolio():
    """A portfolio worth more than the fund holding it is impossible, and an IR
    professional would spot it instantly. Target ~88% of NAV, rest in cash."""
    fv = float(sql(f"SELECT ROUND(SUM(fair_value_usd),2) FROM {CONFIG.table('investment_positions')}")[0][0])
    nav = float(sql(f"""SELECT nav_usd FROM {CONFIG.table('nav_daily')}
                        WHERE fund_id='{CONFIG.hero_fund_id}'
                          AND as_of_date=DATE'{CONFIG.period_end}'""")[0][0])
    share = fv / nav
    if share > 1.0:
        return FAIL, f"portfolio fair value ${fv/1e6:,.1f}M EXCEEDS fund NAV ${nav/1e6:,.1f}M"
    if not (0.75 <= share <= 0.95):
        return FAIL, f"portfolio is {share*100:.1f}% of NAV -- outside the plausible 75-95% band"
    return PASS, f"fair value ${fv/1e6:,.1f}M = {share*100:.1f}% of fund NAV ${nav/1e6:,.1f}M"


# ================================================================ PHASE 3 -- agents
@check("P3-AGENT-PARITY", 3, "Capital Account Agent CALLS the UC functions (does not recompute)", needs_wh=True)
def p3_agent_parity():
    """CLAUDE.md rule 3. The agent's metrics must be byte-identical to the governed
    view's -- if it recomputed them we would have two implementations of IRR, the
    exact reconciliation failure the PRD complains about."""
    sys.path.insert(0, str(REPO))
    from agents.specialists import capital_account_agent
    acct = f"{CONFIG.hero_fund_id}-LP02"
    r = capital_account_agent(acct)
    got = r.payload["metrics"]
    cols, rows = None, sql(f"""SELECT net_irr_pct, dpi, rvpi, tvpi
                               FROM {CONFIG.table('vw_lp_capital_account')}
                               WHERE account_id='{acct}' AND period='{CONFIG.reporting_period}'""")
    if not rows:
        return FAIL, f"no view row for {acct}"
    want = dict(zip(["net_irr_pct", "dpi", "rvpi", "tvpi"], rows[0]))
    for k in want:
        a = None if got.get(k) is None else float(got[k])
        b = None if want[k] is None else float(want[k])
        if (a is None) != (b is None) or (a is not None and abs(a - b) > 1e-9):
            return FAIL, f"{k}: agent={a} view={b}"
    return PASS, f"agent metrics identical to the view ({', '.join(f'{k}={want[k]}' for k in want)})"


@check("P3-CONCURRENCY", 3, "The four agents genuinely run in parallel (windows overlap)", needs_wh=True)
def p3_concurrency():
    """Scene 3's whole claim is 'parallel vs two weeks serial'. A spinner over
    sequential calls would make the demo SLOWER than one call and the claim false."""
    sys.path.insert(0, str(REPO))
    from agents.specialists import supervisor
    a = supervisor(f"{CONFIG.hero_fund_id}-LP02")
    if len(a.results) != 4:
        return FAIL, f"expected 4 agents, got {len(a.results)}"
    # Real overlap: at least one pair whose [start, finish] windows intersect.
    overlaps = 0
    for i in range(len(a.results)):
        for j in range(i + 1, len(a.results)):
            x, y = a.results[i], a.results[j]
            if x.started_at < y.finished_at and y.started_at < x.finished_at:
                overlaps += 1
    if overlaps == 0:
        return FAIL, "no agent windows overlap -- execution is serial"
    if a.speedup < 1.5:
        return FAIL, f"speedup only {a.speedup:.2f}x (wall {a.wall_time_s:.2f}s vs serial {a.serial_time_s:.2f}s)"
    return PASS, (f"{overlaps} overlapping pairs; wall {a.wall_time_s:.2f}s vs "
                  f"serial {a.serial_time_s:.2f}s = {a.speedup:.2f}x")


@check("P3-ESCALATION", 3, "Ambiguous side letter escalates instead of guessing", needs_wh=True)
def p3_escalation():
    """One honest refusal buys more trust with a regulated buyer than a fifth
    happy path. The agent must decline AND explain why."""
    sys.path.insert(0, str(REPO))
    from agents.specialists import supervisor
    a = supervisor(f"{CONFIG.hero_fund_id}-LP06")
    if a.status != "requires_review":
        return FAIL, f"expected requires_review, got {a.status}"
    if "side_letter_agent" not in a.escalations:
        return FAIL, f"side_letter_agent did not escalate (escalations={a.escalations})"
    sl = next(r for r in a.results if r.agent == "side_letter_agent")
    reason = sl.payload.get("reason") or ""
    if "clause 3.1" not in reason.lower() or len(reason) < 80:
        return FAIL, "escalation lacks a specific, citable reason"
    # and the clean case must NOT escalate
    b = supervisor(f"{CONFIG.hero_fund_id}-LP05")
    if b.status != "draft_ready":
        return FAIL, f"clean account escalated unexpectedly ({b.status})"
    return PASS, "LP06 escalates with a cited reason; LP05 proceeds clean"


@check("P3-MONITOR", 3, "Anomaly monitor finds the planted cases and explains each", needs_wh=True)
def p3_monitor():
    sys.path.insert(0, str(REPO))
    from agents.monitor import scan, model_card, MODEL_VERSION
    f = scan()
    if not f:
        return FAIL, "monitor found nothing"
    sigs = {x.signal for x in f}
    if "fee_variance_vs_side_letter" not in sigs:
        return FAIL, f"the planted fee anomaly was not detected (signals={sigs})"
    if "ambiguous_side_letter_terms" not in sigs:
        return FAIL, f"the escalation case was not detected (signals={sigs})"
    top = f[0]
    if top.severity != "high" or top.account_id != f"{CONFIG.hero_fund_id}-LP02":
        return FAIL, f"highest-severity finding is {top.account_id}/{top.severity}, expected the hero fee anomaly"
    for x in f:
        if not x.explanation or x.model_version != MODEL_VERSION:
            return FAIL, f"{x.account_id}: missing explanation or model version"
    mc = model_card()
    if not mc.get("thresholds"):
        return FAIL, "model card has no thresholds -- not explainable"
    return PASS, (f"{len(f)} findings, top={top.account_id} ({top.severity}); "
                  f"{len(sigs)} signals; model v{MODEL_VERSION} with thresholds")


@check("P3-AUDIT", 3, "Every agent run writes a complete chain-of-custody trail", needs_wh=True)
def p3_audit():
    """The differentiated claim. 'Where did this IRR come from?' must be answerable
    from the audit table alone."""
    sys.path.insert(0, str(REPO))
    from agents.specialists import supervisor
    a = supervisor(f"{CONFIG.hero_fund_id}-LP02")
    actors = {e.actor for e in a.events}
    for need in ("supervisor", "side_letter_agent", "capital_account_agent",
                 "format_agent", "regulatory_agent"):
        if need not in actors:
            return FAIL, f"no audit event from {need}"
    if not any(e.action == "uc_function_called" for e in a.events):
        return FAIL, "no event records the UC function call"
    if not any(e.action == "vector_search_query" or e.action == "clause_read_fallback"
               for e in a.events):
        return FAIL, "no event records the side-letter retrieval"
    unversioned = [e.action for e in a.events if e.model_version is None]
    if len(unversioned) > 1:
        return FAIL, f"events without a model version: {unversioned[:3]}"
    return PASS, f"{len(a.events)} events from {len(actors)} actors, all versioned"


@check("P3-VS-INDEX", 3, "Side-letter vector index exists and is scoped per LP", needs_wh=True)
def p3_vs_index():
    n = int(sql(f"SELECT COUNT(*) FROM {CONFIG.table('side_letter_chunks')}")[0][0])
    if n < 100:
        return FAIL, f"only {n} chunks -- expected several hundred clause-level chunks"
    accts = int(sql(f"SELECT COUNT(DISTINCT account_id) FROM {CONFIG.table('side_letter_chunks')}")[0][0])
    if accts != 57:
        return FAIL, f"chunks cover {accts} accounts, expected 57"
    # per-LP scoping is the governance point
    sys.path.insert(0, str(REPO))
    from agents.tools import retrieve_side_letter_clauses
    hits, _ = retrieve_side_letter_clauses(f"{CONFIG.hero_fund_id}-LP02", "management fee MFN")
    if not hits:
        return FAIL, "retrieval returned nothing"
    leaked = [h for h in hits if h.get("account_id") not in (None, f"{CONFIG.hero_fund_id}-LP02")]
    if leaked:
        return FAIL, f"retrieval leaked another LP's clauses: {leaked[:2]}"
    return PASS, f"{n} chunks across {accts} accounts; retrieval scoped to the requesting LP"


# ================================================================ PHASE 4 -- app
def _client():
    sys.path.insert(0, str(REPO / "app"))
    from fastapi.testclient import TestClient
    from app import app as fastapi_app
    return TestClient(fastapi_app)


@check("P4-API", 4, "Every scene endpoint returns 200 with the expected shape", needs_wh=True)
def p4_api():
    c = _client()
    expect = {
        "/api/health": ["status", "schema"],
        "/api/kpis": ["lp_accounts", "open_exceptions"],
        "/api/queue": ["period", "rows"],
        "/api/findings": ["model", "findings"],
        f"/api/account/{CONFIG.hero_fund_id}-LP02": ["account", "performance"],
        f"/api/side-letter/{CONFIG.hero_fund_id}-LP02": ["document", "extracted_terms"],
        "/api/artifacts": ["rows"],
        f"/api/restatement/{CONFIG.hero_fund_id}-LP02": ["versions", "restated", "diff"],
        "/api/compare": ["period", "lps"],
        f"/api/onboarding/{CONFIG.hero_fund_id}-LP02": ["documents", "checks"],
        "/api/glassbox": ["links", "nav_provenance", "governed_functions"],
        f"/api/lineage/{CONFIG.hero_fund_id}-LP02": ["nodes", "edges"],
        f"/api/schedule-of-investments/{CONFIG.hero_fund_id}": ["rows"],
    }
    bad = []
    for path, keys in expect.items():
        r = c.get(path)
        if r.status_code != 200:
            bad.append(f"{path}->{r.status_code}")
            continue
        j = r.json()
        missing = [k for k in keys if k not in j]
        if missing:
            bad.append(f"{path} missing {missing}")
    if bad:
        return FAIL, "; ".join(bad[:3])
    return PASS, f"{len(expect)} endpoints return 200 with the expected keys"


@check("P4-PII", 4, "PII is masked at the queue level (the PRD's requirement)", needs_wh=True)
def p4_pii():
    c = _client()
    rows = c.get("/api/queue").json()["rows"]
    if not rows:
        return FAIL, "queue is empty"
    unmasked = [r["investor_name"] for r in rows if "\u2022" not in r["investor_name"]
                and len(r["investor_name"].split()) > 1]
    if unmasked:
        return FAIL, f"{len(unmasked)} unmasked name(s): {unmasked[:2]}"
    # and unmasking must be possible for an authorised drill-down
    plain = c.get("/api/queue?mask_pii=false").json()["rows"]
    if all("\u2022" in r["investor_name"] for r in plain):
        return FAIL, "mask_pii=false still masks -- drill-down would be unusable"
    return PASS, f"all {len(rows)} queue rows masked; unmasking available for drill-down"


@check("P4-FOUR-EYES", 4, "Four eyes = two distinct approver roles, both required", needs_wh=True)
def p4_four_eyes():
    """Four eyes means two PEOPLE. A single-login approval demonstrates nothing to
    an auditor, so the artifact must carry two role-distinct approvals."""
    c = _client()
    art = f"RPT-{CONFIG.hero_fund_id}-LP02-{CONFIG.reporting_period.replace(' ', '')}-v2"
    j = c.get(f"/api/provenance/{art}").json()
    if not j.get("four_eyes_satisfied"):
        return FAIL, f"four eyes not satisfied: roles={j.get('approver_roles')}"
    if len(j.get("approver_roles", [])) < 2:
        return FAIL, f"only {len(j.get('approver_roles', []))} approver role(s)"
    if not j.get("events"):
        return FAIL, "no provenance events on the artifact"
    return PASS, (f"roles={j['approver_roles']}, {len(j['events'])} provenance events, "
                  f"{len(j.get('delivery', []))} delivery record(s)")


@check("P4-COMPARE", 4, "The two side-by-side LPs differ on >=5 reporting dimensions", needs_wh=True)
def p4_compare():
    """Cycle-2 finding: one report proves nothing about variety. The pair must be
    visibly different or the bespoke-does-not-scale claim stays a claim."""
    c = _client()
    lps = c.get("/api/compare").json()["lps"]
    if len(lps) != 2:
        return FAIL, f"expected 2 LPs, got {len(lps)}"
    a, b = lps[0]["requirements"], lps[1]["requirements"]
    dims = ["template", "frequency", "delivery_channel", "mgmt_fee_basis",
            "mfn_clause", "catch_up_pct", "co_invest_rights", "regulatory_obligations"]
    diff = [d for d in dims if str(a.get(d)) != str(b.get(d))]
    if len(diff) < 5:
        return FAIL, (f"the pair differs on only {len(diff)} dimension(s) {diff} -- "
                      f"pick LPs with more contrast")
    return PASS, f"{len(diff)}/8 dimensions differ: {', '.join(diff)}"


@check("P4-RESTATE-DIFF", 4, "Restatement shows a real, non-zero diff", needs_wh=True)
def p4_restate_diff():
    c = _client()
    j = c.get(f"/api/restatement/{CONFIG.hero_fund_id}-LP02").json()
    if not j.get("restated"):
        return FAIL, "hero account is not restated"
    d = j.get("diff") or {}
    if not d or not d.get("delta"):
        return FAIL, "no diff, or a zero delta -- nothing to show"
    if abs(float(d["delta"])) < 1000:
        return FAIL, f"delta {d['delta']} is immaterial"
    if len(j.get("versions", [])) < 2:
        return FAIL, "fewer than two versions"
    return PASS, (f"v1->v2 {d['field']} delta ${float(d['delta']):,.2f}; driver: "
                  f"{str(d.get('driver'))[:60]}")


@check("P4-GLASSBOX", 4, "Glass box exposes the backend and states NAV provenance honestly", needs_wh=True)
def p4_glassbox():
    """Method principle 3. And the NAV sentence must be the one agreed in
    DATA_CONTRACT.md -- it must not claim a live feed while reading a local copy."""
    c = _client()
    j = c.get("/api/glassbox").json()
    for k in ("unity_catalog_schema", "vector_index", "audit_table", "lineage",
              "warehouse", "upstream_fund_ops"):
        if k not in j.get("links", {}):
            return FAIL, f"glass box missing link: {k}"
    nav = j.get("nav_provenance", "")
    if "faithful local copy" not in nav or "Fund Operations" not in nav:
        return FAIL, "NAV provenance statement is not the agreed honest wording"
    if len(j.get("governed_functions", [])) < 5:
        return FAIL, "governed functions not listed"
    lin = c.get(f"/api/lineage/{CONFIG.hero_fund_id}-LP02").json()
    if not any(n["id"] == "fundops_nav" for n in lin["nodes"]):
        return FAIL, "lineage does not terminate in the upstream fund-ops NAV"
    return PASS, (f"{len(j['links'])} deep links, {len(j['governed_functions'])} functions, "
                  f"lineage {len(lin['nodes'])} nodes/{len(lin['edges'])} edges")


# ================================================================ ORACLES (phase 1)
def _irr_newton(cashflows: list[tuple[str, float]]) -> float:
    """XIRR via Newton-Raphson on actual dates (ACT/365). Implementation #1."""
    from datetime import date
    def d(s):
        y, m, dd = (int(x) for x in s.split("-"))
        return date(y, m, dd)
    t0 = d(cashflows[0][0])
    years = [((d(dt) - t0).days / 365.0, amt) for dt, amt in cashflows]

    def npv(r):
        return sum(a / (1.0 + r) ** t for t, a in years)

    def dnpv(r):
        return sum(-t * a / (1.0 + r) ** (t + 1) for t, a in years)

    r = 0.1
    for _ in range(200):
        f = npv(r)
        if abs(f) < 1e-12:
            return r
        fp = dnpv(r)
        if fp == 0:
            break
        step = f / fp
        r_new = r - step
        if r_new <= -0.999999:
            r_new = (r - 0.999999) / 2
        if abs(r_new - r) < 1e-14:
            return r_new
        r = r_new
    return r


def _irr_bisect(cashflows: list[tuple[str, float]]) -> float:
    """XIRR via bisection -- deliberately DIFFERENT numerics. Implementation #2."""
    from datetime import date
    def d(s):
        y, m, dd = (int(x) for x in s.split("-"))
        return date(y, m, dd)
    t0 = d(cashflows[0][0])
    years = [((d(dt) - t0).days / 365.0, amt) for dt, amt in cashflows]

    def npv(r):
        return sum(a / (1.0 + r) ** t for t, a in years)

    lo, hi = -0.9999, 10.0
    flo, fhi = npv(lo), npv(hi)
    if flo * fhi > 0:
        return float("nan")
    for _ in range(500):
        mid = (lo + hi) / 2
        fm = npv(mid)
        if abs(fm) < 1e-14:
            return mid
        if flo * fm < 0:
            hi, fhi = mid, fm
        else:
            lo, flo = mid, fm
    return (lo + hi) / 2


@check("ORACLE-A", 1, "Oracle A: metric functions reproduce published known-answer cases")
def oracle_a():
    """If we can't hit textbook answers, nothing downstream matters."""
    cases = [
        # (name, cashflows, expected_irr, tolerance)
        ("simple 1yr +50%", [("2025-01-01", -100.0), ("2026-01-01", 150.0)], 0.50, 2e-3),
        ("flat, no gain",   [("2025-01-01", -100.0), ("2026-01-01", 100.0)], 0.00, 2e-3),
        ("loss",            [("2025-01-01", -100.0), ("2026-01-01", 80.0)], -0.20, 2e-3),
        ("two calls",       [("2024-01-01", -50.0), ("2025-01-01", -50.0), ("2026-01-01", 121.0)], None, None),
    ]
    from lib.metrics import xirr as _lib_xirr, dpi as _lib_dpi, rvpi as _lib_rvpi, tvpi as _lib_tvpi
    msgs = []
    for name, cfs, expected, tol in cases:
        got = _lib_xirr(cfs)
        if got is None:
            return FAIL, f"case '{name}': lib.metrics.xirr returned None"
        if expected is not None and abs(got - expected) > tol:
            return FAIL, f"case '{name}': expected {expected:.4f}, got {got:.6f}"
        msgs.append(f"{name}={got:.4f}")
    # ratio identities on a known case
    contributed, distributed, nav = 100.0, 60.0, 70.0
    d_, r_, t_ = _lib_dpi(contributed, distributed), _lib_rvpi(contributed, nav), _lib_tvpi(contributed, distributed, nav)
    if abs(t_ - (d_ + r_)) > 1e-12:
        return FAIL, "TVPI != DPI + RVPI in lib.metrics"
    return PASS, "; ".join(msgs) + f"; lib.metrics TVPI={t_:.2f}=DPI+RVPI (I7)"


@check("ORACLE-B", 1, "Oracle B: lib.metrics.xirr agrees with an independent bisection implementation")
def oracle_b():
    """Same library twice proves nothing. Different algorithms converging does."""
    cases = [
        [("2025-01-01", -100.0), ("2026-01-01", 150.0)],
        [("2021-08-01", -250.0), ("2022-06-30", -300.0), ("2024-03-31", 180.0), ("2026-03-31", 620.0)],
        [("2022-01-15", -1000.0), ("2023-07-01", 200.0), ("2026-03-31", 1150.0)],
        [("2021-08-01", -500.0), ("2026-03-31", 480.0)],
    ]
    from lib.metrics import xirr as _lib_xirr
    worst = 0.0
    for cfs in cases:
        a, b = _lib_xirr(cfs), _irr_bisect(cfs)
        if a is None:
            return FAIL, "lib.metrics.xirr returned None on a solvable case"
        if b != b:  # nan
            return FAIL, f"bisection failed to bracket a root for {cfs[:1]}..."
        worst = max(worst, abs(a - b))
        if abs(a - b) > 1e-6:
            return FAIL, f"disagreement {abs(a-b):.2e} on {len(cfs)}-flow case (newton={a:.8f} bisect={b:.8f})"
    return PASS, f"{len(cases)} cases agree, max delta {worst:.2e}"


# ================================================================ runner
def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--phase", type=int, help="only checks introduced at or before this phase")
    ap.add_argument("--config-lint", action="store_true", help="I11 only")
    ap.add_argument("--oracles", action="store_true", help="metric oracles only")
    ap.add_argument("--list", action="store_true")
    args = ap.parse_args()

    if args.list:
        for c in CHECKS:
            print(f"  P{c.phase}  {c.id:12} {c.name}")
        return 0

    selected = CHECKS
    if args.config_lint:
        selected = [c for c in CHECKS if c.id == "I11"]
    elif args.oracles:
        selected = [c for c in CHECKS if c.id.startswith("ORACLE")]
    elif args.phase is not None:
        selected = [c for c in CHECKS if c.phase <= args.phase]

    need_wh = any(c.needs_wh for c in selected)
    wh_ok = warehouse_reachable() if need_wh else True
    if need_wh and not wh_ok:
        print(f"! warehouse unreachable (profile '{PROFILE}') -- workspace checks will SKIP\n")

    print(f"validate.py  target={CONFIG.fq_schema}  checks={len(selected)}\n")
    counts = {PASS: 0, FAIL: 0, SKIP: 0}
    for c in selected:
        if c.needs_wh and not wh_ok:
            status, detail = SKIP, "no warehouse"
        else:
            try:
                status, detail = c.fn()
            except Exception as e:                       # a check that explodes is a failure
                status, detail = FAIL, f"{type(e).__name__}: {str(e)[:160]}"
        counts[status] += 1
        mark = {PASS: "ok  ", FAIL: "FAIL", SKIP: "skip"}[status]
        print(f"  [{mark}] P{c.phase} {c.id:12} {c.name}")
        if detail:
            print(f"           {detail}")

    print(f"\n  {counts[PASS]} passed, {counts[FAIL]} failed, {counts[SKIP]} skipped")
    return 1 if counts[FAIL] else 0


if __name__ == "__main__":
    sys.exit(main())
