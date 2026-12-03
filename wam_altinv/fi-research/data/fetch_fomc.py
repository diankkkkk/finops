#!/usr/bin/env python3
"""D2 · Fetch FOMC minutes text for each flagged FOMC meeting date.

Writes one cleaned .txt per meeting to data/out/fomc/ and a metadata CSV.
Real minutes from federalreserve.gov; any date whose page 404s is written as a
synthetic forward placeholder (is_synthetic=true) so a doc exists per FOMC date.
URL pattern: https://www.federalreserve.gov/monetarypolicy/fomcminutes{YYYYMMDD}.htm
"""
import csv, os, re, subprocess, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import config

DATES = [
    "2023-02-01","2023-03-22","2023-05-03","2023-06-14","2023-07-26","2023-09-20","2023-11-01","2023-12-13",
    "2024-01-31","2024-03-20","2024-05-01","2024-06-12","2024-07-31","2024-09-18","2024-11-07","2024-12-18",
    "2025-01-29","2025-03-19","2025-05-07","2025-06-18","2025-07-30","2025-09-17","2025-10-29","2025-12-10",
    "2026-01-28","2026-03-18","2026-04-29",
]
OUT_DIR = "data/out/fomc"
META = "data/out/fomc_meta.csv"
VOL = f"{config.VOL}/filings/fomc"


def clean_html(html: str) -> str:
    html = re.sub(r"(?is)<(script|style).*?</\1>", " ", html)
    # keep only the main article if present
    m = re.search(r"(?is)<div[^>]*id=[\"']?article[\"']?[^>]*>(.*?)</div>\s*</div>", html)
    body = m.group(1) if m else html
    text = re.sub(r"(?is)<[^>]+>", " ", body)
    text = (text.replace("&nbsp;", " ").replace("&amp;", "&")
                .replace("&#39;", "'").replace("&rsquo;", "'")
                .replace("&ldquo;", '"').replace("&rdquo;", '"').replace("&mdash;", "-"))
    text = re.sub(r"\s+", " ", text).strip()
    return text


def synth_placeholder(d: str) -> str:
    return (f"FOMC Meeting Minutes - {d} (SYNTHETIC FORWARD PLACEHOLDER). "
            "Minutes not yet publicly released as of the demo date. The Committee "
            "reviewed financial and economic conditions, noting credit spreads, labor "
            "market data, and inflation trends, and discussed the appropriate stance "
            "of monetary policy. This placeholder preserves a document per FOMC date "
            "for the demo timeline and is tagged is_synthetic=true.")


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    rows = []
    for d in DATES:
        ymd = d.replace("-", "")
        url = f"https://www.federalreserve.gov/monetarypolicy/fomcminutes{ymd}.htm"
        p = subprocess.run(["curl", "-s", "--max-time", "45", "-w", "\n%{http_code}", url],
                           capture_output=True, text=True)
        body, _, code = p.stdout.rpartition("\n")
        synthetic = False
        if p.returncode == 0 and code.strip() == "200" and len(body) > 2000:
            text = clean_html(body)
            if len(text) < 1000:
                text, synthetic = synth_placeholder(d), True
        else:
            text, synthetic = synth_placeholder(d), True
        fname = f"fomc_{d}.txt"
        with open(os.path.join(OUT_DIR, fname), "w") as f:
            f.write(text)
        rows.append((d, f"{VOL}/{fname}", url, len(text), str(synthetic).lower()))
        print(f"  {d}  {'SYNTH' if synthetic else 'real '}  {len(text):>7d} chars")

    with open(META, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["meeting_date", "uc_path", "source_url", "char_count", "is_synthetic"])
        w.writerows(rows)
    n_synth = sum(1 for r in rows if r[4] == "true")
    print(f"wrote {len(rows)} meetings ({n_synth} synthetic) -> {META}")


if __name__ == "__main__":
    main()
