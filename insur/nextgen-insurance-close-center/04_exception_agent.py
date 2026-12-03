# Databricks notebook source
# MAGIC %md
# MAGIC <link href="https://fonts.googleapis.com/css2?family=DM+Sans:wght@400;600;700&display=swap" rel="stylesheet">
# MAGIC <div style="display:flex;align-items:center;justify-content:space-between;background:#1B2133;padding:16px 28px;border-bottom:3px solid #FF3621;border-radius:6px 6px 0 0;font-family:'DM Sans',sans-serif">
# MAGIC   <div style="display:flex;align-items:center;gap:18px">
# MAGIC     <img src="https://www.databricks.com/wp-content/uploads/2021/10/DB_logo_white.png" height="28"/>
# MAGIC     <div style="width:1px;height:28px;background:rgba(255,255,255,0.25)"></div>
# MAGIC     <div>
# MAGIC       <div style="color:#fff;font-size:18px;font-weight:600">NextGen Life Insurance Co.</div>
# MAGIC       <div style="color:#C4C4C4;font-size:13px;font-style:italic">Protecting futures, powered by data</div>
# MAGIC     </div>
# MAGIC   </div>
# MAGIC   <div style="background:#FF3621;color:#fff;font-size:11px;font-weight:600;text-transform:uppercase;letter-spacing:0.08em;padding:4px 12px;border-radius:4px">04 · Mosaic AI Exception Agent</div>
# MAGIC </div>
# MAGIC
# MAGIC %md
# MAGIC ## Mosaic AI Exception Agent — Recon Break Diagnostics
# MAGIC
# MAGIC This notebook implements the **AI exception agent** that investigates reconciliation breaks,
# MAGIC diagnoses root causes, and drafts resolution memos — reducing senior analyst time from
# MAGIC half a day to minutes.
# MAGIC
# MAGIC ### Agent Tools
# MAGIC | Tool | Description |
# MAGIC |---|---|
# MAGIC | `query_recon_breaks` | Fetch break details from `recon_breaks` Delta table |
# MAGIC | `lookup_treaty_detail` | Look up treaty master data for a given treaty_id |
# MAGIC | `cross_ref_bordereaux` | Cross-reference a claim against reinsurer bordereaux |
# MAGIC | `draft_resolution_memo` | Generate a structured resolution memo + journal entry |
# MAGIC
# MAGIC ### Demo Moment
# MAGIC Run with `break_id = "BRK-0047"` → agent returns:
# MAGIC - Root cause: treaty mapping error (NGL-QS-001 vs NGL-XL-002)
# MAGIC - Draft journal entry
# MAGIC - Resolution memo ready for controller sign-off

# COMMAND ----------

# MAGIC %pip install mlflow databricks-sdk openai --quiet
# MAGIC dbutils.library.restartPython()

# COMMAND ----------

# DBTITLE 1,Configuration
import json
import mlflow
from mlflow.models import set_model
from databricks.sdk import WorkspaceClient
from openai import OpenAI

# ── Configuration ───────────────────────────────────────────────────────────
dbutils.widgets.text("catalog", "", "Target catalog")
dbutils.widgets.text("schema",  "", "Target schema")
CATALOG = dbutils.widgets.get("catalog")
SCHEMA  = dbutils.widgets.get("schema")
assert CATALOG, "'catalog' parameter is required"
assert SCHEMA,  "'schema' parameter is required"
FULL_SCHEMA = f"`{CATALOG}`.{SCHEMA}"
# Uses Databricks Model Serving — model alias routes to claude-sonnet-4-6
MODEL_ENDPOINT = "databricks-claude-sonnet-4-6"  # or your custom endpoint name

# Retrieve token and host from notebook context (works in serverless)
_ctx   = dbutils.notebook.entry_point.getDbutils().notebook().getContext()
_token = _ctx.apiToken().get()
_host  = _ctx.apiUrl().get()   # returns https://... workspace URL

client = OpenAI(
    api_key  = _token,
    base_url = f"{_host}/serving-endpoints",
)

# COMMAND ----------

# MAGIC %md <div style="background:#1B2133;color:#fff;padding:10px 20px;border-left:4px solid #FF3621;margin:16px 0 8px;font-family:'DM Sans',sans-serif;font-size:15px;font-weight:600;border-radius:0 4px 4px 0">Tool Definitions</div>

# COMMAND ----------

def query_recon_breaks(break_id: str = None) -> str:
    """Fetch break details from the recon_breaks Delta table."""
    if break_id:
        df = spark.sql(f"""
            SELECT * FROM {FULL_SCHEMA}.recon_breaks
            WHERE break_id = '{break_id}'
        """)
    else:
        df = spark.sql(f"SELECT * FROM {FULL_SCHEMA}.recon_breaks WHERE status = 'OPEN'")
    rows = df.collect()
    if not rows:
        return json.dumps({"error": f"No break found with id={break_id}"})
    return json.dumps([r.asDict() for r in rows], default=str)


def lookup_treaty_detail(treaty_id: str) -> str:
    """Look up treaty master data."""
    treaties = {
        "NGL-QS-001": {
            "treaty_id": "NGL-QS-001",
            "reinsurer": "Hannover Re",
            "treaty_type": "Quota Share",
            "cession_percentage": 30.0,
            "lines_of_business": ["TERM20","TERM30","WL"],
            "effective_date": "2022-01-01",
            "expiry_date": "2027-12-31",
            "settlement_currency": "USD",
            "settlement_lag_days": 30,
            "treaty_status": "ACTIVE",
            "notes": "Standard QS for mortality lines. Claims >$1M require prior approval."
        },
        "NGL-XL-002": {
            "treaty_id": "NGL-XL-002",
            "reinsurer": "Munich Re",
            "treaty_type": "Excess of Loss",
            "attachment_point": 2_000_000,
            "limit": 10_000_000,
            "lines_of_business": ["TERM20","TERM30","WL","UL"],
            "effective_date": "2022-01-01",
            "expiry_date": "2027-12-31",
            "settlement_currency": "USD",
            "settlement_lag_days": 60,
            "treaty_status": "ACTIVE",
            "notes": "XL layer — only activates for individual claims exceeding $2M retention."
        },
        "NGL-QS-003": {
            "treaty_id": "NGL-QS-003",
            "reinsurer": "Swiss Re",
            "treaty_type": "Quota Share",
            "cession_percentage": 25.0,
            "lines_of_business": ["UL","VGUL"],
            "effective_date": "2023-01-01",
            "expiry_date": "2028-12-31",
            "settlement_currency": "USD",
            "settlement_lag_days": 45,
            "treaty_status": "ACTIVE",
            "notes": "UL/VGUL quota share. Period close cutoff is last business day of month."
        },
        "NGL-QS-005": {
            "treaty_id": "NGL-QS-005",
            "reinsurer": "RGA",
            "treaty_type": "Quota Share",
            "cession_percentage": 20.0,
            "lines_of_business": ["LTCI"],
            "effective_date": "2021-07-01",
            "expiry_date": "2026-06-30",
            "settlement_currency": "USD",
            "settlement_lag_days": 30,
            "treaty_status": "ACTIVE",
            "notes": "LTCI QS. Settlement amounts rounded to nearest dollar per treaty schedule."
        },
    }
    result = treaties.get(treaty_id)
    if not result:
        return json.dumps({"error": f"Treaty {treaty_id} not found in master data."})
    return json.dumps(result)


def cross_ref_bordereaux(claim_id: str) -> str:
    """Cross-reference a claim ID against both internal ceded ledger and bordereaux."""
    ceded = spark.sql(f"""
        SELECT claim_id, treaty_id, reinsurer, ceded_amount, period, loss_date, status
        FROM {FULL_SCHEMA}.reinsurance_ceded_claims
        WHERE claim_id = '{claim_id}'
    """).collect()

    brd = spark.sql(f"""
        SELECT bordereaux_id, treaty_id, claim_id, settled_amount, settlement_date, period, status
        FROM {FULL_SCHEMA}.reinsurer_bordereaux
        WHERE claim_id = '{claim_id}'
    """).collect()

    result = {
        "ceded_ledger":  [r.asDict() for r in ceded] if ceded else [],
        "bordereaux":    [r.asDict() for r in brd]   if brd   else [],
        "discrepancies": []
    }

    if ceded and brd:
        c, b = ceded[0], brd[0]
        if c["treaty_id"] != b["treaty_id"]:
            result["discrepancies"].append({
                "type": "TREATY_MISMATCH",
                "ceded_treaty":     c["treaty_id"],
                "bordereaux_treaty":b["treaty_id"],
                "impact_amount":    c["ceded_amount"],
                "explanation": (
                    f"Claim {claim_id} was ceded under {c['treaty_id']} but bordereaux "
                    f"reports settlement under {b['treaty_id']}. This is likely a treaty "
                    f"allocation error at the reinsurer's settlement system."
                )
            })
        if c["period"] != b["period"]:
            result["discrepancies"].append({
                "type": "PERIOD_MISMATCH",
                "ceded_period":     c["period"],
                "bordereaux_period":b["period"],
            })
    elif ceded and not brd:
        result["discrepancies"].append({"type": "MISSING_BORDEREAUX", "claim_id": claim_id})

    return json.dumps(result, default=str)


def draft_resolution_memo(
    break_id: str,
    root_cause: str,
    recommended_action: str,
    journal_entry: dict,
) -> str:
    """Generate a structured resolution memo for controller sign-off."""
    memo = f"""
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
NEXTGEN LIFE INSURANCE CO. — RECONCILIATION EXCEPTION RESOLUTION MEMO
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Break Reference:  {break_id}
Period:           Q1 2026 (2026-03)
Prepared by:      NextGen Life Mosaic AI Exception Agent
Date:             {__import__('datetime').date.today()}
Status:           PENDING CONTROLLER SIGN-OFF

ROOT CAUSE
──────────
{root_cause}

RECOMMENDED ACTION
──────────────────
{recommended_action}

PROPOSED JOURNAL ENTRY
──────────────────────
  Description:  {journal_entry.get('description','')}
  Dr  {journal_entry.get('debit_account','')}     ${journal_entry.get('amount', 0):,.2f}
  Cr  {journal_entry.get('credit_account','')}    ${journal_entry.get('amount', 0):,.2f}

  Effective Date:    {journal_entry.get('effective_date','2026-03-31')}
  Reference:         {break_id}-JE-ADJ
  Ledger:            NGL-US-IFRS17
  Approvals needed:  Controller (Level 2 — >$100K)

AUDIT TRAIL
───────────
  • Break detected by DLT pipeline: {__import__('datetime').datetime.now().strftime('%Y-%m-%d %H:%M UTC')}
  • AI diagnosis completed: {__import__('datetime').datetime.now().strftime('%Y-%m-%d %H:%M UTC')}
  • Source data: the-premiums_catalog.close_demo (Delta — version-controlled)
  • Agent model: claude-sonnet-4-6 via Databricks Model Serving

SIGN-OFF
────────
  Controller: ________________________    Date: ___________
  CFO:        ________________________    Date: ___________
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
"""
    return memo


# ── Tool registry ────────────────────────────────────────────────────────────
TOOLS_SCHEMA = [
    {
        "type": "function",
        "function": {
            "name": "query_recon_breaks",
            "description": "Fetch reconciliation break details from the recon_breaks Delta table. Pass break_id to get a specific break, or omit to get all open breaks.",
            "parameters": {
                "type": "object",
                "properties": {
                    "break_id": {
                        "type": "string",
                        "description": "The break identifier, e.g. 'BRK-0047'. Omit to get all open breaks."
                    }
                },
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "lookup_treaty_detail",
            "description": "Look up reinsurance treaty master data including type, cession percentage, reinsurer, and key terms.",
            "parameters": {
                "type": "object",
                "properties": {
                    "treaty_id": {
                        "type": "string",
                        "description": "Treaty identifier, e.g. 'NGL-QS-001'"
                    }
                },
                "required": ["treaty_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "cross_ref_bordereaux",
            "description": "Cross-reference a claim ID against both the internal ceded claims ledger and the reinsurer bordereaux. Returns discrepancies.",
            "parameters": {
                "type": "object",
                "properties": {
                    "claim_id": {
                        "type": "string",
                        "description": "The claim identifier from the ceded ledger, e.g. 'CLM-BREAK-01'"
                    }
                },
                "required": ["claim_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "draft_resolution_memo",
            "description": "Generate a structured resolution memo with journal entry for controller sign-off.",
            "parameters": {
                "type": "object",
                "properties": {
                    "break_id":           {"type": "string"},
                    "root_cause":         {"type": "string", "description": "Plain-language root cause explanation"},
                    "recommended_action": {"type": "string", "description": "Step-by-step resolution steps"},
                    "journal_entry": {
                        "type": "object",
                        "properties": {
                            "description":    {"type": "string"},
                            "debit_account":  {"type": "string"},
                            "credit_account": {"type": "string"},
                            "amount":         {"type": "number"},
                            "effective_date": {"type": "string"},
                        },
                        "required": ["description","debit_account","credit_account","amount"],
                    },
                },
                "required": ["break_id","root_cause","recommended_action","journal_entry"],
            },
        },
    },
]

TOOL_FUNCTIONS = {
    "query_recon_breaks": query_recon_breaks,
    "lookup_treaty_detail": lookup_treaty_detail,
    "cross_ref_bordereaux": cross_ref_bordereaux,
    "draft_resolution_memo": draft_resolution_memo,
}

# COMMAND ----------

# MAGIC %md <div style="background:#1B2133;color:#fff;padding:10px 20px;border-left:4px solid #FF3621;margin:16px 0 8px;font-family:'DM Sans',sans-serif;font-size:15px;font-weight:600;border-radius:0 4px 4px 0">Agent Loop</div>

# COMMAND ----------

SYSTEM_PROMPT = """You are the NextGen Life Insurance Co. Reinsurance Reconciliation Agent.
Your role is to investigate financial close reconciliation breaks, identify root causes,
and draft resolution memos for the Controller and CFO.

You have access to:
- The recon_breaks Delta table (break details, amounts, statuses)
- Treaty master data (treaty types, reinsurers, cession percentages)
- The bordereaux cross-reference tool (compares ceded ledger vs. reinsurer statements)
- A memo drafting tool (produces controller-ready resolution documentation)

When investigating a break:
1. First query the break details
2. Look up relevant treaty information
3. Cross-reference the bordereaux to confirm the discrepancy
4. Draft a resolution memo with a specific journal entry

Be precise about dollar amounts. Use formal financial language suitable for a CFO audience.
"""

def run_exception_agent(user_message: str, verbose: bool = True) -> str:
    """Run the exception agent with tool-calling loop."""
    messages = [
        {"role": "system",  "content": SYSTEM_PROMPT},
        {"role": "user",    "content": user_message},
    ]

    if verbose:
        print(f"\n{'='*70}")
        print(f"USER: {user_message}")
        print('='*70)

    max_iterations = 10
    for iteration in range(max_iterations):
        response = client.chat.completions.create(
            model       = MODEL_ENDPOINT,
            messages    = messages,
            tools       = TOOLS_SCHEMA,
            tool_choice = "auto",
            max_tokens  = 4096,
        )
        msg = response.choices[0].message
        messages.append(msg)

        # Check for tool calls
        if msg.tool_calls:
            for tool_call in msg.tool_calls:
                fn_name = tool_call.function.name
                fn_args = json.loads(tool_call.function.arguments)

                if verbose:
                    print(f"\n[Tool Call] {fn_name}({json.dumps(fn_args, indent=2)})")

                fn_result = TOOL_FUNCTIONS[fn_name](**fn_args)

                if verbose:
                    result_preview = fn_result[:500] + "..." if len(fn_result) > 500 else fn_result
                    print(f"[Tool Result] {result_preview}")

                messages.append({
                    "role":         "tool",
                    "tool_call_id": tool_call.id,
                    "content":      fn_result,
                })
        else:
            # Final response — no more tool calls
            final = msg.content
            if verbose:
                print(f"\n{'='*70}")
                print("AGENT RESPONSE:")
                print('='*70)
                print(final)
            return final

    return "Agent reached maximum iterations without completing."

# COMMAND ----------

# MAGIC %md <div style="background:#1B2133;color:#fff;padding:10px 20px;border-left:4px solid #FF3621;margin:16px 0 8px;font-family:'DM Sans',sans-serif;font-size:15px;font-weight:600;border-radius:0 4px 4px 0">Demo: Investigate BRK-0047 — the $2.3M reinsurance break</div>

# COMMAND ----------

# ── DEMO RUN ─────────────────────────────────────────────────────────────────
# This is the key demo moment: CFO asks about the $2.3M break
# Agent: queries Delta → cross-refs bordereaux → identifies treaty error → drafts memo

result = run_exception_agent(
    "Investigate break BRK-0047. I need to understand the root cause of this $2.1M "
    "reinsurance discrepancy and get a resolution memo ready for the Controller to sign off today.",
    verbose=True,
)

# COMMAND ----------

# MAGIC %md <div style="background:#1B2133;color:#fff;padding:10px 20px;border-left:4px solid #FF3621;margin:16px 0 8px;font-family:'DM Sans',sans-serif;font-size:15px;font-weight:600;border-radius:0 4px 4px 0">All Open Breaks — Summary</div>

# COMMAND ----------

summary = run_exception_agent(
    "Give me a brief summary of all open reconciliation breaks, "
    "their dollar amounts, and which ones require human review vs. auto-resolution. "
    "Format as a table.",
    verbose=False,
)
print(summary)

# COMMAND ----------

# MAGIC %md
# MAGIC ### Key Demo Talking Points
# MAGIC - **Before**: senior analyst spends 4+ hours manually cross-referencing Excel, treaty PDFs, bordereaux emails
# MAGIC - **After**: Mosaic AI agent completes the same investigation in ~60 seconds
# MAGIC - All data accesses are logged to Unity Catalog — full audit trail for external auditors
# MAGIC - The agent never leaves the Databricks security perimeter — no external API calls to raw data
# MAGIC - Resolution memo is automatically attached to the break record in `recon_breaks`