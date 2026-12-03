"use client";

import { useMemo, useState } from "react";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { ArrowLeft, ChevronRight, Sparkles, TrendingDown, TrendingUp } from "lucide-react";
import { BrandedText } from "@/components/helix/branded-text";
import { WhyDatabricks } from "@/components/helix/why-databricks";

// ---- Data model (mirrors API payload) ----------------------------------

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
type Payload = {
  sectors: SectorAgg[];
  topByYtd: Record<string, Holding[]>;
  bottomByYtd: Record<string, Holding[]>;
  totals: { count: number; mktCapB: number };
};

// ---- Heatmap dimensions ------------------------------------------------

type MetricId = "ret_1d" | "ret_1w" | "ret_1m" | "ret_ytd" | "factors";

const RETURN_METRICS: { id: Exclude<MetricId, "factors">; label: string; key: keyof SectorAgg }[] = [
  { id: "ret_1d", label: "1d", key: "ret1d" },
  { id: "ret_1w", label: "1w", key: "ret1w" },
  { id: "ret_1m", label: "1m", key: "ret1m" },
  { id: "ret_ytd", label: "YTD", key: "retYtd" },
];

const FACTORS: { key: keyof SectorAgg; label: string }[] = [
  { key: "quality", label: "Quality" },
  { key: "momentum", label: "Momentum" },
  { key: "value", label: "Value" },
  { key: "lowVol", label: "Low Vol" },
  { key: "esg", label: "ESG" },
];

// ---- Page --------------------------------------------------------------

export default function SectorStyleLensPage() {
  const [view, setView] = useState<"returns" | "factors">("returns");
  const [selectedSector, setSelectedSector] = useState<string | null>(null);

  const { data, isLoading, error } = useQuery<Payload>({
    queryKey: ["desks", "sector-style-lens"],
    queryFn: async () => {
      const res = await fetch("/api/dashboards/sector-lens", { cache: "no-store" });
      if (!res.ok) throw new Error(`Fetch failed: ${res.status}`);
      return res.json();
    },
    refetchOnWindowFocus: true,
    staleTime: 60_000,
  });

  const focused = data?.sectors.find((s) => s.sector === selectedSector) ?? data?.sectors[0];

  return (
    <div className="px-10 py-6 h-full flex flex-col bg-[#FAFAFC] min-h-screen">
      <nav className="flex items-center gap-1 text-[12px] text-slate-500 mb-3">
        <Link href="/markets" className="hover:text-slate-900 inline-flex items-center gap-1">
          <ArrowLeft className="h-3 w-3" />
          <BrandedText>Markets</BrandedText>
        </Link>
        <ChevronRight className="h-3 w-3" />
        <span className="text-slate-900 font-medium">Equity</span>
      </nav>

      <div className="flex items-start justify-between mb-6 gap-4">
        <div>
          <h1 className="text-[28px] font-semibold tracking-tight text-slate-900">
            Sector &amp; Style Lens
          </h1>
          <p className="mt-1 text-[12px] text-slate-500">live SQL · equity_universe_enriched</p>
          <p className="mt-2 text-[13px] text-slate-600 max-w-3xl">
            S&amp;P 500 sectors as a heatmap. Toggle between return windows and factor exposures.
            Click any sector to see its top and bottom YTD names with full factor decomposition.
          </p>
        </div>
        <div className="shrink-0">
          <WhyDatabricks sectionId="markets-equity" />
        </div>
      </div>

      {/* KPI strip */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-3 mb-5">
        <KpiCard label="Companies" value={data ? `${data.totals.count}` : "—"} sub="across 11 sectors" loading={isLoading} />
        <KpiCard label="Total mkt cap" value={data ? `$${(data.totals.mktCapB / 1000).toFixed(1)}T` : "—"} sub="USD billions" loading={isLoading} />
        <KpiCard
          label="Best YTD sector"
          value={data?.sectors[0]?.sector ?? "—"}
          delta={data ? `+${data.sectors[0]?.retYtd.toFixed(1)}%` : undefined}
          deltaTone="up"
          loading={isLoading}
        />
        <KpiCard
          label="Worst YTD sector"
          value={data?.sectors[data.sectors.length - 1]?.sector ?? "—"}
          delta={data ? `${data.sectors[data.sectors.length - 1]?.retYtd.toFixed(1)}%` : undefined}
          deltaTone="down"
          loading={isLoading}
        />
      </div>

      {/* View toggle */}
      <div className="bg-white border border-slate-200 rounded-md p-1 mb-5 inline-flex flex-wrap gap-1">
        <button
          onClick={() => setView("returns")}
          className={`px-3 py-1.5 rounded text-[12.5px] font-medium transition-all ${
            view === "returns"
              ? "bg-[color:var(--brand-topbar)] text-white shadow-sm"
              : "text-slate-600 hover:text-slate-900 hover:bg-slate-50"
          }`}
        >
          Returns heatmap
        </button>
        <button
          onClick={() => setView("factors")}
          className={`px-3 py-1.5 rounded text-[12.5px] font-medium transition-all ${
            view === "factors"
              ? "bg-[color:var(--brand-topbar)] text-white shadow-sm"
              : "text-slate-600 hover:text-slate-900 hover:bg-slate-50"
          }`}
        >
          Factor exposure
        </button>
        <div className="px-3 py-1.5 text-[11.5px] text-slate-500 italic flex items-center">
          {view === "returns"
            ? "Average sector return across windows · green = positive, red = negative"
            : "Average factor exposure per sector · blue = high, white = average"}
        </div>
      </div>

      {/* Heatmap + detail rail */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-5 mb-5">
        <div className="lg:col-span-2">
          <SectionCard title="Heatmap" subtitle={view === "returns" ? "Sectors × return windows" : "Sectors × factor exposure"}>
            {data ? (
              <Heatmap
                sectors={data.sectors}
                view={view}
                selected={focused?.sector ?? null}
                onSelect={(s) => setSelectedSector(s)}
              />
            ) : (
              <HeatmapSkeleton />
            )}
          </SectionCard>
        </div>
        <div>
          <SectionCard title="Detail" subtitle={focused?.sector ?? "select a sector"}>
            {focused && data ? (
              <SectorDetail
                sector={focused}
                top={data.topByYtd[focused.sector] ?? []}
                bottom={data.bottomByYtd[focused.sector] ?? []}
              />
            ) : (
              <RailSkeleton />
            )}
          </SectionCard>
        </div>
      </div>

      {/* Lower row: sector league + sub-industry attribution */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        <SectionCard title="Sector league" subtitle="YTD return">
          {data ? (
            <SectorBarChart sectors={data.sectors} onSelect={setSelectedSector} selected={focused?.sector ?? null} />
          ) : (
            <ChartSkeleton />
          )}
        </SectionCard>
        <SectionCard title="Sector breadth" subtitle="Quality vs Momentum">
          {data ? <FactorScatter sectors={data.sectors} selected={focused?.sector ?? null} onSelect={setSelectedSector} /> : <ChartSkeleton />}
        </SectionCard>
      </div>

      {/* Cross-sector movers — top + bottom YTD across the whole universe,
          not sliced by sector. Gives the page a real bottom and surfaces
          the names that matter outside any one sector's frame. */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5 mt-5">
        <SectionCard title="Top movers" subtitle="YTD return · all sectors">
          {data ? (
            <NameList rows={flattenMovers(data, "top", 10)} tone="up" />
          ) : (
            <ChartSkeleton />
          )}
        </SectionCard>
        <SectionCard title="Bottom movers" subtitle="YTD return · all sectors">
          {data ? (
            <NameList rows={flattenMovers(data, "bottom", 10)} tone="down" />
          ) : (
            <ChartSkeleton />
          )}
        </SectionCard>
      </div>

      {/* Genie CTA — closing strip that ties the page back to the Genie
          surface. Same data, no curation. */}
      <Link
        href="/genie"
        className="mt-5 mb-6 block rounded-md border border-slate-200 bg-white hover:border-[color:var(--brand-topbar)] hover:bg-blue-50/40 transition-colors"
      >
        <div className="px-4 py-3 flex items-center gap-3">
          <div className="h-8 w-8 rounded-full bg-blue-50 flex items-center justify-center shrink-0">
            <Sparkles className="h-4 w-4 text-[color:var(--brand-topbar)]" />
          </div>
          <div className="flex-1 min-w-0">
            <div className="text-[13px] font-semibold text-slate-900">
              Want to ask freeform? Open the Equity Genie space
            </div>
            <div className="text-[12px] text-slate-600 truncate">
              Same data, no curation — Genie writes the SQL, runs it, renders the chart, remembers the prior question.
            </div>
          </div>
          <ChevronRight className="h-4 w-4 text-slate-400 shrink-0" />
        </div>
      </Link>

      {error && (
        <div className="mt-5 p-3 bg-rose-50 border border-rose-200 rounded text-[12px] text-rose-700">
          {(error as Error).message}
        </div>
      )}
    </div>
  );
}

/** Flatten topByYtd / bottomByYtd across all sectors and pick the top N
 *  names overall. Each sector's list is already sorted; we just merge,
 *  de-duplicate by ticker, and resort. */
function flattenMovers(data: Payload, mode: "top" | "bottom", n: number): Holding[] {
  const source = mode === "top" ? data.topByYtd : data.bottomByYtd;
  const seen = new Set<string>();
  const rows: Holding[] = [];
  for (const list of Object.values(source)) {
    for (const r of list) {
      if (seen.has(r.ticker)) continue;
      seen.add(r.ticker);
      rows.push(r);
    }
  }
  rows.sort((a, b) => (mode === "top" ? b.retYtd - a.retYtd : a.retYtd - b.retYtd));
  return rows.slice(0, n);
}

// ---- Heatmap -----------------------------------------------------------

function Heatmap({
  sectors,
  view,
  selected,
  onSelect,
}: {
  sectors: SectorAgg[];
  view: "returns" | "factors";
  selected: string | null;
  onSelect: (s: string) => void;
}) {
  const cols = view === "returns" ? RETURN_METRICS : FACTORS;

  // Color scale: returns use a muted diverging palette (rose-800 ↔ cream ↔ emerald-800).
  // Tailwind's 500-level greens/reds read too "trading-desk bright" in a dense
  // heatmap — drop to 800-level deeps + warm cream mid for a Bloomberg-style feel.
  function returnColor(v: number) {
    const clamped = Math.max(-10, Math.min(10, v));
    const t = (clamped + 10) / 20; // 0..1
    // Mid color (cream-white).
    const mr = 250, mg = 249, mb = 245;
    if (t < 0.5) {
      // deep rose → cream
      const r = 159, g = 18, b = 57; // rose-800 #9f1239
      const m = t * 2;
      return `rgb(${Math.round(r + (mr - r) * m)}, ${Math.round(g + (mg - g) * m)}, ${Math.round(b + (mb - b) * m)})`;
    }
    // cream → deep emerald
    const r = 6, g = 95, b = 70; // emerald-800 #065f46
    const m = (t - 0.5) * 2;
    return `rgb(${Math.round(mr + (r - mr) * m)}, ${Math.round(mg + (g - mg) * m)}, ${Math.round(mb + (b - mb) * m)})`;
  }
  function factorColor(v: number) {
    // 0..1 → cream → deep navy (blue-900). Sequential, single-hue.
    const t = Math.max(0, Math.min(1, v));
    const mr = 250, mg = 249, mb = 245;
    const r = 30, g = 58, b = 138; // blue-900 #1e3a8a
    return `rgb(${Math.round(mr + (r - mr) * t)}, ${Math.round(mg + (g - mg) * t)}, ${Math.round(mb + (b - mb) * t)})`;
  }

  return (
    <div className="overflow-x-auto">
      <table className="w-full border-separate border-spacing-[2px]">
        <thead>
          <tr>
            <th className="text-left text-[11px] font-semibold uppercase tracking-wide text-slate-500 px-2 py-1">
              Sector
            </th>
            {cols.map((c) => (
              <th
                key={c.label}
                className="text-center text-[11px] font-semibold uppercase tracking-wide text-slate-500 px-2 py-1"
              >
                {c.label}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {sectors.map((s) => {
            const isSelected = s.sector === selected;
            return (
              <tr
                key={s.sector}
                onClick={() => onSelect(s.sector)}
                className="cursor-pointer transition-all"
              >
                <td
                  className={`pl-3 py-2 text-[12.5px] whitespace-nowrap rounded-l ${
                    isSelected
                      ? "bg-[color:var(--brand-topbar)] text-white font-semibold"
                      : "bg-slate-50 text-slate-700 hover:bg-slate-100"
                  }`}
                >
                  {s.sector}
                </td>
                {cols.map((c, ci) => {
                  const raw = (s as unknown as Record<string, number>)[c.key as string] ?? 0;
                  const isReturn = view === "returns";
                  const color = isReturn ? returnColor(raw) : factorColor(raw);
                  const label = isReturn
                    ? `${raw >= 0 ? "+" : ""}${raw.toFixed(1)}%`
                    : raw.toFixed(2);
                  // Threshold for switching to white text — drops earlier since the deeper palette eats contrast faster.
                  const textColor = Math.abs(raw) > (isReturn ? 3 : 0.55) ? "text-white" : "text-slate-800";
                  return (
                    <td
                      key={c.label}
                      className={`text-center px-2 py-2 font-mono text-[12px] ${textColor} ${
                        ci === cols.length - 1 ? "rounded-r" : ""
                      }`}
                      style={{ background: color, minWidth: 80 }}
                    >
                      {label}
                    </td>
                  );
                })}
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

// ---- Detail rail -------------------------------------------------------

function SectorDetail({
  sector,
  top,
  bottom,
}: {
  sector: SectorAgg;
  top: Holding[];
  bottom: Holding[];
}) {
  return (
    <div className="space-y-4">
      <div>
        <div className="text-[10.5px] font-semibold uppercase tracking-wide text-slate-500">{sector.count} companies</div>
        <div className="mt-0.5 text-[18px] font-semibold text-slate-900 leading-tight">{sector.sector}</div>
        <div className="mt-1 text-[12px] text-slate-500 font-mono">
          ${(sector.mktCapB / 1000).toFixed(1)}T market cap · YTD {sector.retYtd >= 0 ? "+" : ""}{sector.retYtd.toFixed(1)}%
        </div>
      </div>

      <div className="grid grid-cols-2 gap-3">
        <FactorBar label="Quality" value={sector.quality} />
        <FactorBar label="Momentum" value={sector.momentum} />
        <FactorBar label="Value" value={sector.value} />
        <FactorBar label="Low Vol" value={sector.lowVol} />
      </div>

      <div className="pt-3 border-t border-slate-100">
        <div className="text-[10.5px] font-semibold uppercase tracking-wide text-slate-500 mb-2">Top 5 YTD</div>
        <NameList rows={top} tone="up" />
      </div>
      <div className="pt-3 border-t border-slate-100">
        <div className="text-[10.5px] font-semibold uppercase tracking-wide text-slate-500 mb-2">Bottom 5 YTD</div>
        <NameList rows={bottom} tone="down" />
      </div>
    </div>
  );
}

function FactorBar({ label, value }: { label: string; value: number }) {
  const pct = Math.max(0, Math.min(1, value));
  return (
    <div>
      <div className="flex justify-between text-[11px] mb-1">
        <span className="text-slate-700 font-medium">{label}</span>
        <span className="font-mono text-slate-500">{value.toFixed(2)}</span>
      </div>
      <div className="h-1.5 bg-slate-100 rounded">
        <div className="h-full bg-[color:var(--brand-topbar)] rounded" style={{ width: `${pct * 100}%` }} />
      </div>
    </div>
  );
}

function NameList({ rows, tone }: { rows: Holding[]; tone: "up" | "down" }) {
  if (rows.length === 0) return <div className="text-[12px] text-slate-400">—</div>;
  return (
    <div className="space-y-1.5">
      {rows.map((r) => (
        <div key={r.ticker} className="flex items-center gap-2 text-[12px]">
          <Link
            href={`/companies/${r.ticker}`}
            className="font-mono font-semibold text-slate-900 w-12 hover:text-[color:var(--brand-topbar)] hover:underline"
            title={`Open ${r.ticker} company page`}
          >
            {r.ticker}
          </Link>
          <span className="flex-1 text-slate-600 truncate" title={r.name}>{r.name}</span>
          <span className={`font-mono ${tone === "up" ? "text-emerald-700" : "text-rose-700"}`}>
            {r.retYtd >= 0 ? "+" : ""}{r.retYtd.toFixed(1)}%
          </span>
          {tone === "up" ? (
            <TrendingUp className="h-3 w-3 text-emerald-600" />
          ) : (
            <TrendingDown className="h-3 w-3 text-rose-600" />
          )}
        </div>
      ))}
    </div>
  );
}

// ---- Sector bar chart --------------------------------------------------

function SectorBarChart({
  sectors,
  selected,
  onSelect,
}: {
  sectors: SectorAgg[];
  selected: string | null;
  onSelect: (s: string) => void;
}) {
  const max = Math.max(...sectors.map((s) => Math.abs(s.retYtd)), 5);
  return (
    <div className="space-y-1.5">
      {sectors.map((s) => {
        const isSelected = s.sector === selected;
        const isNeg = s.retYtd < 0;
        const width = (Math.abs(s.retYtd) / max) * 50;
        return (
          <div
            key={s.sector}
            onClick={() => onSelect(s.sector)}
            className="flex items-center gap-3 cursor-pointer hover:opacity-90"
          >
            <span className={`w-36 text-[12px] text-right truncate ${isSelected ? "font-semibold text-slate-900" : "text-slate-600"}`}>
              {s.sector}
            </span>
            <div className="flex-1 relative h-4 bg-slate-50 rounded">
              <div className="absolute top-0 bottom-0 w-[1px] bg-slate-300" style={{ left: "50%" }} />
              <div
                className={`absolute top-0 bottom-0 ${isNeg ? "bg-rose-700" : "bg-emerald-700"} rounded`}
                style={{ width: `${width}%`, left: isNeg ? `${50 - width}%` : "50%" }}
              />
            </div>
            <span
              className={`w-16 text-right text-[12px] font-mono ${
                isNeg ? "text-rose-700" : "text-emerald-700"
              } ${isSelected ? "font-semibold" : ""}`}
            >
              {s.retYtd >= 0 ? "+" : ""}{s.retYtd.toFixed(1)}%
            </span>
          </div>
        );
      })}
    </div>
  );
}

// ---- Factor scatter ----------------------------------------------------

function FactorScatter({
  sectors,
  selected,
  onSelect,
}: {
  sectors: SectorAgg[];
  selected: string | null;
  onSelect: (s: string) => void;
}) {
  const W = 460, H = 220;
  const padL = 36, padR = 12, padT = 12, padB = 28;
  const innerW = W - padL - padR;
  const innerH = H - padT - padB;
  const x = (q: number) => padL + q * innerW;
  const y = (m: number) => padT + (1 - m) * innerH;

  return (
    <svg width="100%" viewBox={`0 0 ${W} ${H}`}>
      <line x1={padL} x2={padL + innerW} y1={padT + innerH} y2={padT + innerH} stroke="#cbd5e1" />
      <line x1={padL} x2={padL} y1={padT} y2={padT + innerH} stroke="#cbd5e1" />
      <text x={padL + innerW / 2} y={H - 4} textAnchor="middle" fontSize="10" fill="#64748b">
        Quality →
      </text>
      <text
        x={10}
        y={padT + innerH / 2}
        textAnchor="middle"
        fontSize="10"
        fill="#64748b"
        transform={`rotate(-90 10 ${padT + innerH / 2})`}
      >
        Momentum →
      </text>
      {sectors.map((s) => {
        const isSelected = s.sector === selected;
        const r = Math.max(6, Math.min(22, Math.sqrt(s.mktCapB) * 0.7));
        return (
          <g key={s.sector} onClick={() => onSelect(s.sector)} className="cursor-pointer">
            <circle
              cx={x(s.quality)}
              cy={y(s.momentum)}
              r={r}
              fill={s.retYtd >= 0 ? "#065f4630" : "#9f123930"}
              stroke={isSelected ? "var(--brand-topbar)" : s.retYtd >= 0 ? "#065f46" : "#9f1239"}
              strokeWidth={isSelected ? 2.5 : 1}
            />
            <text
              x={x(s.quality)}
              y={y(s.momentum) - r - 3}
              textAnchor="middle"
              fontSize="9"
              fill={isSelected ? "var(--brand-topbar)" : "#475569"}
              fontWeight={isSelected ? 600 : 400}
            >
              {s.sector.length > 14 ? s.sector.slice(0, 12) + "…" : s.sector}
            </text>
          </g>
        );
      })}
    </svg>
  );
}

// ---- Shared shells -----------------------------------------------------

function SectionCard({
  title,
  subtitle,
  children,
}: {
  title: string;
  subtitle?: string;
  children: React.ReactNode;
}) {
  return (
    <section className="bg-white border border-slate-200 rounded-md h-full flex flex-col">
      <header className="px-5 py-3 border-b border-slate-100 flex items-baseline justify-between">
        <h2 className="text-[14px] font-semibold text-slate-900">{title}</h2>
        {subtitle && <span className="text-[11px] text-slate-500">{subtitle}</span>}
      </header>
      <div className="p-5 flex-1">{children}</div>
    </section>
  );
}

function KpiCard({
  label,
  value,
  delta,
  deltaTone,
  sub,
  loading,
}: {
  label: string;
  value: string;
  delta?: string;
  deltaTone?: "up" | "down";
  sub?: string;
  loading?: boolean;
}) {
  const toneClass =
    deltaTone === "up"
      ? "text-emerald-700 bg-emerald-50"
      : deltaTone === "down"
        ? "text-rose-700 bg-rose-50"
        : "text-slate-600 bg-slate-100";
  return (
    <div className="bg-white border border-slate-200 rounded-md p-4 overflow-hidden">
      <div className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">{label}</div>
      <div className="mt-1.5 flex items-end gap-2 flex-wrap min-w-0">
        <div className="text-[20px] font-semibold text-slate-900 leading-none truncate max-w-full">
          {loading ? <span className="inline-block bg-slate-100 h-6 w-24 rounded animate-pulse" /> : value}
        </div>
        {delta && !loading && (
          <span className={`text-[11px] font-medium px-1.5 py-0.5 rounded whitespace-nowrap ${toneClass}`}>
            {delta}
          </span>
        )}
      </div>
      {sub && <div className="mt-1 text-[12px] text-slate-500">{sub}</div>}
    </div>
  );
}

function HeatmapSkeleton() { return <div className="h-[280px] bg-slate-50 rounded animate-pulse" />; }
function RailSkeleton() { return <div className="space-y-3"><div className="h-16 bg-slate-50 rounded animate-pulse" /><div className="h-32 bg-slate-50 rounded animate-pulse" /></div>; }
function ChartSkeleton() { return <div className="h-[220px] bg-slate-50 rounded animate-pulse" />; }
