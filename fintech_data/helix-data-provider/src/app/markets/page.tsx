"use client";

import Link from "next/link";
import { ArrowRight, Play, TrendingUp, TrendingDown } from "lucide-react";
import {
  KpiTile,
  ModulePage,
  SectionCard,
  MiniSparkline,
} from "@/components/helix/module-page";
import { WhyDatabricks } from "@/components/helix/why-databricks";
import { AppAgentCard } from "@/components/helix/app-agent-card";

const TREASURY_CURVE = [
  { tenor: "1M",  yield: 4.51 },
  { tenor: "3M",  yield: 4.43 },
  { tenor: "6M",  yield: 4.32 },
  { tenor: "1Y",  yield: 4.18 },
  { tenor: "2Y",  yield: 4.02 },
  { tenor: "5Y",  yield: 4.11 },
  { tenor: "7Y",  yield: 4.22 },
  { tenor: "10Y", yield: 4.32 },
  { tenor: "20Y", yield: 4.61 },
  { tenor: "30Y", yield: 4.49 },
];

const SECTOR_RETURNS = [
  { sector: "Information Technology", ytd: 24.6, mtd: 1.8, tone: "up" as const },
  { sector: "Communication Services",   ytd: 19.4, mtd: 2.1, tone: "up" as const },
  { sector: "Financials",               ytd: 17.2, mtd: 0.9, tone: "up" as const },
  { sector: "Industrials",              ytd: 13.0, mtd: 0.5, tone: "up" as const },
  { sector: "Consumer Discretionary",   ytd: 10.7, mtd: -0.4, tone: "down" as const },
  { sector: "Health Care",              ytd:  6.2, mtd: 0.3,  tone: "up" as const },
  { sector: "Energy",                   ytd:  4.4, mtd: -1.2, tone: "down" as const },
  { sector: "Consumer Staples",         ytd:  3.9, mtd: 0.7,  tone: "up" as const },
  { sector: "Utilities",                ytd:  2.1, mtd: 0.2,  tone: "up" as const },
  { sector: "Real Estate",              ytd: -1.5, mtd: -1.8, tone: "down" as const },
  { sector: "Materials",                ytd: -2.8, mtd: -0.9, tone: "down" as const },
];

const SPREAD_INDICES = [
  { name: "US IG Master", current: 118, change: 2,  tone: "down" as const, hist: [125, 122, 120, 119, 117, 116, 115, 117, 118] },
  { name: "US HY Master", current: 412, change: 8,  tone: "down" as const, hist: [398, 402, 405, 400, 395, 402, 407, 410, 412] },
  { name: "US IG AAA",    current:  44, change: -1, tone: "up"   as const, hist: [49, 48, 47, 46, 46, 45, 44, 45, 44] },
  { name: "US IG BBB",    current: 144, change: 3,  tone: "down" as const, hist: [152, 149, 147, 145, 143, 142, 141, 143, 144] },
  { name: "US HY BB",     current: 269, change: 6,  tone: "down" as const, hist: [258, 260, 262, 260, 257, 262, 265, 267, 269] },
  { name: "US HY CCC",    current: 833, change: 22, tone: "down" as const, hist: [780, 795, 802, 798, 805, 815, 825, 830, 833] },
];

function RunQueryLink({ sql }: { sql: string }) {
  return (
    <Link
      href={`/workbench?sql=${encodeURIComponent(sql)}`}
      className="inline-flex items-center gap-1 text-[11px] text-[color:var(--brand-topbar)] hover:underline font-medium"
      title="Open this section's SQL in the workbench"
    >
      <Play className="h-3 w-3" />
      Run query
    </Link>
  );
}

export default function MarketsPage() {
  // Page context for the AI agents — compact projection of the static
  // market data so the MAS can synthesize without a full table dump.
  const pageContext = {
    view: "markets",
    kpis: {
      sp500: 5932,
      sp500_chg: 0.74,
      vix: 14.2,
      curve_2s10s_bp: 30,
      dxy: 103.8,
    },
    sector_returns: SECTOR_RETURNS,
    spread_indices: SPREAD_INDICES,
    treasury_curve: TREASURY_CURVE,
  };
  const subject = "the cross-asset market snapshot (equities + fixed income + macro)";

  return (
      <ModulePage
        breadcrumb={[{ label: "Markets" }]}
        title="Market Snapshot"
        blurb="Cross-asset view of US equities, fixed income, and macro signals. Spread indices, yield curve, and sector returns refresh daily."
        toolbar={<WhyDatabricks sectionId="markets-snapshot" />}
      >
        <div className="grid grid-cols-2 md:grid-cols-4 gap-3 mb-5">
          <KpiTile label="S&P 500" value="5,932" delta="+0.74%" deltaTone="up" sub="last close" />
          <KpiTile label="VIX" value="14.2" delta="-1.1" deltaTone="up" sub="intraday" />
          <KpiTile label="2s10s curve" value="+30bp" delta="+4bp" deltaTone="up" sub="dis-inverted" />
          <KpiTile label="DXY (USD)" value="103.8" delta="-0.3" deltaTone="neutral" sub="vs basket" />
        </div>

        {/* AI agent panel — three specialists framing the current view for
            the active persona. Staggered fires to keep MAS calls smooth. */}
        <div className="grid grid-cols-1 md:grid-cols-3 gap-3 mb-6">
          <AppAgentCard
            index={0}
            agentId="profiler"
            subject={subject}
            pageContext={pageContext}
            pathname="/markets"
            refreshKey="markets"
          />
          <AppAgentCard
            index={1}
            agentId="movers"
            subject={subject}
            pageContext={pageContext}
            pathname="/markets"
            refreshKey="markets"
          />
          <AppAgentCard
            index={2}
            agentId="next-steps"
            subject={subject}
            pageContext={pageContext}
            pathname="/markets"
            refreshKey="markets"
          />
        </div>

        <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
          <SectionCard
            title="US Treasury yield curve"
            action={
              <RunQueryLink
                sql={`SELECT series_id, observation_date, value\nFROM raw_fred_series\nWHERE series_id IN ('DGS1MO','DGS3MO','DGS6MO','DGS1','DGS2','DGS5','DGS7','DGS10','DGS20','DGS30')\n  AND observation_date >= current_date() - INTERVAL 5 DAYS\nORDER BY observation_date DESC, series_id;`}
              />
            }
          >
            <div className="space-y-1.5">
              {TREASURY_CURVE.map((t) => {
                const max = Math.max(...TREASURY_CURVE.map((x) => x.yield));
                const min = Math.min(...TREASURY_CURVE.map((x) => x.yield));
                const pct = ((t.yield - min) / (max - min)) * 100;
                return (
                  <div key={t.tenor} className="flex items-center gap-3 text-[13px]">
                    <span className="w-10 text-slate-600 font-mono">{t.tenor}</span>
                    <div className="flex-1 h-2 bg-slate-100 rounded overflow-hidden">
                      <div
                        className="h-full rounded"
                        style={{ width: `${pct}%`, background: "var(--brand-topbar)" }}
                      />
                    </div>
                    <span className="w-16 text-right font-mono text-slate-900">
                      {t.yield.toFixed(2)}%
                    </span>
                  </div>
                );
              })}
            </div>
          </SectionCard>

          <SectionCard
            title="Corporate spread indices"
            action={
              <RunQueryLink
                sql={`SELECT ticker, name, asset_class, oas_bps\nFROM bond_etf_universe\nORDER BY oas_bps DESC;`}
              />
            }
          >
            <table className="w-full text-[13px]">
              <thead>
                <tr className="text-left text-[11px] font-semibold uppercase tracking-wide text-slate-500 border-b border-slate-200">
                  <th className="py-2 pr-3">Index</th>
                  <th className="py-2 pr-3 text-right">OAS</th>
                  <th className="py-2 pr-3 text-right">1d</th>
                  <th className="py-2">90d trend</th>
                </tr>
              </thead>
              <tbody>
                {SPREAD_INDICES.map((s) => (
                  <tr key={s.name} className="border-b border-slate-100">
                    <td className="py-2 pr-3 text-slate-700">{s.name}</td>
                    <td className="py-2 pr-3 text-right font-mono font-medium text-slate-900">
                      {s.current}bp
                    </td>
                    <td className={`py-2 pr-3 text-right font-mono ${s.tone === "up" ? "text-emerald-700" : "text-rose-700"}`}>
                      {s.tone === "up" ? "" : "+"}{s.change}bp
                    </td>
                    <td className="py-2"><MiniSparkline points={s.hist} tone={s.tone} /></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </SectionCard>

          <SectionCard
            title="S&P 500 sector returns"
            action={
              <RunQueryLink
                sql={`SELECT sector,\n       COUNT(*)              AS companies,\n       AVG(pct_chg_ytd)      AS avg_ytd_pct,\n       AVG(pct_chg_1m)       AS avg_1m_pct,\n       AVG(factor_quality)   AS avg_quality_factor\nFROM equity_universe_enriched\nGROUP BY sector\nORDER BY avg_ytd_pct DESC;`}
              />
            }
          >
            <div className="space-y-1">
              {SECTOR_RETURNS.map((s) => (
                <div key={s.sector} className="flex items-center gap-3 text-[13px] py-1">
                  <div className="flex-1 text-slate-700">{s.sector}</div>
                  <div className="flex items-center gap-1.5 w-20 justify-end font-mono">
                    {s.tone === "up" ? <TrendingUp className="h-3 w-3 text-emerald-600" /> : <TrendingDown className="h-3 w-3 text-rose-600" />}
                    <span className={s.tone === "up" ? "text-emerald-700" : "text-rose-700"}>
                      {s.ytd > 0 ? "+" : ""}{s.ytd.toFixed(1)}%
                    </span>
                  </div>
                  <div className="w-16 text-right text-[11px] text-slate-500 font-mono">
                    {s.mtd > 0 ? "+" : ""}{s.mtd.toFixed(1)}% MTD
                  </div>
                </div>
              ))}
            </div>
          </SectionCard>

          <SectionCard
            title="Bond ETF performance (1Y total return)"
            action={
              <RunQueryLink
                sql={`SELECT u.ticker, u.name, u.asset_class,\n       AVG(p.daily_return_pct) * 252 AS annualized_return_pct\nFROM bond_etf_universe u\nJOIN bond_etf_prices_daily p\n  ON u.ticker = p.ticker\nWHERE p.observation_date >= current_date() - INTERVAL 1 YEAR\nGROUP BY u.ticker, u.name, u.asset_class\nORDER BY annualized_return_pct DESC;`}
              />
            }
          >
            <div className="space-y-2.5 text-[13px]">
              {[
                { t: "TLT",  n: "20+ Yr Treasury",     ret: 8.2,  tone: "up" as const },
                { t: "IEF",  n: "7-10 Yr Treasury",    ret: 4.5,  tone: "up" as const },
                { t: "AGG",  n: "Aggregate Bond",      ret: 3.7,  tone: "up" as const },
                { t: "LQD",  n: "IG Corporate",        ret: 3.2,  tone: "up" as const },
                { t: "HYG",  n: "HY Corporate",        ret: 6.9,  tone: "up" as const },
                { t: "EMB",  n: "EM USD Bonds",        ret: 5.4,  tone: "up" as const },
                { t: "MUB",  n: "National Muni",       ret: 2.1,  tone: "up" as const },
                { t: "TIP",  n: "TIPS",                ret: 1.4,  tone: "up" as const },
              ].map((e) => (
                <div key={e.t} className="flex items-center gap-3">
                  <span className="font-mono font-medium text-slate-900 w-12">{e.t}</span>
                  <span className="flex-1 text-slate-600">{e.n}</span>
                  <span className={`font-mono ${e.tone === "up" ? "text-emerald-700" : "text-rose-700"}`}>
                    +{e.ret.toFixed(1)}%
                  </span>
                </div>
              ))}
            </div>
          </SectionCard>
        </div>
      </ModulePage>
  );
}
