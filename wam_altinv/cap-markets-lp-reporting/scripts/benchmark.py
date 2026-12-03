"""
benchmark.py -- Phase 5 grading of the 20 GENIE_CONTEXT.md benchmark questions.

Each question's EXPECTED answer (from plans/GENIE_CONTEXT.md) is asserted against
the live governed semantic layer via SQL. This grades data-truth: that the answer
an analyst would get from the governed views is the answer the plan committed to.
(The Genie space itself is graded by asking these in NL once it exists; the data
below is the ground truth those NL answers must match.)

Run:  python scripts/benchmark.py         # prints N/20 and a per-question table
Exit: 0 if all pass, 1 otherwise.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from config.demo_config import CONFIG  # noqa: E402

# reuse the agents' SDK-first sql() so grading uses the exact governed path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from agents.tools import sql, rows_as_dicts  # noqa: E402

T = CONFIG.table
HERO = f"{CONFIG.hero_fund_id}-LP02"


def q(stmt: str) -> list[dict]:
    c, r = sql(stmt)
    return rows_as_dicts(c, r)


def approx(a, b, tol) -> bool:
    return a is not None and abs(float(a) - float(b)) <= tol


# Each entry: (id, question, grader) -> grader returns (ok: bool, got: str)
def b01():
    r = q(f"SELECT investor_name, charged_rate_pct, entitled_rate_pct FROM {T('vw_lp_fee_reconciliation')} "
          f"WHERE queue_status='exception_fee_variance'")
    ok = len(r) == 1 and r[0]["account_id" if "account_id" in r[0] else "investor_name"] is not None
    got = f"{len(r)} LP: {r[0]['investor_name']} {r[0]['charged_rate_pct']}% vs {r[0]['entitled_rate_pct']}%" if r else "0"
    return len(r) == 1 and "Ontario" in r[0]["investor_name"], got


def b02():
    r = q(f"SELECT ROUND(fee_variance_usd,2) v FROM {T('lp_capital_accounts')} WHERE account_id='{HERO}'")
    v = float(r[0]["v"]); return approx(v, 1557549.19, 0.01), f"${v:,.2f}"


def b03():
    r = q(f"SELECT investor_name FROM {T('vw_lp_fee_reconciliation')} WHERE queue_status='escalate_ambiguous_terms'")
    return len(r) == 1 and "Alpine" in r[0]["investor_name"], f"{len(r)}: {r[0]['investor_name'] if r else '-'}"


def b04():
    r = q(f"SELECT ROUND(net_irr_pct,2) x FROM {T('vw_lp_performance')} "
          f"WHERE account_id='{HERO}' AND basis='ITD' AND allocation='LP'")
    v = float(r[0]["x"]); return approx(v, 10.80, 0.01), f"{v}%"


def b05():
    r = q(f"SELECT ROUND(dpi,2) d, ROUND(tvpi,2) t, ROUND(rvpi,2) rv FROM {T('vw_lp_performance')} "
          f"WHERE account_id='{HERO}' AND basis='ITD' AND allocation='LP'")
    d, t, rv = float(r[0]["d"]), float(r[0]["t"]), float(r[0]["rv"])
    return approx(d, 0.14, 0.005) and approx(t, 1.38, 0.005) and approx(rv, 1.24, 0.005), f"DPI {d} TVPI {t} RVPI {rv}"


def b06():
    r = q(f"SELECT ROUND(contributed_itd_usd/1e6,2) c, ROUND(commitment_usd/1e6,2) k, "
          f"ROUND(ending_unfunded_usd/1e6,2) u FROM {T('vw_lp_capital_account')} WHERE account_id='{HERO}'")
    c, k, u = float(r[0]["c"]), float(r[0]["k"]), float(r[0]["u"])
    return approx(c, 1962.03, 0.5) and approx(k, 2196.83, 0.5), f"contrib ${c}M commit ${k}M unfunded ${u}M"


def b07():
    r = q(f"SELECT ROUND(100.0*contributed_itd_usd/commitment_usd,1) p FROM {T('vw_lp_capital_account')} "
          f"WHERE account_id='{HERO}'")
    v = float(r[0]["p"]); return approx(v, 89.3, 0.6), f"{v}%"


def b08():
    r = q(f"SELECT COUNT(*) a, COUNT(DISTINCT fund_id) f, COUNT(DISTINCT investor_id) i FROM {T('lp_commitments')}")
    a, f, i = int(r[0]["a"]), int(r[0]["f"]), int(r[0]["i"])
    return a == 57 and f == 12 and i == 10, f"{a} accts / {f} funds / {i} investors"


def b09():
    r = q(f"SELECT COUNT(*) n FROM {T('lp_commitments')} WHERE fund_id='{CONFIG.hero_fund_id}'")
    n = int(r[0]["n"]); return n == 5, f"{n} LPs"


def b10():
    r = q(f"SELECT investor_name, ROUND(dpi,2) d FROM {T('vw_lp_performance')} "
          f"WHERE fund_id='{CONFIG.hero_fund_id}' AND basis='ITD' AND allocation='LP' ORDER BY dpi DESC LIMIT 1")
    return "Alpine" in r[0]["investor_name"], f"{r[0]['investor_name']} DPI {r[0]['d']}"


def b11():
    r = q(f"SELECT company_name, ROUND(moic,2) m FROM {T('vw_schedule_of_investments')} "
          f"WHERE fund_id='{CONFIG.hero_fund_id}' ORDER BY moic DESC LIMIT 1")
    return "Caldwell" in r[0]["company_name"] and approx(float(r[0]["m"]), 2.69, 0.02), \
        f"{r[0]['company_name']} {r[0]['m']}x"


def b12():
    r = q(f"SELECT COUNT(*) n FROM {T('portfolio_companies')} WHERE fund_id='{CONFIG.hero_fund_id}' "
          f"AND status='partially_realized'")
    n = int(r[0]["n"]); return n == 3, f"{n} partially realized"


def b13():
    r = q(f"SELECT ROUND(SUM(fair_value_usd)/1e6,0) fv FROM {T('vw_schedule_of_investments')} "
          f"WHERE fund_id='{CONFIG.hero_fund_id}'")
    fv = float(r[0]["fv"]); return approx(fv, 7719, 60), f"${fv:,.0f}M"


def b14():
    r = q(f"SELECT COUNT(DISTINCT investor_id) n FROM {T('lp_regulatory_obligations')} "
          f"WHERE obligation LIKE 'SFDR%'")
    n = int(r[0]["n"]); return n == 3, f"{n} investors"


def b15():
    r = q(f"SELECT COUNT(DISTINCT investor_id) n FROM {T('lp_regulatory_obligations')} "
          f"WHERE obligation LIKE 'Form PF%'")
    n = int(r[0]["n"]); return n == 4, f"{n} investors"


def b16():
    r = q(f"SELECT template t, COUNT(*) n FROM {T('lp_report_templates')} GROUP BY template")
    m = {row["t"]: int(row["n"]) for row in r}
    ok = m.get("ILPA_v2.0") == 20 and m.get("custom_excel") == 20 and m.get("pdf_bespoke") == 17
    return ok, str(m)


def b17():
    r = q(f"SELECT version, restatement_reason FROM {T('report_artifacts')} "
          f"WHERE account_id='{HERO}' AND version=2 AND restatement_reason IS NOT NULL")
    return len(r) == 1, f"v2 restated: {'yes' if r else 'no'}"


def b18():
    r = q(f"SELECT DISTINCT approver_role FROM {T('report_approvals')} r JOIN {T('report_artifacts')} a "
          f"USING (artifact_id) WHERE a.account_id='{HERO}' AND r.status='approved'")
    roles = sorted(x["approver_role"] for x in r)
    return roles == ["CFO", "Fund Controller"], str(roles)


def b19():
    r = q(f"SELECT COUNT(*) n FROM {T('vw_lp_chain_of_custody')} WHERE account_id='{HERO}'")
    n = int(r[0]["n"]); return n >= 10, f"{n} events"


def b20():
    r = q(f"SELECT ROUND(contributions_usd/1e6,2) c, ROUND(ending_nav_usd/1e6,2) e "
          f"FROM {T('lp_capital_accounts')} WHERE account_id='{HERO}'")
    c, e = float(r[0]["c"]), float(r[0]["e"])
    return approx(c, 20.18, 0.1) and approx(e, 2435.07, 1.0), f"contrib ${c}M endingNAV ${e}M"


BENCH = [
    (1, "LPs whose fees diverge from side letter", b01),
    (2, "Overcharge amount this quarter", b02),
    (3, "Accounts needing review (ambiguous terms)", b03),
    (4, "Hero LP net IRR", b04),
    (5, "Hero LP DPI/TVPI/RVPI", b05),
    (6, "Hero contributed / commitment / unfunded", b06),
    (7, "% of commitment called", b07),
    (8, "Account / fund / investor counts", b08),
    (9, "LPs in the hero fund", b09),
    (10, "Highest DPI in hero fund (trap)", b10),
    (11, "Top company by MOIC", b11),
    (12, "Partially-realised companies", b12),
    (13, "Total portfolio fair value (trap)", b13),
    (14, "SFDR Art 8/9 investors", b14),
    (15, "Form PF investors", b15),
    (16, "Template distribution", b16),
    (17, "Any report restated", b17),
    (18, "Who approved the restatement", b18),
    (19, "Chain of custody length", b19),
    (20, "Hero Q1 contribution + ending NAV", b20),
]


def main() -> int:
    print(f"Grading 20 benchmarks against {CONFIG.fq_schema}\n")
    passed = 0
    for bid, desc, fn in BENCH:
        try:
            ok, got = fn()
        except Exception as e:
            ok, got = False, f"ERROR {type(e).__name__}: {str(e)[:80]}"
        passed += ok
        print(f"  [{'ok ' if ok else 'FAIL'}] Q{bid:>2}  {desc:<42} -> {got}")
    print(f"\n  {passed}/20 benchmarks pass")
    return 0 if passed == 20 else 1


if __name__ == "__main__":
    raise SystemExit(main())
