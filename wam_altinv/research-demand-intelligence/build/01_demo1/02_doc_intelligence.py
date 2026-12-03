#!/usr/bin/env python3
"""Document-intelligence layer: retrieve real filing text via Vector Search,
extract citation-linked findings with Claude, write to gold.doc_intelligence.

Findings are GROUNDED in real 10-K/10-Q text with real citations (doc_title +
paragraph_idx + verbatim excerpt). The synthetic covenant-headroom demo number
lives separately in materiality_flags; here we only surface real, cited findings.
"""
import json, re, io, os
from databricks.sdk import WorkspaceClient
from databricks.sdk.service.serving import ChatMessage, ChatMessageRole

PROFILE = os.environ.get("APP_PROFILE", "DEFAULT")
WH = os.environ.get("APP_WAREHOUSE_ID", "")
CATALOG = os.environ.get("APP_CATALOG", "ray_serverless_catalog")
SCHEMA = os.environ.get("APP_SCHEMA", "research_demand_intelligence")
INDEX = f"{CATALOG}.{SCHEMA}.filing_chunks_vs_index"
LLM = "databricks-claude-sonnet-4-6"
STAGE = f"/Volumes/{CATALOG}/{SCHEMA}/filings/_staging/doc_intelligence.json"

COMPANIES = {"HON": "CO_HON", "EMR": "CO_EMR", "PH": "CO_PH"}
ASPECT_QUERIES = [
    "revenue organic sales growth and segment operating margin versus prior year",
    "total debt leverage credit facility borrowing capacity and interest coverage",
    "management outlook guidance demand environment and tone for coming quarters",
    "principal risk factors supply chain demand softness and macroeconomic exposure",
]
w = WorkspaceClient(profile=PROFILE)


def retrieve(ticker):
    seen, chunks = set(), []
    for qtext in ASPECT_QUERIES:
        res = w.vector_search_indexes.query_index(
            index_name=INDEX, columns=["doc_title", "paragraph_idx", "content"],
            query_text=qtext, num_results=3, filters_json=json.dumps({"ticker": ticker}),
        )
        for row in (res.result.data_array or []):
            title, pidx, content = row[0], int(row[1]), row[2]
            key = (title, pidx)
            if key not in seen:
                seen.add(key)
                chunks.append({"doc_title": title, "paragraph_idx": pidx, "content": content})
    return chunks


def extract(ticker, name, chunks):
    excerpts = "\n\n".join(
        f"[idx={c['paragraph_idx']}] (from {c['doc_title']})\n{c['content'][:900]}" for c in chunks
    )
    prompt = f"""You are a credit-aware equity research analyst at ACME covering {name} ({ticker}).
From the SEC filing excerpts below, extract 5 concise, decision-relevant findings across these
categories: kpi_delta, leverage_health, management_tone, risk_flag.

Each finding MUST be grounded in exactly ONE excerpt. Return ONLY a JSON array; each item:
  {{"kpi_name": "<short snake_case label>",
    "finding": "<one plain-language sentence>",
    "value": "<key number/quote if any, else ''>",
    "paragraph_idx": <the idx of the single excerpt you grounded it in>}}

EXCERPTS:
{excerpts}
"""
    resp = w.serving_endpoints.query(
        name=LLM, max_tokens=1500, temperature=0.1,
        messages=[ChatMessage(role=ChatMessageRole.USER, content=prompt)],
    )
    text = resp.choices[0].message.content
    m = re.search(r"\[.*\]", text, re.DOTALL)
    return json.loads(m.group(0)) if m else []


def main():
    by_idx = {}  # (ticker, idx) -> chunk
    rows = []
    for ticker, cid in COMPANIES.items():
        chunks = retrieve(ticker)
        for c in chunks:
            by_idx[(ticker, c["paragraph_idx"])] = c
        findings = extract(ticker, [k for k, v in COMPANIES.items() if v == cid][0], chunks)
        print(f"{ticker}: {len(chunks)} chunks -> {len(findings)} findings")
        for f in findings:
            src = by_idx.get((ticker, int(f.get("paragraph_idx", -1))))
            if not src:
                continue
            rows.append({
                "company_id": cid, "kpi_name": f.get("kpi_name", "")[:64],
                "finding": f.get("finding", ""), "value": str(f.get("value", "")),
                "doc_title": src["doc_title"], "paragraph_idx": src["paragraph_idx"],
                "source_excerpt": src["content"][:600],
            })
    ndjson = "\n".join(json.dumps(r) for r in rows).encode("utf-8")
    w.files.upload(STAGE, io.BytesIO(ndjson), overwrite=True)
    print(f"\nStaged {len(rows)} findings to {STAGE}")


if __name__ == "__main__":
    main()
