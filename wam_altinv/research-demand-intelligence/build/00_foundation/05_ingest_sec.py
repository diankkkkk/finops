#!/usr/bin/env python3
"""Ingest real SEC EDGAR filings (latest 10-K + 10-Q) for HON/EMR/PH.

- Resolves CIKs from SEC, finds the latest 10-K and 10-Q per company.
- Downloads the primary document HTML, stores it in the {SCHEMA}.filings volume.
- Strips to text, chunks (~1200 chars), writes an NDJSON staged file to the volume.
A follow-up SQL step loads the staged JSON into {SCHEMA}.filing_chunks.
"""
import json, re, time, html, hashlib, io, urllib.request, os
from databricks.sdk import WorkspaceClient

PROFILE = os.environ.get("APP_PROFILE", "DEFAULT")
CATALOG = os.environ.get("APP_CATALOG", "ray_serverless_catalog")
SCHEMA = os.environ.get("APP_SCHEMA", "research_demand_intelligence")
VOL = f"/Volumes/{CATALOG}/{SCHEMA}/filings"
UA = os.environ.get("SEC_USER_AGENT", "Research Demo (you@example.com)")
COMPANIES = {
    "HON": "Honeywell International", "EMR": "Emerson Electric", "PH": "Parker Hannifin",
    "GE": "GE Aerospace", "MMM": "3M Company", "ITW": "Illinois Tool Works",
    "ETN": "Eaton Corporation", "DOV": "Dover Corporation", "ROK": "Rockwell Automation",
    "PNR": "Pentair plc",
}
MAX_CHUNKS_PER_DOC = 250
CHUNK_CHARS = 1200

w = WorkspaceClient(profile=PROFILE)


def get(url, as_json=False):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Encoding": "gzip, deflate"})
    with urllib.request.urlopen(req, timeout=60) as r:
        raw = r.read()
        if r.headers.get("Content-Encoding") == "gzip":
            import gzip
            raw = gzip.decompress(raw)
    return json.loads(raw) if as_json else raw.decode("utf-8", errors="ignore")


def resolve_ciks():
    data = get("https://www.sec.gov/files/company_tickers.json", as_json=True)
    by_ticker = {v["ticker"]: str(v["cik_str"]).zfill(10) for v in data.values()}
    return {t: by_ticker[t] for t in COMPANIES}


def latest_filings(cik10):
    sub = get(f"https://data.sec.gov/submissions/CIK{cik10}.json", as_json=True)
    recent = sub["filings"]["recent"]
    out = {}
    for form, acc, doc, fdate in zip(recent["form"], recent["accessionNumber"],
                                     recent["primaryDocument"], recent["filingDate"]):
        if form in ("10-K", "10-Q") and form not in out and doc.lower().endswith((".htm", ".html")):
            out[form] = (acc.replace("-", ""), doc, fdate)
        if len(out) == 2:
            break
    return out


def strip_html(raw):
    raw = re.sub(r"(?is)<(script|style|head).*?</\1>", " ", raw)
    raw = re.sub(r"(?s)<[^>]+>", " ", raw)
    raw = html.unescape(raw)
    raw = raw.replace("\xa0", " ")
    raw = re.sub(r"[ \t]+", " ", raw)
    raw = re.sub(r"\s*\n\s*", "\n", raw)
    return raw.strip()


def is_prose(c):
    """Reject inline-XBRL / taxonomy / numeric-table noise; keep real prose."""
    if len(c) <= 200:
        return False
    low = c.lower()
    if "fasb.org" in low or "us-gaap" in low or "xbrli" in low or "iso4217" in low:
        return False
    if low.count("http") > 2:
        return False
    alpha = sum(ch.isalpha() or ch.isspace() for ch in c)
    if alpha / len(c) < 0.65:          # too many digits/symbols -> table dump
        return False
    if len(c.split()) < 30:
        return False
    return True


def chunk_text(text):
    words = text.split()
    chunks, buf, size = [], [], 0
    for word in words:
        buf.append(word); size += len(word) + 1
        if size >= CHUNK_CHARS:
            chunks.append(" ".join(buf)); buf, size = [], 0
    if buf:
        chunks.append(" ".join(buf))
    return [c for c in chunks if is_prose(c)][:MAX_CHUNKS_PER_DOC]


def upload(path, data: bytes):
    w.files.upload(path, io.BytesIO(data), overwrite=True)


def main():
    ciks = resolve_ciks()
    print("CIKs:", ciks)
    rows = []
    for ticker, cik10 in ciks.items():
        cik_int = int(cik10)
        filings = latest_filings(cik10)
        for form, (acc, doc, fdate) in filings.items():
            url = f"https://www.sec.gov/Archives/edgar/data/{cik_int}/{acc}/{doc}"
            print(f"  {ticker} {form} {fdate} -> {url}")
            raw = get(url)
            # store source HTML in the volume
            upload(f"{VOL}/{ticker}_{form}_{fdate}.html", raw.encode("utf-8"))
            text = strip_html(raw)
            doc_title = f"{COMPANIES[ticker]} {form} ({fdate})"
            for i, ch in enumerate(chunk_text(text)):
                cid = hashlib.md5(f"{ticker}|{form}|{fdate}|{i}".encode()).hexdigest()
                rows.append({"chunk_id": cid, "ticker": ticker, "company_name": COMPANIES[ticker],
                             "doc_type": form, "doc_title": doc_title, "paragraph_idx": i,
                             "content": ch, "source_url": url})
            time.sleep(0.4)  # be polite to SEC
    # stage NDJSON to the volume for SQL load
    ndjson = "\n".join(json.dumps(r) for r in rows).encode("utf-8")
    upload(f"{VOL}/_staging/filing_chunks.json", ndjson)
    print(f"\nStaged {len(rows)} chunks across {len(ciks)} companies to {VOL}/_staging/filing_chunks.json")


if __name__ == "__main__":
    main()
