#!/usr/bin/env python3
"""D2 · Pull keyless FRED series -> a wide daily macro CSV for bronze_macro_daily.

Series:
  BAMLC0A4CBBB  ICE BofA US Corp BBB OAS   (pct -> bps)
  BAMLC0A1CAAA  ICE BofA US Corp AAA OAS   (pct -> bps)
  BAMLH0A0HYM2  ICE BofA US High Yield OAS (pct -> bps)
  DGS2          UST 2Y constant maturity   (pct)
  DGS10         UST 10Y constant maturity  (pct)
  T10Y2Y        10Y-2Y slope               (pct -> bps)
  VIXCLS        CBOE VIX                    (level)
MOVE is proprietary (not on FRED) -> synthesized proxy from 10Y realized vol, tagged.

Output: data/out/macro.csv  (one row per business day 2023-01-01..2026-06-03,
holiday gaps forward-filled so there are no nulls in demo-critical columns).
"""
import csv, os, statistics, subprocess, sys
from datetime import date, timedelta
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import config

COSD, COED = config.START_DATE, config.DEMO_AS_OF
SERIES = {
    "bbb_oas_bps":  ("BAMLC0A4CBBB", 100.0),
    "aaa_oas_bps":  ("BAMLC0A1CAAA", 100.0),
    "hy_oas_bps":   ("BAMLH0A0HYM2", 100.0),
    "ust_2y_pct":   ("DGS2",           1.0),
    "ust_10y_pct":  ("DGS10",          1.0),
    "slope_2s10s_bps": ("T10Y2Y",    100.0),
    "vix":          ("VIXCLS",         1.0),
}
OUT = "data/out/macro.csv"


def fetch(series_id):
    url = (f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={series_id}"
           f"&cosd={COSD}&coed={COED}")
    p = subprocess.run(["curl", "-s", "--max-time", "60", url],
                       capture_output=True, text=True)
    if p.returncode != 0 or not p.stdout:
        raise RuntimeError(f"curl failed for {series_id}: {p.stderr}")
    text = p.stdout
    out = {}
    for row in csv.reader(text.splitlines()[1:]):
        if len(row) < 2:
            continue
        d, v = row[0], row[1].strip()
        if v not in (".", ""):
            out[d] = float(v)
    return out


def business_days(start, end):
    s = date.fromisoformat(start); e = date.fromisoformat(end)
    d = s
    while d <= e:
        if d.weekday() < 5:  # Mon-Fri
            yield d.isoformat()
        d += timedelta(days=1)


def main():
    os.makedirs("data/out", exist_ok=True)
    raw = {}
    for col, (sid, scale) in SERIES.items():
        data = fetch(sid)
        raw[col] = {d: v * scale for d, v in data.items()}
        print(f"  {col:16s} {sid:14s} {len(data)} obs "
              f"[{min(data) if data else '-'}..{max(data) if data else '-'}]")

    days = list(business_days(COSD, COED))
    cols = list(SERIES.keys())

    # forward-fill each series across the business-day spine
    filled = {c: [] for c in cols}
    last = {c: None for c in cols}
    for d in days:
        for c in cols:
            if d in raw[c]:
                last[c] = raw[c][d]
            filled[c].append(last[c])
    # back-fill any leading Nones (series starting slightly after COSD)
    for c in cols:
        first_val = next((v for v in filled[c] if v is not None), 0.0)
        filled[c] = [v if v is not None else first_val for v in filled[c]]

    # MOVE proxy: 80 + 750 * rolling-20d stdev of daily 10y yield change (pct)
    y10 = filled["ust_10y_pct"]
    chg = [0.0] + [y10[i] - y10[i - 1] for i in range(1, len(y10))]
    move = []
    for i in range(len(chg)):
        window = chg[max(0, i - 19): i + 1]
        sd = statistics.pstdev(window) if len(window) > 1 else 0.0
        move.append(round(80.0 + 750.0 * sd, 1))

    with open(OUT, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["observation_date"] + cols + ["move_proxy"])
        for i, d in enumerate(days):
            w.writerow([d] + [round(filled[c][i], 3) for c in cols] + [move[i]])
    print(f"wrote {len(days)} rows -> {OUT}")


if __name__ == "__main__":
    main()
