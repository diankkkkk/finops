"""AI Spend Intelligence — canonical data model.

Pure-Python port of the wireframe's inline JS constants + derived math
(finance-hub-base.html). No third-party deps so it runs anywhere: the seed
script writes these into Unity Catalog (typed tables + a dashboard_sections
JSON payload), and the mock backend serves the identical payload when UC is
unreachable. Money base unit is $K / month; group P&L is $M / month.
"""
from __future__ import annotations

import os


def _genie_space_url() -> str:
    """Deep link to the Genie space in the workspace (opens the Genie agent)."""
    host = (os.getenv("DATABRICKS_HOST") or "https://fe-vm-naeem-serverless-demo.cloud.databricks.com").strip().rstrip("/")
    if host and not host.startswith("http"):
        host = "https://" + host
    space = os.getenv("GENIE_SPACE_ID", "01f19cea88251780b283f2ae1389a5ed")
    return f"{host}/genie/rooms/{space}" if host and space else ""

# ---------------------------------------------------------------------------
# ONE TAXONOMY — 5 revenue-earning LOBs, then 6 cost centres. Fixed order.
# spend / budget are $K per month.
# ---------------------------------------------------------------------------
TAX = [
    {"name": "Retail Banking", "short": "Retail Banking", "kind": "lob", "spend": 980, "budget": 880, "mom": 12, "frontier": 64, "attr": "Request tags"},
    {"name": "Commercial Banking", "short": "Commercial Bkg", "kind": "lob", "spend": 620, "budget": 690, "mom": 4, "frontier": 58, "attr": "Request tags"},
    {"name": "Institutional Banking (incl. Markets)", "short": "Institutional", "kind": "lob", "spend": 745, "budget": 700, "mom": 9, "frontier": 71, "attr": "Request tags"},
    {"name": "Payments", "short": "Payments", "kind": "lob", "spend": 560, "budget": 630, "mom": 6, "frontier": 49, "attr": "Request tags"},
    {"name": "P&C / Life Insurance", "short": "P&C / Life", "kind": "lob", "spend": 430, "budget": 500, "mom": 3, "frontier": 55, "attr": "Budget policy"},
    {"name": "Claims", "short": "Claims", "kind": "cc", "spend": 512, "budget": 460, "mom": 15, "frontier": 76, "attr": "Request tags"},
    {"name": "Finance", "short": "Finance", "kind": "cc", "spend": 188, "budget": 230, "mom": 2, "frontier": 52, "attr": "Budget policy"},
    {"name": "Operations", "short": "Operations", "kind": "cc", "spend": 396, "budget": 380, "mom": 7, "frontier": 45, "attr": "Budget policy"},
    {"name": "Technology", "short": "Technology", "kind": "cc", "spend": 604, "budget": 680, "mom": 5, "frontier": 68, "attr": "Request tags"},
    {"name": "HR", "short": "HR", "kind": "cc", "spend": 96, "budget": 120, "mom": -2, "frontier": 40, "attr": "Workspace"},
    {"name": "Others", "short": "Others", "kind": "cc", "spend": 142, "budget": 165, "mom": 1, "frontier": 44, "attr": "Workspace"},
]
LOBS = [r for r in TAX if r["kind"] == "lob"]
CCS = [r for r in TAX if r["kind"] == "cc"]
LOB_COUNT = len(LOBS)
GROUP_SPEND = sum(r["spend"] for r in TAX)
GROUP_BUDGET = sum(r["budget"] for r in TAX)

ALLOC = {
    "Claims": {"basis": "Claim volume", "shares": [0, 0, 0, 0, 1.00]},
    "Finance": {"basis": "Revenue share", "shares": [0.32, 0.22, 0.24, 0.14, 0.08]},
    "Operations": {"basis": "Transaction volume", "shares": [0.38, 0.16, 0.12, 0.26, 0.08]},
    "Technology": {"basis": "Application & seat count", "shares": [0.30, 0.18, 0.24, 0.18, 0.10]},
    "HR": {"basis": "Headcount", "shares": [0.34, 0.20, 0.18, 0.16, 0.12]},
    "Others": {"basis": "Revenue share", "shares": [0.30, 0.22, 0.22, 0.16, 0.10]},
}
CC_COLOR = {"Claims": "#ee9b00", "Finance": "#4caf50", "Operations": "#1b7f79", "Technology": "#5b7794", "HR": "#81c784", "Others": "#a5d6a7"}

LOBFIN = {
    "Retail Banking": {"revenue": 248, "opex": 158, "runShare": 0.72},
    "Commercial Banking": {"revenue": 143, "opex": 79, "runShare": 0.64},
    "Institutional Banking (incl. Markets)": {"revenue": 133, "opex": 78, "runShare": 0.55},
    "Payments": {"revenue": 96, "opex": 48, "runShare": 0.61},
    "P&C / Life Insurance": {"revenue": 81, "opex": 54, "runShare": 0.81},
}

# Workforce — Workday-style headcount by org unit: planned (budget), forecast and
# current (actual) FTE, plus a fully-loaded annual cost per FTE ($K). The story the
# CFO cares about: as AI/token spend rises, headcount runs below plan and the people
# cost of that gap is avoided. Units with heavy AI substitution (Claims triage, Ops
# automation) carry the biggest FTE gap. Keyed by every entity in TAX.
HEADCOUNT = {
    "Retail Banking": {"budget": 3200, "forecast": 3110, "actual": 3040, "cost_k": 116},
    "Commercial Banking": {"budget": 1450, "forecast": 1420, "actual": 1405, "cost_k": 138},
    "Institutional Banking (incl. Markets)": {"budget": 1100, "forecast": 1075, "actual": 1062, "cost_k": 208},
    "Payments": {"budget": 900, "forecast": 882, "actual": 868, "cost_k": 134},
    "P&C / Life Insurance": {"budget": 1350, "forecast": 1318, "actual": 1300, "cost_k": 124},
    "Claims": {"budget": 1600, "forecast": 1512, "actual": 1468, "cost_k": 94},
    "Finance": {"budget": 620, "forecast": 602, "actual": 590, "cost_k": 152},
    "Operations": {"budget": 1900, "forecast": 1795, "actual": 1742, "cost_k": 89},
    "Technology": {"budget": 1250, "forecast": 1240, "actual": 1232, "cost_k": 176},
    "HR": {"budget": 320, "forecast": 308, "actual": 300, "cost_k": 118},
    "Others": {"budget": 480, "forecast": 474, "actual": 470, "cost_k": 108},
}
# Fully-loaded workforce cost, $K/month, for a unit at a given FTE count.
def people_cost_mo_k(fte: float, cost_k: float) -> float:
    return fte * cost_k / 12.0

FRONTIER = [
    {"name": "Anthropic — Claude", "short": "Anthropic", "color": "#2e7d32", "share": 0.56},
    {"name": "OpenAI — GPT", "short": "OpenAI", "color": "#1b7f79", "share": 0.29},
    {"name": "Google — Gemini", "short": "Google", "color": "#5b7794", "share": 0.15},
]
NONFRONTIER = [
    {"name": "Open-weight — Llama · Mistral · DBRX", "short": "Open-weight", "color": "#81c784", "share": 0.69},
    {"name": "Fine-tuned / task models", "short": "Fine-tuned", "color": "#a5d6a7", "share": 0.31},
]
SURFACES = [
    {"name": "AI Gateway (external routing)", "color": "#2e7d32", "share": 0.4324},
    {"name": "AI Functions", "color": "#1b7f79", "share": 0.2067},
    {"name": "Vector Search", "color": "#4caf50", "share": 0.1555},
    {"name": "Genie / AI-BI", "color": "#81c784", "share": 0.1176},
    {"name": "Agents & MCP", "color": "#a5d6a7", "share": 0.0878},
]

MONTHS = ["Feb", "Mar", "Apr", "May", "Jun", "Jul"]
AI_TREND = [4180, 4390, 4610, 4870, 5080, GROUP_SPEND]  # $K/mo
OPEX_STACKS = [
    {"name": "Cost of Operations", "color": "#8c1d18", "values": [218, 221, 224, 228, 231, 234]},
    {"name": "Corporate Functions", "color": "#c62828", "values": [58, 59, 59, 60, 61, 62]},
    {"name": "Marketing & Distribution", "color": "#e05252", "values": [26, 26, 27, 27, 28, 28]},
    {"name": "Technology (non-AI)", "color": "#ef9a9a", "values": [62, 63, 64, 65, 66, 67]},
    {"name": "AI Platform", "color": "#ee9b00", "hot": True, "values": [round(v / 1000, 2) for v in AI_TREND]},
    {"name": "Other", "color": "#f5c6c2", "values": [19, 19, 20, 20, 21, 21]},
]
OPEX_BUDGET = {"name": "Budgeted Opex", "color": "#7f1d1d", "values": [392, 396, 400, 405, 410, 414]}
REVENUE = [650, 661, 669, 681, 690, 701]  # $M/mo
IT_BUDGET_MO = 92  # $M/mo

RISK = [
    {"entity": "Retail Banking", "init": "Fraud Detection Copilot", "prov": "Anthropic — Claude", "p": 91, "exp": "$4.2B deposits monitored"},
    {"entity": "Claims", "init": "Claims Triage & Adjudication", "prov": "Anthropic — Claude", "p": 88, "exp": "$1.9B claims paid / yr"},
    {"entity": "Payments", "init": "Real-time AML Screening", "prov": "OpenAI — GPT", "p": 84, "exp": "42M transactions / day"},
    {"entity": "Institutional Banking (incl. Markets)", "init": "Research & Desk Copilot", "prov": "Anthropic — Claude", "p": 77, "exp": "$2.4B trading revenue"},
    {"entity": "Technology", "init": "Engineering Copilot", "prov": "OpenAI — GPT", "p": 73, "exp": "3,100 engineers"},
    {"entity": "P&C / Life Insurance", "init": "Underwriting Assistant", "prov": "Google — Gemini", "p": 68, "exp": "$680M written premium"},
]

GENIE_QUESTIONS = [
    "Which cost centres drive the most AI spend before reallocation?",
    "Where are we spending on frontier models that open-weight could cover?",
    "Which LOBs and cost centres are about to overrun their AI budget?",
]

# Budget owner per entity — used by the "Nudge owner" email action.
OWNERS = {
    "Retail Banking": {"owner": "Marcus Bell", "title": "Head of Retail Banking"},
    "Commercial Banking": {"owner": "Elena Duarte", "title": "Head of Commercial Banking"},
    "Institutional Banking (incl. Markets)": {"owner": "James Whitfield", "title": "Head of Institutional Banking"},
    "Payments": {"owner": "Aisha Khan", "title": "Head of Payments"},
    "P&C / Life Insurance": {"owner": "Tomás Herrera", "title": "Head of Insurance"},
    "Claims": {"owner": "Nadia Volkov", "title": "VP, Claims Operations"},
    "Finance": {"owner": "Priya Rao", "title": "Chief Financial Officer"},
    "Operations": {"owner": "Kenji Watanabe", "title": "COO"},
    "Technology": {"owner": "David Okafor", "title": "Chief AI Officer"},
    "HR": {"owner": "Grace Lin", "title": "CHRO"},
    "Others": {"owner": "Sara Lindqvist", "title": "Head of AI FinOps"},
}

# ------------------------- filter dimensions -------------------------------
# Per-entity weight vectors across Region / Workspace + a Legal Entity mapping.
# The client multiplies each entity's $ by the selected slice's weight and
# re-sums (recomputing ratios) so every KPI/chart updates instantly, no refetch.
REGIONS = ["Americas", "EMEA", "APAC"]
WORKSPACES = ["prod-analytics", "prod-serving", "sandbox-dev"]
LEGAL_ENTITIES = ["HoldCo Corp", "Bank NA", "Bank International", "Insurance Co"]
LEGAL_OF = {
    "Retail Banking": "Bank NA", "Commercial Banking": "Bank NA",
    "Institutional Banking (incl. Markets)": "Bank International", "Payments": "Bank NA",
    "P&C / Life Insurance": "Insurance Co", "Claims": "Insurance Co",
    "Finance": "HoldCo Corp", "Operations": "HoldCo Corp", "Technology": "HoldCo Corp",
    "HR": "HoldCo Corp", "Others": "HoldCo Corp",
}
# deterministic region/workspace weights (vary by entity, sum to 1)
def _weights(seed, buckets):
    raw = [((seed * (i + 3) * 97 + 31) % 100) / 100 + 0.15 for i in range(len(buckets))]
    tot = sum(raw)
    return {b: round(w / tot, 3) for b, w in zip(buckets, raw)}

ENTITY_DIMS = {}
for _i, _r in enumerate(TAX):
    ENTITY_DIMS[_r["name"]] = {
        "legal": LEGAL_OF[_r["name"]],
        "region": _weights(_i + 1, REGIONS),
        "workspace": _weights(_i + 5, WORKSPACES),
    }

# Provider filter options (frontier 3 + open-weight tiers)
PROVIDER_FILTER = ["Anthropic", "OpenAI", "Google", "Open-weight", "Fine-tuned"]

# --------------------------------- personas --------------------------------
# Each persona reframes Key Insights, KPI order/emphasis, header identity, and
# Genie starter chips. kpi_order indexes into the KPI list built in compute().
PERSONAS = [
    {"id": "cfo", "name": "Priya Rao", "role": "Chief Financial Officer", "avatar": "PR",
     "kpi_order": [0, 6, 1, 2, 5, 4, 3], "kpi_hot": [0, 6],
     "chips": [
         "How does AI spend compare to budget across the group this month?",
         "How does rising AI spend track against headcount and workforce cost by org unit?",
         "What is AI as a percent of opex and revenue, and how fast is it growing?",
     ]},
    {"id": "caio", "name": "David Okafor", "role": "Chief AI Officer", "avatar": "DO",
     "kpi_order": [3, 4, 1, 0, 6, 5, 2], "kpi_hot": [3, 4],
     "chips": [
         "Where are we spending on frontier models that open-weight could cover?",
         "Which initiatives route more than half their calls through one provider?",
         "What is the split of AI spend across platform surfaces?",
     ]},
    {"id": "finops", "name": "Sara Lindqvist", "role": "Head of AI FinOps & Governance", "avatar": "SL",
     "kpi_order": [5, 4, 0, 6, 1, 2, 3], "kpi_hot": [5, 4],
     "chips": [
         "Which LOBs and cost centres are over or approaching their AI budget?",
         "How much AI spend is governed under a budget policy versus untracked?",
         "Which cost centres drive the most AI spend before reallocation?",
     ]},
    {"id": "lob", "name": "Marcus Bell", "role": "Head of Retail Banking", "avatar": "MB",
     "kpi_order": [0, 6, 3, 2, 1, 4, 5], "kpi_hot": [0, 6],
     "chips": [
         "What is Retail Banking's AI spend and how much is charged back from cost centres?",
         "How is Retail Banking's AI spend split between run-the-bank and change-the-bank?",
         "Is Retail Banking over its AI budget, and what is driving it?",
     ]},
]


# --------------------------- formatting helpers ----------------------------
def fmtK(k: float) -> str:
    s = "-" if k < 0 else ""
    a = abs(k)
    if a >= 1000:
        v = round(a / 1000, 2)
        txt = ("%.2f" % v).rstrip("0").rstrip(".")
        return f"{s}${txt}M"
    return f"{s}${round(a)}K"


def fmtM(m: float) -> str:
    return "$%dM" % round(m) if m >= 100 else "$%sM" % ("%.1f" % m)


def pct(v: float, dp: int = 1) -> str:
    return f"{v:.{dp}f}%"


def compactInt(n: float) -> str:
    a = abs(n)
    if a >= 1000:
        v = ("%.1f" % (a / 1000)).rstrip("0").rstrip(".")
        return f"{v}K"
    return str(round(n))


def _median(arr):
    s = sorted(arr)
    n = len(s)
    m = n // 2
    return s[m] if n % 2 else (s[m - 1] + s[m]) / 2


# --------------------------- derived aggregates ----------------------------
def compute():
    opex_totals = [sum(s["values"][i] for s in OPEX_STACKS) for i in range(len(MONTHS))]
    ai_pct_opex = [AI_TREND[i] / 1000 / opex_totals[i] * 100 for i in range(len(MONTHS))]
    ai_pct_rev = [AI_TREND[i] / 1000 / REVENUE[i] * 100 for i in range(len(MONTHS))]
    LAST = len(MONTHS) - 1

    frontier_dollars = sum(r["spend"] * r["frontier"] / 100 for r in TAX)
    frontier_pct = frontier_dollars / GROUP_SPEND * 100
    open_pct = 100 - frontier_pct

    # reallocation
    alloc_matrix = []
    for cc in CCS:
        a = ALLOC[cc["name"]]
        alloc_matrix.append({
            "cc": cc, "basis": a["basis"], "shares": a["shares"],
            "amounts": [cc["spend"] * s for s in a["shares"]],
        })
    lob_net = []
    for li, lob in enumerate(LOBS):
        allocated = sum(m["amounts"][li] for m in alloc_matrix)
        net = lob["spend"] + allocated
        fdollars = lob["spend"] * lob["frontier"] / 100 + sum(m["amounts"][li] * m["cc"]["frontier"] / 100 for m in alloc_matrix)
        lob_net.append({"lob": lob, "direct": lob["spend"], "allocated": allocated, "net": net, "frontier": fdollars / net * 100})

    # run / change
    run_change = []
    for n in lob_net:
        f = LOBFIN[n["lob"]["name"]]
        run = n["net"] * f["runShare"]
        change = n["net"] * (1 - f["runShare"])
        run_change.append({
            "name": n["lob"]["name"], "short": n["lob"]["short"], "net": n["net"],
            "run": run, "change": change,
            "runPctOpex": run / 1000 / f["opex"] * 100, "changePctRev": change / 1000 / f["revenue"] * 100,
            "opex": f["opex"], "revenue": f["revenue"],
        })
    run_total = sum(r["run"] for r in run_change)
    change_total = sum(r["change"] for r in run_change)
    group_opex = opex_totals[LAST]
    group_rev = REVENUE[LAST]

    variance = (GROUP_SPEND - GROUP_BUDGET) / GROUP_BUDGET * 100
    at_risk = len([r for r in TAX if r["spend"] / r["budget"] >= 1.0])
    cc_total = sum(r["spend"] for r in CCS)
    top_cc = sorted(CCS, key=lambda r: -r["spend"])[0]

    # ---- KPI tiles ----
    kpis = [
        {"t": "AI Spend (Actual vs. Budget)", "v": fmtK(GROUP_SPEND), "vc": "ink",
         "d": ("▲ %.1f%% vs %s budget" % (abs(variance), fmtK(GROUP_BUDGET))) if variance > 0 else ("▼ %.1f%% vs %s budget" % (abs(variance), fmtK(GROUP_BUDGET))),
         "dir": "down" if variance > 0 else "up"},
        {"t": "AI as % of Opex", "v": pct(ai_pct_opex[LAST], 2), "vc": "ai", "hot": True,
         "d": "▲ %.2fpp since %s" % (ai_pct_opex[LAST] - ai_pct_opex[0], MONTHS[0]), "dir": "down"},
        {"t": "AI as % of Revenue", "v": pct(ai_pct_rev[LAST], 2), "vc": "ink",
         "d": "▲ %.2fpp since %s" % (ai_pct_rev[LAST] - ai_pct_rev[0], MONTHS[0]), "dir": "down"},
        {"t": "Frontier vs. Open-weight", "v": "%d / %d" % (round(frontier_pct), round(open_pct)), "vc": "ink",
         "d": "frontier-heavy" if frontier_pct >= 60 else "balanced", "dir": ""},
        {"t": "Governance Coverage", "v": "68%", "vc": "ai", "d": "traced to a named LOB or cost centre", "dir": ""},
        {"t": "Budgets At Risk", "v": str(at_risk), "vc": "crit", "d": "of %d LOBs & cost centres" % len(TAX), "dir": ""},
    ]

    # ---- workforce leverage (AI spend vs. headcount / people cost) ----
    hc_budget_total = sum(h["budget"] for h in HEADCOUNT.values())
    hc_actual_total = sum(h["actual"] for h in HEADCOUNT.values())
    workforce_mo = sum(people_cost_mo_k(h["actual"], h["cost_k"]) for h in HEADCOUNT.values())  # $K/mo
    avoided_mo = sum(people_cost_mo_k(h["budget"] - h["actual"], h["cost_k"]) for h in HEADCOUNT.values())
    fte_gap = hc_budget_total - hc_actual_total
    ai_pct_workforce = GROUP_SPEND / workforce_mo * 100 if workforce_mo else 0
    ai_growth = round((AI_TREND[LAST] / AI_TREND[0] - 1) * 100)
    hc_trend = [round(hc_budget_total - (hc_budget_total - hc_actual_total) * i / (len(MONTHS) - 1)) for i in range(len(MONTHS))]

    # 7th KPI tile — the executive read the review asked for
    kpis.append({
        "t": "AI Spend vs. Workforce Cost", "v": pct(ai_pct_workforce, 1), "vc": "ink", "hot": True,
        "d": "▲ AI · ▼ %d FTE vs plan" % fte_gap, "dir": "up",
    })

    workforce_rows = []
    for r in TAX:
        h = HEADCOUNT[r["name"]]
        pc = people_cost_mo_k(h["actual"], h["cost_k"])
        workforce_rows.append({
            "name": r["name"], "short": r["short"], "kind": r["kind"],
            "hc_budget": h["budget"], "hc_actual": h["actual"], "delta_fte": h["budget"] - h["actual"],
            "people_cost_k": round(pc), "ai_spend_k": r["spend"],
            "ai_pct_people": round(r["spend"] / pc * 100, 1) if pc else 0,
        })
    workforce = {
        "months": MONTHS, "ai_trend": AI_TREND, "hc_trend": hc_trend,
        "workforce_mo_k": round(workforce_mo), "avoided_mo_k": round(avoided_mo), "fte_gap": fte_gap,
        "hc_actual_total": hc_actual_total, "hc_budget_total": hc_budget_total,
        "ai_pct_workforce": round(ai_pct_workforce, 2),
        "stats": [
            {"k": "Workforce cost", "n": fmtK(workforce_mo), "sub": "fully-loaded people cost, per month"},
            {"k": "Headcount vs. plan", "n": "▼ %d FTE" % fte_gap, "good": True,
             "sub": "%s of %s budgeted FTE" % (compactInt(hc_actual_total), compactInt(hc_budget_total))},
            {"k": "People cost avoided", "n": "%s/mo" % fmtK(avoided_mo), "good": True,
             "sub": "≈ %s/yr as AI absorbs volume" % fmtK(avoided_mo * 12)},
            {"k": "AI spend as % of workforce", "n": pct(ai_pct_workforce, 1),
             "sub": "%s/mo AI vs %s/mo people" % (fmtK(GROUP_SPEND), fmtK(workforce_mo))},
        ],
        "rows": workforce_rows,
        "hook": ("💡 AI Platform spend is up <b>▲%d%% since %s</b>, while group headcount has run <b>%d FTE below plan</b> — "
                 "<b>%s/mo</b> of workforce cost the group did not add. The relationship is directional, not lockstep, "
                 "but at CFO altitude the trend is unmistakable: token spend up, people cost down.")
                % (ai_growth, MONTHS[0], fte_gap, fmtK(avoided_mo)),
    }

    # ---- exec insights ----
    over = sorted([r for r in TAX if r["spend"] / r["budget"] >= 1.0], key=lambda r: -(r["spend"] / r["budget"]))
    insights = [
        {"cls": "insight", "bulb": "💡", "jump": "sec-opex", "act": "See the opex view",
         "html": ("<b>AI Platform spend is %s/month</b> <span class='pct warn'>(%s of group opex)</span>. "
                  "It has grown %d%% since %s while total opex grew %d%% — which is why it now needs its own expense line rather than sitting inside Technology.")
                 % (fmtK(GROUP_SPEND), pct(ai_pct_opex[LAST], 2), round((AI_TREND[LAST] / AI_TREND[0] - 1) * 100), MONTHS[0], round((opex_totals[LAST] / opex_totals[0] - 1) * 100))},
        {"cls": "insight crit", "bulb": "💡", "jump": "sec-control", "act": "Open spend controls",
         "html": ("<b>%d of %d LOBs and cost centres are at or over budget</b> <span class='pct bad'>(%s)</span>. "
                  "Group-wide AI spend is still %s plan, so the problem is distribution, not the total — the overruns are funded by underspend elsewhere.")
                 % (len(over), len(TAX), " · ".join("%s %d%%" % (r["short"], round(r["spend"] / r["budget"] * 100)) for r in over[:3]),
                    ("%.1f%% under" % abs(variance)) if variance < 0 else ("%.1f%% over" % variance))},
        {"cls": "insight good", "bulb": "💡", "jump": "sec-realloc", "act": "See the reallocation",
         "html": ("<b>%s of AI spend sits in cost centres, not in a revenue-earning LOB</b> <span class='pct ok'>(%d%% of the total)</span>. "
                  "%s alone is %s. Until it is reallocated, every LOB P&L understates what AI actually costs it.")
                 % (fmtK(cc_total), round(cc_total / GROUP_SPEND * 100), top_cc["name"], fmtK(top_cc["spend"]))},
    ]

    # ---- opex section ----
    opex = {
        "months": MONTHS,
        "stacks": OPEX_STACKS,
        "budget": OPEX_BUDGET,
        "totals": [round(v, 2) for v in opex_totals],
        "ai_pct_opex": [round(v, 3) for v in ai_pct_opex],
        "ai_pct_rev": [round(v, 3) for v in ai_pct_rev],
        "revenue": REVENUE,
        "ai_trend": AI_TREND,
        "stats": [
            {"k": "AI as % of opex", "n": pct(ai_pct_opex[LAST], 2), "sub": "was %s in %s" % (pct(ai_pct_opex[0], 2), MONTHS[0])},
            {"k": "AI as % of revenue", "n": pct(ai_pct_rev[LAST], 2), "sub": "was %s in %s" % (pct(ai_pct_rev[0], 2), MONTHS[0])},
            {"k": "MoM growth", "n": "▲ %d%%" % round((AI_TREND[LAST] / AI_TREND[LAST - 1] - 1) * 100), "sub": "vs ▲1% for total opex", "bad": True},
        ],
        "hook": ("💡 <b>AI Platform</b> is the fastest-growing opex category — <b>▲%d%% since %s</b>, "
                 "and every other category is growing under 8%%. The next question is what it is being spent on, and with which provider.")
                % (round((AI_TREND[LAST] / AI_TREND[0] - 1) * 100), MONTHS[0]),
    }

    # ---- providers / cockpit ----
    providers = {
        "tax": TAX,
        "lob_count": LOB_COUNT,
        "frontier": FRONTIER,
        "nonfrontier": NONFRONTIER,
        "surfaces": SURFACES,
        "frontier_pct": round(frontier_pct, 1),
        "open_pct": round(open_pct, 1),
        "frontier_dollars": round(frontier_dollars, 1),
        "live": {"provider": False, "surface": False},   # overlaid by backend when live views resolve
        "roster": [],
        "telemetry": {},
        "method_provider": ("Method: provider share comes off the destination model on every gateway row — a fact, not an estimate. "
                            "Frontier share is measured per LOB and cost centre (Claims is the most frontier-heavy at 76%%, HR the least at 40%%), "
                            "then split across the three frontier providers at the group ratio."),
        "method_surface": ("Method: surface is the billing meter each request lands on (gateway, AI Functions, Vector Search, Genie, Agents/MCP). "
                          "The live build reads each surface's share from system.billing.usage over the last 30 days."),
    }

    # ---- genie ----
    top_ccs = sorted(CCS, key=lambda r: -r["spend"])[:3]
    genie = {
        "questions": GENIE_QUESTIONS,
        "answers": [
            ("<b>%s</b> are the three largest cost-centre consumers — together %d%% of group AI spend. "
             "After reallocation, all of Claims lands on P&C / Life Insurance, and Technology spreads across all five LOBs on seat count.")
            % (", ".join("%s (%s)" % (r["name"], fmtK(r["spend"])) for r in top_ccs), round(sum(r["spend"] for r in top_ccs) / GROUP_SPEND * 100)),
            ("Frontier providers are <b>%d%% of AI spend (%s/mo)</b>. <b>Claims (76%% frontier)</b> and <b>Institutional Banking (71%%)</b> "
             "are the most frontier-weighted. Flagged by spend, not task-suitability — validate with Model Risk before substituting.")
            % (round(frontier_pct), fmtK(frontier_dollars)),
            ("<b>%s</b>. The two at 111%% are already over; set a cap or an alert from the Control module. "
             "Note that two of the four are cost centres, so the overrun shows up in a LOB P&L only after reallocation.")
            % (", ".join("%s (%d%%)" % (r["name"], round(r["spend"] / r["budget"] * 100)) for r in sorted(TAX, key=lambda r: -(r["spend"] / r["budget"]))[:4])),
        ],
    }

    # ---- control ----
    control_rows = sorted(
        [{"name": r["name"], "kind": r["kind"], "spend": r["spend"], "budget": r["budget"], "util": r["spend"] / r["budget"] * 100} for r in TAX],
        key=lambda b: -b["util"])
    control = {
        "stats": [
            {"k": "Governed coverage", "n": "68%", "sub": "of AI spend sits under a budget policy", "good": True},
            {"k": "Active budgets", "n": "24", "sub": "5 LOB · 6 cost centre · 9 team · 4 project"},
            {"k": "At or over budget", "n": str(at_risk), "sub": "of %d tracked budgets" % len(TAX), "bad": True},
        ],
        "rows": [{**b, "util": round(b["util"], 1),
                  "owner": OWNERS.get(b["name"], {}).get("owner", "—"),
                  "owner_title": OWNERS.get(b["name"], {}).get("title", ""),
                  "status": "critical" if b["util"] >= 108 else ("warning" if b["util"] >= 90 else "good")} for b in control_rows],
    }

    # ---- reallocation ----
    realloc_rows = []
    for m in alloc_matrix:
        top = max(range(len(m["shares"])), key=lambda i: m["shares"][i])
        realloc_rows.append({
            "cc": m["cc"]["name"], "spend": m["cc"]["spend"], "basis": m["basis"],
            "top_lob": LOBS[top]["name"], "top_share": round(m["shares"][top] * 100),
            "color": CC_COLOR[m["cc"]["name"]], "amounts": [round(a) for a in m["amounts"]],
            "owner": OWNERS.get(m["cc"]["name"], {}).get("owner", "—"),
        })
    realloc = {
        "cc_total": cc_total,
        "cc_pct": round(cc_total / GROUP_SPEND * 100),
        "lob_net": [{"name": n["lob"]["name"], "short": n["lob"]["short"], "direct": round(n["direct"]),
                     "allocated": round(n["allocated"]), "net": round(n["net"])} for n in lob_net],
        "rows": realloc_rows,
        "total_to_pc": round(sum(m["amounts"][4] for m in alloc_matrix) / cc_total * 100),
        "cc_colors": CC_COLOR,
        "cc_order": [cc["name"] for cc in CCS],
    }

    # ---- value lens ----
    value = {
        "cells": [
            {"cls": "run", "lane": "Run the Bank", "k": "AI spend — run", "n": fmtK(run_total),
             "sub": "%d%% of group AI spend. Keeping today's products, channels and controls running." % round(run_total / GROUP_SPEND * 100)},
            {"cls": "run", "lane": "Run the Bank", "k": "AI spend as % of opex", "n": pct(run_total / 1000 / group_opex * 100, 2),
             "sub": "Measured against %s/mo group opex — the right denominator for an operating cost." % fmtM(group_opex)},
            {"cls": "change", "lane": "Change the Bank", "k": "AI spend — change", "n": fmtK(change_total),
             "sub": "%d%% of group AI spend. New products, new channels, migration and build work." % round(change_total / GROUP_SPEND * 100)},
            {"cls": "change", "lane": "Change the Bank", "k": "AI spend as % of revenue", "n": pct(change_total / 1000 / group_rev * 100, 2),
             "sub": "Measured against %s/mo group revenue — the right denominator for an investment." % fmtM(group_rev)},
        ],
        "points": [{"name": r["name"], "short": r["short"], "x": round(r["runPctOpex"], 3), "y": round(r["changePctRev"], 3),
                    "net": round(r["net"]), "run": round(r["run"]), "change": round(r["change"]),
                    "opex": r["opex"], "revenue": r["revenue"]} for r in run_change],
        "median_x": round(_median([r["runPctOpex"] for r in run_change]), 3),
        "median_y": round(_median([r["changePctRev"] for r in run_change]), 3),
    }

    # ---- provider risk ----
    by_prov = " · ".join("%s %d%%" % (p["short"], round(frontier_pct * p["share"])) for p in FRONTIER)
    risk = {
        "sub": ("Drill-down from the provider view above: same spend, read as concentration risk. Group mix is <b>%s · open-weight %d%%</b> — "
                "but the risk is per initiative. These route more than half their AI calls through a single provider, so an outage, a deprecation or a price move "
                "lands straight on the business outcome in the last column.") % (by_prov, round(open_pct)),
        "rows": RISK,
        "method": ("Method: spend share by destination provider is a fact on every gateway row. Concentration = initiatives with >50%% of calls "
                   "on one provider, joined to the risk register for the exposure column. Showing 6 of 9 flagged."),
    }

    # ---- persona-scoped Key Insights (pre-authored, demo-stable) ----
    retail = next(r for r in LOBS if r["name"] == "Retail Banking")
    retail_net = next(n for n in lob_net if n["lob"]["name"] == "Retail Banking")
    top_conc = sorted(RISK, key=lambda r: -r["p"])[:2]
    persona_insights = {
        "cfo": insights,  # the default group-CFO framing built above
        "caio": [
            {"cls": "insight", "bulb": "🧠", "jump": "sec-mix", "act": "Open the provider mix",
             "html": ("<b>Frontier models are %d%% of AI spend (%s/mo)</b> <span class='pct warn'>(open-weight %d%%)</span>. "
                      "The gateway is routing across %d external providers — provider mix is measured off the destination model on every call, not estimated.")
                     % (round(frontier_pct), fmtK(frontier_dollars), round(open_pct), 3)},
            {"cls": "insight crit", "bulb": "🧠", "jump": "sec-risk", "act": "Review concentration",
             "html": ("<b>%s route &gt;%d%% of their AI calls through a single provider</b> <span class='pct bad'>(%s at %d%%, %s at %d%%)</span>. "
                      "A deprecation or price move on one provider lands straight on these outcomes — stage fallbacks in the gateway.")
                     % ("Two flagship initiatives", 50, top_conc[0]["entity"], top_conc[0]["p"], top_conc[1]["entity"], top_conc[1]["p"])},
            {"cls": "insight good", "bulb": "🧠", "jump": "sec-mix", "act": "See surface mix",
             "html": ("<b>Claims is the most frontier-heavy unit at 76%%</b>, HR the least at 40%%. Where task-suitability allows, shifting frontier "
                      "traffic to open-weight is the biggest single lever on unit cost — start with the surfaces carrying the most external routing.")}
        ],
        "finops": [
            {"cls": "insight crit", "bulb": "🛡️", "jump": "sec-control", "act": "Open spend controls",
             "html": ("<b>%d of %d budgets are at or over plan</b> <span class='pct bad'>(%s)</span>. "
                      "Set a cap or alert on the two at 111%% before month-end — they are funded today by underspend elsewhere, which masks the breach at group level.")
                     % (len(over), len(TAX), " · ".join("%s %d%%" % (r["short"], round(r["spend"] / r["budget"] * 100)) for r in over[:3]))},
            {"cls": "insight", "bulb": "🛡️", "jump": "sec-control", "act": "See coverage",
             "html": ("<b>Only 68%% of AI spend sits under a budget policy</b> <span class='pct warn'>(32%% untracked)</span>. "
                      "The ungoverned tail is where surprise overruns start — attach a budget at the LOB, cost-centre or project level to close the gap.")},
            {"cls": "insight good", "bulb": "🛡️", "jump": "sec-realloc", "act": "See attribution",
             "html": ("<b>%s of AI spend sits in cost centres, not a revenue-earning LOB</b> <span class='pct ok'>(%d%% of the total)</span>. "
                      "Every dollar is traceable to a named owner via request tags or budget policy — the basis for chargeback and accountable governance.")
                     % (fmtK(cc_total), round(cc_total / GROUP_SPEND * 100))},
        ],
        "lob": [
            {"cls": "insight", "bulb": "🎯", "jump": "sec-control", "act": "Open spend controls",
             "html": ("<b>Retail Banking's AI spend is %s/month against a %s budget</b> <span class='pct bad'>(%d%% utilization — over plan)</span>. "
                      "It is the group's largest AI consumer and %d%% frontier-weighted.")
                     % (fmtK(retail["spend"]), fmtK(retail["budget"]), round(retail["spend"] / retail["budget"] * 100), retail["frontier"])},
            {"cls": "insight good", "bulb": "🎯", "jump": "sec-realloc", "act": "See chargeback",
             "html": ("<b>After chargeback, Retail Banking carries %s/month</b> — %s direct plus %s reallocated from shared cost centres. "
                      "Your P&L only reflects the full cost of AI once that chargeback is posted.")
                     % (fmtK(retail_net["net"]), fmtK(retail_net["direct"]), fmtK(retail_net["allocated"]))},
            {"cls": "insight", "bulb": "🎯", "jump": "sec-value", "act": "See run vs change",
             "html": ("<b>72%% of Retail Banking's AI spend is run-the-bank</b>, 28%% change-the-bank. The run portion is an operating cost measured "
                      "against opex; the change portion is an investment measured against revenue — two different ROI conversations.")}
        ],
    }

    filters = {
        "options": {
            "region": REGIONS, "legal_entity": LEGAL_ENTITIES,
            "lob": [r["name"] for r in TAX], "workspace": WORKSPACES, "provider": PROVIDER_FILTER,
        },
        "entity_dims": ENTITY_DIMS,
        "lob_financials": {k: v for k, v in LOBFIN.items()},
    }

    return {
        "meta": {
            "months": MONTHS, "group_spend": GROUP_SPEND, "group_budget": GROUP_BUDGET,
            "frontier_pct": round(frontier_pct, 1), "open_pct": round(open_pct, 1),
            "variance": round(variance, 1), "at_risk": at_risk, "cc_total": cc_total,
            "genie_url": _genie_space_url(),
        },
        "kpis": kpis,
        "exec": {"insights": insights},
        "opex": opex,
        "providers": providers,
        "genie": genie,
        "control": control,
        "realloc": realloc,
        "value": value,
        "workforce": workforce,
        "risk": risk,
        "personas": {"list": PERSONAS, "insights": persona_insights},
        "filters": filters,
    }


SECTION_KEYS = ["meta", "kpis", "exec", "opex", "providers", "genie", "control",
                "realloc", "value", "workforce", "risk", "personas", "filters"]

if __name__ == "__main__":
    import json
    print(json.dumps(compute(), indent=2)[:2000])
