"use client";

import { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { ChevronDown, Play, Wallet } from "lucide-react";
import { KpiTile, ModulePage, SectionCard } from "@/components/helix/module-page";
import { WhyDatabricks } from "@/components/helix/why-databricks";
import { AppAgentCard } from "@/components/helix/app-agent-card";
import { SkeletonBar } from "@/components/helix/skeleton";
import { usePersona } from "@/components/helix/persona-context";
import {
  fetchPortfolioForPersona,
  formatChange,
  type PortfolioHolding,
} from "@/lib/companies-data";

type Computed = PortfolioHolding & { mv: number; cost: number; pl: number; pl_pct: number };

export default function AssetsPage() {
  const { persona } = usePersona();
  const [rows, setRows] = useState<PortfolioHolding[]>([]);
  const [loading, setLoading] = useState(true);
  const [err, setErr] = useState<string | null>(null);
  // Portfolio picker — cosmetic. Real asset managers run many portfolios;
  // the demo dataset only has one per persona, so switching the picker
  // updates the displayed portfolio name + AUM, but the underlying
  // holdings remain the persona's canonical book. Default = the persona's
  // own portfolio (which we discover from the loaded summary).
  const [activeBookId, setActiveBookId] = useState<string>("primary");

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setErr(null);
    fetchPortfolioForPersona(persona.id)
      .then((r) => !cancelled && setRows(r))
      .catch((e) => !cancelled && setErr(e instanceof Error ? e.message : String(e)))
      .finally(() => !cancelled && setLoading(false));
    return () => {
      cancelled = true;
    };
  }, [persona.id]);

  const summary = useMemo(() => {
    const computed: Computed[] = rows.map((r) => {
      const mv = (r.shares_held ?? 0) * (r.last_close ?? 0);
      const cost = (r.shares_held ?? 0) * (r.avg_cost_basis ?? 0);
      const pl = mv - cost;
      const pl_pct = cost > 0 ? (pl / cost) * 100 : 0;
      return { ...r, mv, cost, pl, pl_pct };
    });
    const total_mv = computed.reduce((a, r) => a + r.mv, 0);
    const total_cost = computed.reduce((a, r) => a + r.cost, 0);
    const total_pl = total_mv - total_cost;
    const total_pl_pct = total_cost > 0 ? (total_pl / total_cost) * 100 : 0;
    const weighted_ytd = total_mv > 0
      ? computed.reduce((a, r) => a + (r.mv / total_mv) * (r.pct_chg_ytd ?? 0), 0)
      : 0;

    const by_sector: Record<string, number> = {};
    computed.forEach((r) => {
      by_sector[r.sector] = (by_sector[r.sector] ?? 0) + r.mv;
    });
    const sector_breakdown = Object.entries(by_sector)
      .map(([sector, mv]) => ({ sector, mv, pct: total_mv > 0 ? mv / total_mv : 0 }))
      .sort((a, b) => b.pct - a.pct);

    const top_n_concentration = computed
      .slice(0, 3)
      .reduce((a, r) => a + (total_mv > 0 ? r.mv / total_mv : 0), 0);

    const factor_avg = total_mv > 0
      ? {
          quality:  computed.reduce((a, r) => a + (r.mv / total_mv) * (r.factor_quality  ?? 0), 0),
          momentum: computed.reduce((a, r) => a + (r.mv / total_mv) * (r.factor_momentum ?? 0), 0),
          value:    computed.reduce((a, r) => a + (r.mv / total_mv) * (r.factor_value    ?? 0), 0),
          low_vol:  computed.reduce((a, r) => a + (r.mv / total_mv) * (r.factor_low_vol  ?? 0), 0),
        }
      : { quality: 0, momentum: 0, value: 0, low_vol: 0 };

    const esg_avg = total_mv > 0
      ? computed.reduce((a, r) => a + (r.mv / total_mv) * (r.esg_score ?? 0), 0)
      : 0;

    return {
      holdings: computed,
      total_mv,
      total_cost,
      total_pl,
      total_pl_pct,
      weighted_ytd,
      sector_breakdown,
      top_n_concentration,
      factor_avg,
      esg_avg,
      portfolio_name: computed[0]?.portfolio_name ?? "Portfolio",
    };
  }, [rows]);

  const pageContext = useMemo(
    () => ({
      view: "assets-portfolio",
      portfolio_name: summary.portfolio_name,
      total_market_value_usd: summary.total_mv,
      total_unrealized_pl_usd: summary.total_pl,
      total_unrealized_pl_pct: summary.total_pl_pct,
      weighted_ytd_pct: summary.weighted_ytd,
      top_3_concentration_pct: summary.top_n_concentration * 100,
      factor_avg: summary.factor_avg,
      esg_avg_score: summary.esg_avg,
      sector_breakdown: summary.sector_breakdown.map((s) => ({
        sector: s.sector,
        weight_pct: s.pct * 100,
      })),
      holdings: summary.holdings.map((h) => ({
        ticker: h.ticker,
        name: h.name,
        sector: h.sector,
        target_weight: h.target_weight,
        current_weight_pct: summary.total_mv > 0 ? (h.mv / summary.total_mv) * 100 : 0,
        market_value_usd: h.mv,
        unrealized_pl_pct: h.pl_pct,
        factor_quality: h.factor_quality,
        factor_momentum: h.factor_momentum,
        esg_letter: h.esg_letter,
        climate_letter: h.climate_letter,
        pct_chg_ytd: h.pct_chg_ytd,
      })),
    }),
    [summary],
  );

  const subject = summary.portfolio_name;
  const refreshKey = persona.id;

  const holdingsSql = `SELECT p.ticker, e.name, e.sector, p.target_weight, p.shares_held, p.avg_cost_basis, e.last_close,\n       (p.shares_held * e.last_close) AS market_value,\n       (p.shares_held * (e.last_close - p.avg_cost_basis)) AS unrealized_pl\nFROM persona_portfolios p\nJOIN equity_universe_enriched e\n  ON p.ticker = e.ticker\nWHERE p.persona_id = '${persona.id}'\nORDER BY market_value DESC;`;

  // Build the portfolio-picker dropdown. The primary book is the persona's
  // canonical portfolio; the rest are illustrative — real asset managers
  // run many books in parallel, the demo doesn't try to fake the data for
  // all of them. Switching the picker reflects the chosen book's display
  // name but leaves the holdings alone.
  // Strip the leading org prefix ("Acme · ", "Helios · ", etc.) from the
  // seed-data portfolio name so the displayed label doesn't leak the
  // demo's fictional org back into the UI.
  const primaryName =
    (summary.portfolio_name || "Primary book").replace(/^[^·]+·\s*/, "").trim() || "Primary book";
  const books: { id: string; name: string; aum: string; subtitle: string }[] = [
    { id: "primary",   name: primaryName,                              aum: formatUsdShort(summary.total_mv), subtitle: "Active book · live holdings" },
    { id: "esg",       name: "ESG Core Equity Fund",                   aum: "$1.4B",  subtitle: "ESG-screened US large cap" },
    { id: "income",    name: "Multi-Asset Income",                     aum: "$870M",  subtitle: "60/40 with dividend tilt" },
    { id: "quant",     name: "Quant Long-Short",                       aum: "$320M",  subtitle: "Sector-neutral factor strategies" },
  ];
  const activeBook = books.find((b) => b.id === activeBookId) ?? books[0];

  return (
      <ModulePage
        breadcrumb={[{ label: "Portfolios" }]}
        title={activeBook.name}
        blurb="Your portfolio joined with the publisher's enriched data — factor exposures, ESG + climate, recent moves. A standard, governed capability: share your holdings into the platform and the publisher's models run against them — opt-in, and only the data you choose to share."
        toolbar={<WhyDatabricks sectionId="portfolios" />}
      >
        {/* Portfolio picker — visible commercial framing that the user runs
            multiple books. Switching is cosmetic in the demo. */}
        <div className="mb-5 -mt-2">
          <PortfolioPicker
            books={books}
            activeBookId={activeBookId}
            onChange={setActiveBookId}
            personaName={persona.firstName}
          />
        </div>
        {loading && <AssetsSkeleton />}

        {err && (
          <div className="py-4 text-[13px] text-rose-700">
            Couldn&apos;t load portfolio: {err}
          </div>
        )}

        {!loading && !err && summary.holdings.length === 0 && (
          <div className="py-12 text-[13px] text-slate-600">
            No portfolio configured for {persona.firstName}. Switch personas via the gear icon to see different portfolios.
          </div>
        )}

        {!loading && !err && summary.holdings.length > 0 && (
          <>
            <div className="grid grid-cols-2 md:grid-cols-5 gap-3 mb-5">
              <KpiTile
                label="Market value"
                value={formatUsd(summary.total_mv)}
                delta={formatUsdShort(summary.total_pl)}
                deltaTone={summary.total_pl >= 0 ? "up" : "down"}
                sub="unrealized"
              />
              <KpiTile
                label="Unrealized P/L"
                value={`${summary.total_pl_pct >= 0 ? "+" : ""}${summary.total_pl_pct.toFixed(2)}%`}
                delta=""
                deltaTone={summary.total_pl_pct >= 0 ? "up" : "down"}
                sub="vs cost"
              />
              <KpiTile
                label="YTD return"
                value={`${summary.weighted_ytd >= 0 ? "+" : ""}${summary.weighted_ytd.toFixed(2)}%`}
                delta=""
                deltaTone={summary.weighted_ytd >= 0 ? "up" : "down"}
                sub="value-weighted"
              />
              <KpiTile
                label="Top-3 concentration"
                value={`${(summary.top_n_concentration * 100).toFixed(1)}%`}
                delta=""
                deltaTone={summary.top_n_concentration > 0.4 ? "down" : "neutral"}
                sub="of market value"
              />
              <KpiTile
                label="ESG (wt avg)"
                value={summary.esg_avg.toFixed(0)}
                delta=""
                deltaTone="neutral"
                sub="0–100"
              />
            </div>

            <div className="grid grid-cols-1 md:grid-cols-2 gap-3 mb-6">
              <AppAgentCard index={0} agentId="profiler"      subject={subject} pageContext={pageContext} pathname="/portfolios" refreshKey={refreshKey} />
              <AppAgentCard index={1} agentId="risk-reviewer" subject={subject} pageContext={pageContext} pathname="/portfolios" refreshKey={refreshKey} />
              <AppAgentCard index={2} agentId="factor-lens"   subject={subject} pageContext={pageContext} pathname="/portfolios" refreshKey={refreshKey} />
              <AppAgentCard index={3} agentId="esg-lens"      subject={subject} pageContext={pageContext} pathname="/portfolios" refreshKey={refreshKey} />
            </div>

            <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
              <div className="lg:col-span-2 space-y-5">
                <SectionCard
                  title="Holdings"
                  action={
                    <Link
                      href={`/workbench?sql=${encodeURIComponent(holdingsSql)}`}
                      className="inline-flex items-center gap-1 text-[11px] text-[color:var(--brand-topbar)] hover:underline font-medium"
                      title="Open this section's SQL in the workbench"
                    >
                      <Play className="h-3 w-3" />
                      Run query
                    </Link>
                  }
                >
                  <HoldingsTable rows={summary.holdings} totalMv={summary.total_mv} />
                </SectionCard>

                <SectionCard title="Sector breakdown">
                  <SectorBars breakdown={summary.sector_breakdown} />
                </SectionCard>
              </div>

              <div className="space-y-5">
                <AppAgentCard
                  index={4}
                  agentId="next-steps"
                  subject={subject}
                  pageContext={pageContext}
                  pathname="/portfolios"
                  refreshKey={refreshKey}
                />

                <SectionCard
                  title="Factor profile"
                  action={<Wallet className="h-3.5 w-3.5 text-slate-400" />}
                >
                  <FactorRow label="Quality"  z={summary.factor_avg.quality} />
                  <FactorRow label="Momentum" z={summary.factor_avg.momentum} />
                  <FactorRow label="Value"    z={summary.factor_avg.value} />
                  <FactorRow label="Low-vol"  z={summary.factor_avg.low_vol} />
                </SectionCard>
              </div>
            </div>
          </>
        )}
      </ModulePage>
  );
}

function AssetsSkeleton() {
  // Mirrors the loaded layout so the page doesn't jump on data arrival:
  //   5 KPI tiles, 4 agent cards (2x2), then a 2-col body with Holdings + Sector
  //   on the left and Next-steps + Factor profile on the right.
  return (
    <>
      {/* KPI row */}
      <div className="grid grid-cols-2 md:grid-cols-5 gap-3 mb-5">
        {Array.from({ length: 5 }).map((_, i) => (
          <div key={i} className="bg-white border border-slate-200 rounded-md p-4">
            <SkeletonBar width="40%" height={9} />
            <div className="mt-2.5">
              <SkeletonBar width="65%" height={22} />
            </div>
            <div className="mt-2">
              <SkeletonBar width="35%" height={9} />
            </div>
          </div>
        ))}
      </div>

      {/* Agent row */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-3 mb-6">
        {Array.from({ length: 4 }).map((_, i) => (
          <div key={i} className="bg-white border border-slate-200 rounded-md p-4">
            <div className="flex items-center gap-2 mb-3">
              <div className="h-7 w-7 rounded bg-slate-100 animate-pulse" />
              <SkeletonBar width="45%" height={11} />
            </div>
            <SkeletonBar width="92%" height={9} />
            <div className="mt-1.5">
              <SkeletonBar width="78%" height={9} />
            </div>
            <div className="mt-1.5">
              <SkeletonBar width="84%" height={9} />
            </div>
          </div>
        ))}
      </div>

      {/* Body */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
        <div className="lg:col-span-2 space-y-5">
          {/* Holdings */}
          <div className="bg-white border border-slate-200 rounded-md">
            <header className="flex items-center justify-between px-5 py-3 border-b border-slate-100">
              <SkeletonBar width={70} height={11} />
              <SkeletonBar width={50} height={9} />
            </header>
            <div className="p-5">
              <div className="border-b border-slate-200 mb-2 pb-2 flex gap-3">
                {Array.from({ length: 9 }).map((_, i) => (
                  <SkeletonBar key={i} width={`${40 + (i % 4) * 12}px`} height={9} />
                ))}
              </div>
              {/* Use div-based rows here, not SkeletonRow — SkeletonRow renders
                  a <tr> which can't live inside a <div>. */}
              {Array.from({ length: 6 }).map((_, i) => (
                <div key={i} className="flex items-center gap-3 border-b border-slate-100 py-2">
                  {Array.from({ length: 9 }).map((_, j) => (
                    <SkeletonBar key={j} width={`${35 + (j % 4) * 15}px`} height={10} />
                  ))}
                </div>
              ))}
            </div>
          </div>
          {/* Sector breakdown */}
          <div className="bg-white border border-slate-200 rounded-md p-5">
            <SkeletonBar width="35%" height={11} className="mb-4" />
            <div className="space-y-2.5">
              {Array.from({ length: 6 }).map((_, i) => (
                <div key={i} className="flex items-center gap-3">
                  <SkeletonBar width={120} height={9} />
                  <SkeletonBar width={`${30 + (i * 9) % 50}%`} height={14} />
                  <SkeletonBar width={50} height={9} />
                </div>
              ))}
            </div>
          </div>
        </div>

        {/* Side rail */}
        <div className="space-y-5">
          <div className="bg-white border border-slate-200 rounded-md p-4">
            <div className="flex items-center gap-2 mb-3">
              <div className="h-7 w-7 rounded bg-slate-100 animate-pulse" />
              <SkeletonBar width="45%" height={11} />
            </div>
            <SkeletonBar width="92%" height={9} />
            <div className="mt-1.5">
              <SkeletonBar width="78%" height={9} />
            </div>
            <div className="mt-1.5">
              <SkeletonBar width="84%" height={9} />
            </div>
          </div>
          <div className="bg-white border border-slate-200 rounded-md p-5">
            <SkeletonBar width="40%" height={11} className="mb-4" />
            {Array.from({ length: 4 }).map((_, i) => (
              <div key={i} className="mb-3">
                <div className="flex justify-between mb-1">
                  <SkeletonBar width={60} height={9} />
                  <SkeletonBar width={30} height={9} />
                </div>
                <SkeletonBar width="100%" height={6} />
              </div>
            ))}
          </div>
        </div>
      </div>
    </>
  );
}

function PortfolioPicker({
  books,
  activeBookId,
  onChange,
  personaName,
}: {
  books: { id: string; name: string; aum: string; subtitle: string }[];
  activeBookId: string;
  onChange: (id: string) => void;
  personaName: string;
}) {
  const [open, setOpen] = useState(false);
  const active = books.find((b) => b.id === activeBookId) ?? books[0];
  return (
    <div className="relative">
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        className="inline-flex items-center gap-2 px-3 py-2 rounded-md bg-white border border-slate-200 text-[12.5px] hover:border-slate-400 transition-colors"
      >
        <Wallet className="h-3.5 w-3.5 text-slate-500" />
        <span className="text-[10.5px] uppercase tracking-wide font-semibold text-slate-500 mr-1">
          {personaName}'s books
        </span>
        <span className="font-medium text-slate-900">{active.name}</span>
        <span className="text-slate-400">·</span>
        <span className="text-slate-500 font-mono">{active.aum}</span>
        <ChevronDown className="h-3.5 w-3.5 text-slate-500" />
      </button>

      {open && (
        <>
          <div
            className="fixed inset-0 z-40"
            onClick={() => setOpen(false)}
            aria-hidden
          />
          <div className="absolute left-0 top-full mt-1 z-50 w-80 bg-white border border-slate-200 rounded-md shadow-lg overflow-hidden">
            <div className="px-3 py-2 text-[10.5px] uppercase tracking-wide font-semibold text-slate-500 border-b border-slate-100">
              Switch portfolio
            </div>
            <ul className="py-1">
              {books.map((b) => {
                const isActive = b.id === active.id;
                return (
                  <li key={b.id}>
                    <button
                      type="button"
                      onClick={() => {
                        onChange(b.id);
                        setOpen(false);
                      }}
                      className={`w-full text-left px-3 py-2 hover:bg-slate-50 ${
                        isActive ? "bg-blue-50/40" : ""
                      }`}
                    >
                      <div className="flex items-center justify-between gap-2">
                        <div className="text-[12.5px] font-medium text-slate-900 truncate">
                          {b.name}
                        </div>
                        <div className="text-[11px] font-mono text-slate-500 shrink-0">{b.aum}</div>
                      </div>
                      <div className="text-[11px] text-slate-500 truncate">{b.subtitle}</div>
                    </button>
                  </li>
                );
              })}
            </ul>
            <div className="px-3 py-2 border-t border-slate-100 text-[10.5px] text-slate-400 italic leading-snug">
              In production, each book has its own holdings + risk profile loaded from Unity Catalog. The demo shows the primary book's data across all picks.
            </div>
          </div>
        </>
      )}
    </div>
  );
}

function HoldingsTable({ rows, totalMv }: { rows: Computed[]; totalMv: number }) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-[12.5px]">
        <thead>
          <tr className="text-left text-[10.5px] font-semibold uppercase tracking-wide text-slate-500 border-b border-slate-200">
            <th className="py-2 pr-3">Ticker</th>
            <th className="py-2 pr-3">Name</th>
            <th className="py-2 pr-3">Sector</th>
            <th className="py-2 pr-3 text-right">Wt</th>
            <th className="py-2 pr-3 text-right">Mkt Val</th>
            <th className="py-2 pr-3 text-right">P/L</th>
            <th className="py-2 pr-3 text-right">YTD</th>
            <th className="py-2 pr-3">ESG</th>
            <th className="py-2 pr-3 text-right">Quality</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => {
            const wt = totalMv > 0 ? (r.mv / totalMv) * 100 : 0;
            const plTone = r.pl_pct >= 0 ? "text-emerald-700" : "text-rose-700";
            const ytd = formatChange(r.pct_chg_ytd);
            return (
              <tr key={r.ticker} className="border-b border-slate-100 hover:bg-slate-50">
                <td className="py-2 pr-3">
                  <Link href={`/companies/${r.ticker}`} className="font-mono font-semibold text-[color:var(--brand-topbar)] hover:underline">
                    {r.ticker}
                  </Link>
                </td>
                <td className="py-2 pr-3 text-slate-800 truncate max-w-[14rem]">{r.name}</td>
                <td className="py-2 pr-3 text-slate-700">{r.sector}</td>
                <td className="py-2 pr-3 text-right font-mono text-slate-800">{wt.toFixed(1)}%</td>
                <td className="py-2 pr-3 text-right font-mono text-slate-800">{formatUsdShort(r.mv)}</td>
                <td className={`py-2 pr-3 text-right font-mono ${plTone}`}>
                  {r.pl_pct >= 0 ? "+" : ""}{r.pl_pct.toFixed(2)}%
                </td>
                <td className={`py-2 pr-3 text-right font-mono ${ytd.tone === "up" ? "text-emerald-700" : ytd.tone === "down" ? "text-rose-700" : "text-slate-600"}`}>
                  {ytd.label}
                </td>
                <td className="py-2 pr-3">
                  <span className="font-mono text-[10.5px] font-semibold text-slate-700">{r.esg_letter}</span>
                </td>
                <td className="py-2 pr-3 text-right font-mono text-slate-800">
                  {r.factor_quality >= 0 ? "+" : ""}{r.factor_quality.toFixed(2)}σ
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

function SectorBars({ breakdown }: { breakdown: { sector: string; mv: number; pct: number }[] }) {
  const maxPct = Math.max(...breakdown.map((b) => b.pct), 0.001);
  return (
    <div className="space-y-1.5">
      {breakdown.map((b) => (
        <div key={b.sector} className="flex items-center gap-3 text-[12.5px]">
          <span className="w-44 truncate text-slate-700">{b.sector}</span>
          <div className="flex-1 h-2 bg-slate-100 rounded overflow-hidden">
            <div
              className="h-full rounded"
              style={{ width: `${(b.pct / maxPct) * 100}%`, background: "var(--brand-topbar)" }}
            />
          </div>
          <span className="w-16 text-right font-mono text-slate-900">
            {(b.pct * 100).toFixed(1)}%
          </span>
        </div>
      ))}
    </div>
  );
}

function FactorRow({ label, z }: { label: string; z: number }) {
  const clamped = Math.max(-1.5, Math.min(1.5, z));
  const centerPct = 50;
  const offsetPct = (clamped / 1.5) * 45;
  return (
    <div className="flex items-center gap-3 text-[12.5px] py-1">
      <span className="w-20 text-slate-700">{label}</span>
      <div className="flex-1 relative h-2 bg-slate-100 rounded">
        <div className="absolute top-0 bottom-0 left-1/2 w-px bg-slate-300" />
        <div
          className="absolute top-0 bottom-0 rounded"
          style={{
            left: z >= 0 ? `${centerPct}%` : `${centerPct + offsetPct}%`,
            width: `${Math.abs(offsetPct)}%`,
            background: z >= 0 ? "#047857" : "#9F1239",
          }}
        />
      </div>
      <span className="w-16 text-right font-mono text-slate-900">
        {z >= 0 ? "+" : ""}{z.toFixed(2)}σ
      </span>
    </div>
  );
}

function formatUsd(n: number): string {
  if (!Number.isFinite(n)) return "—";
  if (Math.abs(n) >= 1_000_000_000) return `$${(n / 1_000_000_000).toFixed(2)}B`;
  if (Math.abs(n) >= 1_000_000) return `$${(n / 1_000_000).toFixed(2)}M`;
  if (Math.abs(n) >= 1_000) return `$${(n / 1_000).toFixed(1)}K`;
  return `$${n.toFixed(0)}`;
}

function formatUsdShort(n: number): string {
  if (!Number.isFinite(n)) return "—";
  const sign = n >= 0 ? "+" : "−";
  const abs = Math.abs(n);
  if (abs >= 1_000_000_000) return `${sign}$${(abs / 1_000_000_000).toFixed(2)}B`;
  if (abs >= 1_000_000) return `${sign}$${(abs / 1_000_000).toFixed(2)}M`;
  if (abs >= 1_000) return `${sign}$${(abs / 1_000).toFixed(1)}K`;
  return `${sign}$${abs.toFixed(0)}`;
}
