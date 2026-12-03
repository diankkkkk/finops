#!/usr/bin/env python3
"""D4 · Pull REAL SEC EDGAR filings for the 44 issuers.

BA (hero) in depth: 10-Ks, 10-Qs, and 8-Ks including the Jan-2024 door-plug
window. Other issuers: a few recent filings each (realism filler). Primary docs
are downloaded, HTML-stripped to text, and saved under data/out/edgar/<ticker>/.
A metadata CSV (data/out/edgar_meta.csv) drives bronze_documents. Any ticker not
found on EDGAR gets a synthetic placeholder so all 44 have >=1 filing.

EDGAR etiquette: declared User-Agent, <=10 req/s (we sleep 0.15s).
"""
import csv, hashlib, json, os, re, subprocess, time, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import config

# SEC EDGAR fair-access policy requires a descriptive User-Agent with a contact.
# Generic demo identity (override with FI_EDGAR_UA to supply your own contact).
UA = os.environ.get("FI_EDGAR_UA", "FI Research Demo Bot fi-research-demo@example.com")
LOCAL = "data/out/edgar"
META = "data/out/edgar_meta.csv"
UC_BASE = f"{config.VOL}/filings/edgar"

TICKERS = ["BAC","BLK","C","GS","JPM","MET","WFC","BA","CAT","FDX","GE","HON","LMT","UPS",
           "AAPL","DELL","INTC","MSFT","NVDA","T","VZ","CVX","XOM","SLB","D","DUK","NEE","SO",
           "ARCC","BXSL","CGBD","CSWC","FSK","GBDC","GSBD","HTGC","MAIN","MFIC","NMFC","OBDC",
           "OCSL","PSEC","SLRC","TCPC"]
FORMS = {"10-K", "10-Q", "8-K"}
TRUNC = 60000   # cap filler text; BA kept fuller


def curl(url, max_time=60):
    p = subprocess.run(["curl", "-s", "--max-time", str(max_time), "-H", f"User-Agent: {UA}", url],
                       capture_output=True, text=True)
    return p.stdout if p.returncode == 0 else ""


def clean_html(html):
    html = re.sub(r"(?is)<(script|style).*?</\1>", " ", html)
    text = re.sub(r"(?is)<[^>]+>", " ", html)
    text = re.sub(r"&[a-zA-Z#0-9]+;", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def load_cik_map():
    raw = curl("https://www.sec.gov/files/company_tickers.json")
    m = {}
    for row in json.loads(raw).values():
        m[row["ticker"].upper()] = (str(row["cik_str"]).zfill(10), row["title"])
    return m


def pick_filings(ticker, recent):
    """Return list of (form, filingDate, accession, primaryDoc, desc) to fetch."""
    rows = list(zip(recent["form"], recent["filingDate"], recent["accessionNumber"],
                    recent["primaryDocument"], recent.get("primaryDocDescription", [""]*len(recent["form"]))))
    rows = [r for r in rows if r[0] in FORMS and r[3]]
    out = []
    if ticker == "BA":
        tenk = [r for r in rows if r[0] == "10-K"][:2]
        tenq = [r for r in rows if r[0] == "10-Q"][:6]
        ek_doorplug = [r for r in rows if r[0] == "8-K" and "2024-01" <= r[1] <= "2024-02-15"]
        ek_recent = [r for r in rows if r[0] == "8-K"][:4]
        seen, out = set(), []
        for r in tenk + tenq + ek_doorplug + ek_recent:
            if r[2] not in seen:
                seen.add(r[2]); out.append(r)
    else:
        # latest 10-K (or 10-Q fallback) + latest 10-Q + latest 8-K
        for form in ("10-K", "10-Q", "8-K"):
            f = [r for r in rows if r[0] == form]
            if f:
                out.append(f[0])
        if not out and rows:
            out = [rows[0]]
        out = out[:3]
    return out


def synth_filing(ticker, title):
    d = "2025-12-31"
    text = (f"{title} - SYNTHETIC PLACEHOLDER FILING ({ticker}). Annual report summary: "
            "the company discusses its business, risk factors, liquidity, and capital "
            "resources. Leverage and interest-coverage metrics are within historical "
            "ranges. This placeholder ensures the issuer has at least one registered "
            "filing for the demo corpus and is tagged is_synthetic=true.")
    return ("10-K", d, "SYNTHETIC", text, "Synthetic placeholder")


def main():
    os.makedirs(LOCAL, exist_ok=True)
    cikmap = load_cik_map()
    print(f"loaded {len(cikmap)} ticker->CIK mappings")
    meta = []
    for tk in TICKERS:
        os.makedirs(f"{LOCAL}/{tk}", exist_ok=True)
        entry = cikmap.get(tk)
        picks = []
        if entry:
            cik, _ = entry
            subs = curl(f"https://data.sec.gov/submissions/CIK{cik}.json")
            time.sleep(0.15)
            if subs:
                try:
                    picks = pick_filings(tk, json.loads(subs)["filings"]["recent"])
                except Exception as e:
                    print(f"  {tk}: parse error {e}")
        n_ok = 0
        for form, fdate, acc, pdoc, desc in picks:
            cik_int = str(int(entry[0]))
            accnd = acc.replace("-", "")
            url = f"https://www.sec.gov/Archives/edgar/data/{cik_int}/{accnd}/{pdoc}"
            html = curl(url); time.sleep(0.15)
            if not html or len(html) < 500:
                continue
            text = clean_html(html)
            if tk != "BA":
                text = text[:TRUNC]
            fname = f"{form.replace('-','')}_{fdate}_{accnd}.txt"
            with open(f"{LOCAL}/{tk}/{fname}", "w") as f:
                f.write(text)
            h = hashlib.sha256(text.encode()).hexdigest()
            meta.append([tk, form, fdate, (desc or f"{form} {fdate}").strip()[:200],
                         f"{UC_BASE}/{tk}/{fname}", url, len(text),
                         max(1, len(text)//3500), h, "false"])
            n_ok += 1
        if n_ok == 0:
            form, fdate, acc, text, desc = synth_filing(tk, f"{tk} Annual Report")
            fname = f"SYNTH_{fdate}.txt"
            with open(f"{LOCAL}/{tk}/{fname}", "w") as f:
                f.write(text)
            h = hashlib.sha256(text.encode()).hexdigest()
            meta.append([tk, form, fdate, desc, f"{UC_BASE}/{tk}/{fname}", "synthetic",
                         len(text), 1, h, "true"])
            print(f"  {tk}: NO EDGAR -> synthetic placeholder")
        else:
            print(f"  {tk}: {n_ok} filings")
    with open(META, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["ticker","doc_type","filed_date","title","uc_path","source_url",
                    "char_count","page_count","sha256","is_synthetic"])
        w.writerows(meta)
    print(f"\nwrote {len(meta)} filing records -> {META}")


if __name__ == "__main__":
    main()
