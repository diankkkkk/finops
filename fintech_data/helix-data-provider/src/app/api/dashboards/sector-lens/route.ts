import { NextResponse } from "next/server";
import { unstable_cache } from "next/cache";
import { executeSql } from "@/lib/databricks-sql";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";
export const SECTOR_LENS_CACHE_TAG = "dashboards-sector-lens";

type Row = unknown[];

type SectorAgg = {
  sector: string;
  count: number;
  mktCapB: number;
  ret1d: number;
  ret1w: number;
  ret1m: number;
  retYtd: number;
  quality: number;
  momentum: number;
  value: number;
  lowVol: number;
  esg: number;
};

type Holding = {
  ticker: string;
  name: string;
  sector: string;
  subIndustry: string;
  mktCapB: number;
  ret1d: number;
  retYtd: number;
  quality: number;
  momentum: number;
  value: number;
  lowVol: number;
  esg: number;
};

export type SectorLensPayload = {
  sectors: SectorAgg[];
  topByYtd: Record<string, Holding[]>;
  bottomByYtd: Record<string, Holding[]>;
  totals: { count: number; mktCapB: number };
};

async function fetchSectorAggregates(): Promise<Row[]> {
  const sql = `
    SELECT sector,
           COUNT(*)                       AS count,
           SUM(mkt_cap_usd_b)             AS mkt_cap_b,
           AVG(pct_chg_1d)                AS ret_1d,
           AVG(pct_chg_1w)                AS ret_1w,
           AVG(pct_chg_1m)                AS ret_1m,
           AVG(pct_chg_ytd)               AS ret_ytd,
           AVG(factor_quality)            AS quality,
           AVG(factor_momentum)           AS momentum,
           AVG(factor_value)              AS value,
           AVG(factor_low_vol)            AS low_vol,
           AVG(esg_score)                 AS esg
    FROM equity_universe_enriched
    WHERE sector IS NOT NULL
    GROUP BY sector
    ORDER BY ret_ytd DESC
  `;
  const result = await executeSql(sql);
  return result.rows;
}

async function fetchHoldings(): Promise<Row[]> {
  const sql = `
    SELECT ticker, name, sector, sub_industry, mkt_cap_usd_b,
           pct_chg_1d, pct_chg_ytd,
           factor_quality, factor_momentum, factor_value, factor_low_vol,
           esg_score
    FROM equity_universe_enriched
    WHERE sector IS NOT NULL
    ORDER BY sector, pct_chg_ytd DESC
  `;
  const result = await executeSql(sql);
  return result.rows;
}

function buildPayload(aggRows: Row[], holdingRows: Row[]): SectorLensPayload {
  const sectors: SectorAgg[] = aggRows.map((r) => {
    const [sector, count, mktCapB, ret1d, ret1w, ret1m, retYtd, quality, momentum, value, lowVol, esg] = r as [
      string, number, number, number, number, number, number, number, number, number, number, number,
    ];
    return {
      sector,
      count: Number(count),
      mktCapB: Number(mktCapB),
      ret1d: Number(ret1d) * 100,
      ret1w: Number(ret1w) * 100,
      ret1m: Number(ret1m) * 100,
      retYtd: Number(retYtd) * 100,
      quality: Number(quality),
      momentum: Number(momentum),
      value: Number(value),
      lowVol: Number(lowVol),
      esg: Number(esg),
    };
  });

  const holdings: Holding[] = holdingRows.map((r) => {
    const [ticker, name, sector, subIndustry, mktCapB, ret1d, retYtd, quality, momentum, value, lowVol, esg] = r as [
      string, string, string, string, number, number, number, number, number, number, number, number,
    ];
    return {
      ticker,
      name,
      sector,
      subIndustry,
      mktCapB: Number(mktCapB),
      ret1d: Number(ret1d) * 100,
      retYtd: Number(retYtd) * 100,
      quality: Number(quality),
      momentum: Number(momentum),
      value: Number(value),
      lowVol: Number(lowVol),
      esg: Number(esg),
    };
  });

  const topByYtd: Record<string, Holding[]> = {};
  const bottomByYtd: Record<string, Holding[]> = {};
  const bySector = new Map<string, Holding[]>();
  for (const h of holdings) {
    const arr = bySector.get(h.sector) ?? [];
    arr.push(h);
    bySector.set(h.sector, arr);
  }
  for (const [sector, list] of bySector) {
    const sorted = [...list].sort((a, b) => b.retYtd - a.retYtd);
    topByYtd[sector] = sorted.slice(0, 5);
    bottomByYtd[sector] = sorted.slice(-5).reverse();
  }

  const totals = sectors.reduce(
    (acc, s) => ({ count: acc.count + s.count, mktCapB: acc.mktCapB + s.mktCapB }),
    { count: 0, mktCapB: 0 },
  );

  return { sectors, topByYtd, bottomByYtd, totals };
}

const getPayload = unstable_cache(
  async (): Promise<SectorLensPayload> => {
    const [agg, holdings] = await Promise.all([
      fetchSectorAggregates(),
      fetchHoldings(),
    ]);
    return buildPayload(agg, holdings);
  },
  ["dashboards-sector-lens-payload"],
  { tags: [SECTOR_LENS_CACHE_TAG], revalidate: 3600 },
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
