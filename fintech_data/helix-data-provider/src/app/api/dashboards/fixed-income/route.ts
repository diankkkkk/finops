import { NextResponse } from "next/server";
import { unstable_cache } from "next/cache";
import { executeSql } from "@/lib/databricks-sql";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";
export const FIXED_INCOME_CACHE_TAG = "dashboards-fixed-income";

const TREASURY_SERIES: { id: string; tenor: string; years: number }[] = [
  { id: "DGS1MO", tenor: "1M", years: 0.083 },
  { id: "DGS3MO", tenor: "3M", years: 0.25 },
  { id: "DGS6MO", tenor: "6M", years: 0.5 },
  { id: "DGS1", tenor: "1Y", years: 1 },
  { id: "DGS2", tenor: "2Y", years: 2 },
  { id: "DGS5", tenor: "5Y", years: 5 },
  { id: "DGS7", tenor: "7Y", years: 7 },
  { id: "DGS10", tenor: "10Y", years: 10 },
  { id: "DGS20", tenor: "20Y", years: 20 },
  { id: "DGS30", tenor: "30Y", years: 30 },
];

const PERCENTILE_SERIES = ["DGS10", "DGS2", "BAMLC0A0CM", "BAMLH0A0HYM2", "T10Y2Y"];

const WATCHLIST_TICKERS = [
  "TLT", "IEF", "SHY", "BIL", "AGG", "BND", "LQD", "VCIT",
  "HYG", "JNK", "BKLN", "TIP", "MUB", "EMB", "MBB", "GOVT",
  "FLOT", "CWB", "PFF", "AGZ",
];

// Effective duration estimates per ETF — published prospectus values, rounded.
// Used to compute stress-scenario P&L on the client.
const DURATION_BY_TICKER: Record<string, number> = {
  TLT: 17.5, IEF: 7.5, SHY: 1.9, BIL: 0.1, AGG: 6.0, BND: 6.5,
  LQD: 8.4, VCIT: 6.5, HYG: 3.6, JNK: 3.4, BKLN: 0.2, TIP: 6.5,
  MUB: 6.5, EMB: 7.2, MBB: 5.5, GOVT: 6.0, FLOT: 0.1, CWB: 3.0,
  PFF: 6.0, AGZ: 4.0,
};

type Row = unknown[];

async function fetchFredHistory(): Promise<Row[]> {
  // 5y of percentile series + 1y of curve series, in a single union.
  const curveIds = TREASURY_SERIES.map((t) => `'${t.id}'`).join(",");
  const pctIds = PERCENTILE_SERIES.map((id) => `'${id}'`).join(",");
  const sql = `
    SELECT date, series_id, value
    FROM fred_series
    WHERE (series_id IN (${curveIds})
           AND date >= date_sub(current_date(), 400))
       OR (series_id IN (${pctIds})
           AND date >= date_sub(current_date(), 1900))
    ORDER BY date ASC
  `;
  const result = await executeSql(sql);
  return result.rows;
}

async function fetchEtfHistory(): Promise<Row[]> {
  const tickers = WATCHLIST_TICKERS.map((t) => `'${t}'`).join(",");
  const sql = `
    SELECT date, ticker, adj_close
    FROM bond_etf_prices_daily
    WHERE ticker IN (${tickers})
      AND date >= date_sub(current_date(), 400)
    ORDER BY date ASC
  `;
  const result = await executeSql(sql);
  return result.rows;
}

async function fetchEtfUniverse(): Promise<Row[]> {
  const tickers = WATCHLIST_TICKERS.map((t) => `'${t}'`).join(",");
  const sql = `
    SELECT ticker, name, asset_class
    FROM bond_etf_universe
    WHERE ticker IN (${tickers})
  `;
  const result = await executeSql(sql);
  return result.rows;
}

type CurveSnapshot = { tenor: string; yield_pct: number; years: number };

type PercentileBox = {
  current: number;
  min5y: number;
  max5y: number;
  pct5y: number;
  delta30d: number | null;
};

type WatchlistRow = {
  ticker: string;
  name: string;
  assetClass: string;
  duration: number;
  price: number;
  ret1d: number | null;
  ret5d: number | null;
  ret30d: number | null;
  ret252d: number | null;
  hist60: number[];
};

type FixedIncomePayload = {
  kpis: {
    ust10y: { value: number; delta30dBp: number | null };
    ig: { value: number; delta30dBp: number | null };
    hy: { value: number; delta30dBp: number | null };
    curve2s10s: { value: number; delta30dBp: number | null };
  };
  yieldCurve: {
    today: CurveSnapshot[];
    m1: CurveSnapshot[];
    y1: CurveSnapshot[];
    asOf: string;
  };
  percentiles: {
    ust10y: PercentileBox;
    ig: PercentileBox;
    hy: PercentileBox;
    curve2s10s: PercentileBox;
  };
  watchlist: WatchlistRow[];
  asOf: string;
};

function percentileBox(series: { date: string; value: number }[]): PercentileBox | null {
  if (series.length === 0) return null;
  const sorted = series.map((s) => s.value).sort((a, b) => a - b);
  const current = series[series.length - 1].value;
  const m1idx = Math.max(0, series.length - 22);
  const m1val = series[m1idx]?.value ?? current;
  // Rank current in sorted history (0..1).
  const rank = sorted.findIndex((v) => v >= current);
  const pct = rank === -1 ? 1 : rank / Math.max(1, sorted.length - 1);
  return {
    current,
    min5y: sorted[0],
    max5y: sorted[sorted.length - 1],
    pct5y: pct,
    delta30d: current - m1val,
  };
}

function buildPayload(
  fredRows: Row[],
  etfRows: Row[],
  universeRows: Row[],
): FixedIncomePayload {
  // Index FRED rows by series_id → ordered [{date,value}].
  const fredBySeries = new Map<string, { date: string; value: number }[]>();
  for (const r of fredRows) {
    const [d, sid, v] = r as [string, string, number | null];
    if (v == null) continue;
    const arr = fredBySeries.get(sid) ?? [];
    arr.push({ date: d, value: Number(v) });
    fredBySeries.set(sid, arr);
  }

  // Yield curve snapshots: latest available value per series, plus values
  // ~30 trading days and ~252 trading days before that for each tenor.
  const today: CurveSnapshot[] = [];
  const m1: CurveSnapshot[] = [];
  const y1: CurveSnapshot[] = [];
  let asOf = "";
  for (const t of TREASURY_SERIES) {
    const ser = fredBySeries.get(t.id) ?? [];
    if (ser.length === 0) continue;
    const last = ser[ser.length - 1];
    asOf = asOf > last.date ? asOf : last.date;
    today.push({ tenor: t.tenor, yield_pct: last.value, years: t.years });
    const i30 = Math.max(0, ser.length - 22);
    m1.push({ tenor: t.tenor, yield_pct: ser[i30].value, years: t.years });
    const i252 = Math.max(0, ser.length - 252);
    y1.push({ tenor: t.tenor, yield_pct: ser[i252].value, years: t.years });
  }

  // Percentile boxes for the 4 KPIs.
  const ust10y = percentileBox(fredBySeries.get("DGS10") ?? []) ?? {
    current: 0, min5y: 0, max5y: 0, pct5y: 0, delta30d: 0,
  };
  const ig = percentileBox(fredBySeries.get("BAMLC0A0CM") ?? []) ?? {
    current: 0, min5y: 0, max5y: 0, pct5y: 0, delta30d: 0,
  };
  const hy = percentileBox(fredBySeries.get("BAMLH0A0HYM2") ?? []) ?? {
    current: 0, min5y: 0, max5y: 0, pct5y: 0, delta30d: 0,
  };
  const curve = percentileBox(fredBySeries.get("T10Y2Y") ?? []) ?? {
    current: 0, min5y: 0, max5y: 0, pct5y: 0, delta30d: 0,
  };

  // Universe → name/asset-class lookup.
  const uniMap = new Map<string, { name: string; assetClass: string }>();
  for (const r of universeRows) {
    const [ticker, name, assetClass] = r as [string, string, string];
    uniMap.set(ticker, { name, assetClass });
  }

  // ETF history → bucket into per-ticker arrays.
  const etfByTicker = new Map<string, { date: string; price: number }[]>();
  for (const r of etfRows) {
    const [d, ticker, ac] = r as [string, string, number | null];
    if (ac == null) continue;
    const arr = etfByTicker.get(ticker) ?? [];
    arr.push({ date: d, price: Number(ac) });
    etfByTicker.set(ticker, arr);
  }

  const watchlist: WatchlistRow[] = WATCHLIST_TICKERS.map((ticker) => {
    const ser = etfByTicker.get(ticker) ?? [];
    const uni = uniMap.get(ticker) ?? { name: ticker, assetClass: "—" };
    const last = ser[ser.length - 1]?.price ?? 0;
    function lookback(n: number): number | null {
      const idx = ser.length - 1 - n;
      if (idx < 0) return null;
      const past = ser[idx]?.price;
      if (!past) return null;
      return ((last - past) / past) * 100;
    }
    const hist60 = ser.slice(-60).map((p) => p.price);
    return {
      ticker,
      name: uni.name,
      assetClass: uni.assetClass,
      duration: DURATION_BY_TICKER[ticker] ?? 0,
      price: last,
      ret1d: lookback(1),
      ret5d: lookback(5),
      ret30d: lookback(22),
      ret252d: lookback(252),
      hist60,
    };
  });

  return {
    kpis: {
      // FRED yields are in % (e.g. 4.32). Spreads are in % as well; convert to bp for display.
      ust10y: { value: ust10y.current, delta30dBp: ust10y.delta30d != null ? Math.round(ust10y.delta30d * 100) : null },
      ig: { value: ig.current * 100, delta30dBp: ig.delta30d != null ? Math.round(ig.delta30d * 100) : null },
      hy: { value: hy.current * 100, delta30dBp: hy.delta30d != null ? Math.round(hy.delta30d * 100) : null },
      curve2s10s: { value: curve.current * 100, delta30dBp: curve.delta30d != null ? Math.round(curve.delta30d * 100) : null },
    },
    yieldCurve: { today, m1, y1, asOf },
    percentiles: { ust10y, ig, hy, curve2s10s: curve },
    watchlist,
    asOf,
  };
}

const getPayload = unstable_cache(
  async (): Promise<FixedIncomePayload> => {
    const [fred, etf, universe] = await Promise.all([
      fetchFredHistory(),
      fetchEtfHistory(),
      fetchEtfUniverse(),
    ]);
    return buildPayload(fred, etf, universe);
  },
  ["dashboards-fixed-income-payload"],
  { tags: [FIXED_INCOME_CACHE_TAG], revalidate: 3600 },
);

export async function GET() {
  try {
    const payload = await getPayload();
    return NextResponse.json(payload);
  } catch (err) {
    const message = err instanceof Error ? err.message : String(err);
    return NextResponse.json({ error: message }, { status: 500 });
  }
}
