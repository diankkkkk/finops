"use client";

import { useMemo, useState } from "react";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import {
  ArrowLeft,
  ChevronRight,
  TrendingUp,
  TrendingDown,
  AlertTriangle,
  CircleDot,
} from "lucide-react";
import { BrandedText } from "@/components/helix/branded-text";
import { MiniSparkline } from "@/components/helix/module-page";
import { WhyDatabricks } from "@/components/helix/why-databricks";

// ---- Data model (mirrors API payload) -----------------------------------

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
type Payload = {
  kpis: {
    ust10y: { value: number; delta30dBp: number | null };
    ig: { value: number; delta30dBp: number | null };
    hy: { value: number; delta30dBp: number | null };
    curve2s10s: { value: number; delta30dBp: number | null };
  };
  yieldCurve: { today: CurveSnapshot[]; m1: CurveSnapshot[]; y1: CurveSnapshot[]; asOf: string };
  percentiles: { ust10y: PercentileBox; ig: PercentileBox; hy: PercentileBox; curve2s10s: PercentileBox };
  watchlist: WatchlistRow[];
  asOf: string;
};

// ---- Stress scenarios ---------------------------------------------------

type ScenarioId = "base" | "parallel100" | "shock2022" | "blowout2008";

type Scenario = {
  id: ScenarioId;
  label: string;
  blurb: string;
  // Parallel rate move applied to the curve, in bp (positive = yields up).
  rateBp: number;
  // OAS multiplier vs current (1.0 = no change, 2.5 = widens 150%).
  oasMult: { ig: number; hy: number };
};

const SCENARIOS: Scenario[] = [
  { id: "base", label: "Base",
    blurb: "Current curve, current spreads.",
    rateBp: 0, oasMult: { ig: 1.0, hy: 1.0 } },
  { id: "parallel100", label: "+100bp parallel",
    blurb: "All tenors shift up 100bp. Spreads held flat.",
    rateBp: 100, oasMult: { ig: 1.0, hy: 1.0 } },
  { id: "shock2022", label: "2022 rate shock",
    blurb: "Front-end +275bp, long-end +200bp. Spreads widen 30/50%.",
    rateBp: 250, oasMult: { ig: 1.3, hy: 1.5 } },
  { id: "blowout2008", label: "2008 spread blowout",
    blurb: "Rates fall 150bp, IG +400bp, HY +1200bp (flight to quality).",
    rateBp: -150, oasMult: { ig: 4.0, hy: 4.0 } },
];

// Stressed return = -duration * dY (in %) — first-order approximation.
// Convexity ignored on purpose; this is a workspace approximation, not a P&L model.
function stressReturnPct(row: WatchlistRow, s: Scenario): number {
  const rateMove = s.rateBp / 100; // bp → %
  const baseImpact = -row.duration * rateMove;
  // Spread impact: only for credit-heavy ETFs. Multiplier shifts return further.
  const isCredit =
    row.assetClass.includes("Corporate") ||
    row.assetClass.includes("High Yield") ||
    row.assetClass.includes("Preferred") ||
    row.assetClass.includes("Emerging");
  const isHY = row.assetClass.includes("High Yield") || row.assetClass.includes("Preferred");
  if (isCredit) {
    const mult = isHY ? s.oasMult.hy : s.oasMult.ig;
    // Approximate: each 1.0x of OAS multiplier increase costs duration * (avg OAS / 100)%.
    // Use 150bp IG / 400bp HY as base levels.
    const baseOas = isHY ? 4.0 : 1.5;
    const oasMove = baseOas * (mult - 1);
    return baseImpact - row.duration * oasMove;
  }
  return baseImpact;
}

// ---- Page ---------------------------------------------------------------

export default function FixedIncomeMarketPulse() {
  const [scenarioId, setScenarioId] = useState<ScenarioId>("base");
  const [selectedTicker, setSelectedTicker] = useState<string | null>(null);

  const { data, isLoading, error } = useQuery<Payload>({
    queryKey: ["desks", "fixed-income-market-pulse"],
    queryFn: async () => {
      const res = await fetch("/api/dashboards/fixed-income", { cache: "no-store" });
      if (!res.ok) throw new Error(`Fetch failed: ${res.status}`);
      return res.json();
    },
    refetchOnWindowFocus: true,
    staleTime: 60_000,
  });

  const scenario = SCENARIOS.find((s) => s.id === scenarioId) ?? SCENARIOS[0];
  const selected = data?.watchlist.find((w) => w.ticker === selectedTicker) ?? data?.watchlist[0];

  return (
    <div className="px-10 py-6 h-full flex flex-col bg-[#FAFAFC] min-h-screen">
      {/* Breadcrumb */}
      <nav className="flex items-center gap-1 text-[12px] text-slate-500 mb-3">
        <Link href="/markets" className="hover:text-slate-900 inline-flex items-center gap-1">
          <ArrowLeft className="h-3 w-3" />
          <BrandedText>Markets</BrandedText>
        </Link>
        <ChevronRight className="h-3 w-3" />
        <span className="text-slate-900 font-medium">Fixed Income</span>
      </nav>

      {/* Header */}
      <div className="flex items-start justify-between mb-6 gap-4">
        <div>
          <h1 className="text-[28px] font-semibold tracking-tight text-slate-900">
            Fixed Income Market Pulse
          </h1>
          <p className="mt-1 text-[12px] text-slate-500">
            as of {data?.asOf ?? "—"} · live SQL
          </p>
          <p className="mt-2 text-[13px] text-slate-600 max-w-3xl">
            Curve, spreads, and a watchlist of bond ETFs — stressed under four scenarios.
            Click any ETF to see how it moves; click a scenario to reframe the whole desk.
          </p>
        </div>
        <div className="shrink-0">
          <WhyDatabricks sectionId="markets-fixed-income" />
        </div>
      </div>

      {/* KPI strip */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-3 mb-5">
        <KpiCard
          label="UST 10Y"
          value={data ? `${data.kpis.ust10y.value.toFixed(2)}%` : "—"}
          delta={data?.kpis.ust10y.delta30dBp}
          deltaUnit="bp"
          deltaInverted={false}
          sub="30d Δ"
          loading={isLoading}
        />
        <KpiCard
          label="IG OAS"
          value={data ? `${Math.round(data.kpis.ig.value)}bp` : "—"}
          delta={data?.kpis.ig.delta30dBp}
          deltaUnit="bp"
          deltaInverted
          sub="30d Δ"
          loading={isLoading}
        />
        <KpiCard
          label="HY OAS"
          value={data ? `${Math.round(data.kpis.hy.value)}bp` : "—"}
          delta={data?.kpis.hy.delta30dBp}
          deltaUnit="bp"
          deltaInverted
          sub="30d Δ"
          loading={isLoading}
        />
        <KpiCard
          label="2s10s curve"
          value={data ? `${data.kpis.curve2s10s.value > 0 ? "+" : ""}${Math.round(data.kpis.curve2s10s.value)}bp` : "—"}
          delta={data?.kpis.curve2s10s.delta30dBp}
          deltaUnit="bp"
          deltaInverted={false}
          sub="30d Δ"
          loading={isLoading}
        />
      </div>

      {/* Scenario tabs */}
      <div className="bg-white border border-slate-200 rounded-md p-1 mb-5 inline-flex flex-wrap gap-1">
        {SCENARIOS.map((s) => (
          <button
            key={s.id}
            onClick={() => setScenarioId(s.id)}
            className={`px-3 py-1.5 rounded text-[12.5px] font-medium transition-all ${
              s.id === scenarioId
                ? "bg-[color:var(--brand-topbar)] text-white shadow-sm"
                : "text-slate-600 hover:text-slate-900 hover:bg-slate-50"
            }`}
          >
            {s.label}
          </button>
        ))}
        <div className="px-3 py-1.5 text-[11.5px] text-slate-500 italic flex items-center">
          {scenario.blurb}
        </div>
      </div>

      {/* Top row: yield curve + percentile gauges */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-5 mb-5">
        <div className="lg:col-span-2">
          <SectionCard title="US Treasury yield curve" subtitle={`Today vs 30d / 1y prior · ${data?.yieldCurve.asOf ?? ""}`}>
            {data ? <YieldCurveChart data={data.yieldCurve} /> : <ChartSkeleton />}
          </SectionCard>
        </div>
        <div>
          <SectionCard title="5y percentile" subtitle="Today vs 5y range">
            {data ? (
              <div className="space-y-4">
                <PctGauge label="UST 10Y" box={data.percentiles.ust10y} unit="%" decimals={2} />
                <PctGauge label="IG OAS" box={data.percentiles.ig} unit="%" decimals={2} richHigh={false} />
                <PctGauge label="HY OAS" box={data.percentiles.hy} unit="%" decimals={2} richHigh={false} />
                <PctGauge label="2s10s" box={data.percentiles.curve2s10s} unit="%" decimals={2} />
              </div>
            ) : (
              <div className="space-y-4">
                <GaugeSkeleton />
                <GaugeSkeleton />
                <GaugeSkeleton />
                <GaugeSkeleton />
              </div>
            )}
          </SectionCard>
        </div>
      </div>

      {/* Watchlist master/detail */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-5 mb-5">
        <div className="lg:col-span-2">
          <SectionCard
            title="Bond ETF watchlist"
            subtitle={`Stressed P&L under "${scenario.label}" · duration × Δyield approximation`}
          >
            {data ? (
              <WatchlistTable
                rows={data.watchlist}
                scenario={scenario}
                selected={selected?.ticker ?? null}
                onSelect={setSelectedTicker}
              />
            ) : (
              <TableSkeleton />
            )}
          </SectionCard>
        </div>
        <div>
          <SectionCard title="Detail" subtitle={selected?.ticker ?? "select an ETF"}>
            {selected ? <DetailRail row={selected} scenario={scenario} /> : <RailSkeleton />}
          </SectionCard>
        </div>
      </div>

      {/* Actions inbox */}
      <SectionCard title="Next-best actions" subtitle={`Triggered by current scenario: ${scenario.label}`}>
        {data ? <ActionsInbox data={data} scenario={scenario} /> : <ActionsSkeleton />}
      </SectionCard>

      {error && (
        <div className="mt-5 p-3 bg-rose-50 border border-rose-200 rounded text-[12px] text-rose-700">
          {(error as Error).message}
        </div>
      )}
    </div>
  );
}

// ---- Sub-components -----------------------------------------------------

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
  deltaUnit,
  deltaInverted,
  sub,
  loading,
}: {
  label: string;
  value: string;
  delta: number | null | undefined;
  deltaUnit: string;
  deltaInverted: boolean;
  sub: string;
  loading?: boolean;
}) {
  const isUp = (delta ?? 0) > 0;
  const tone: "up" | "down" | "neutral" =
    delta == null || delta === 0
      ? "neutral"
      : (isUp && !deltaInverted) || (!isUp && deltaInverted)
        ? "up"
        : "down";
  const toneClass =
    tone === "up"
      ? "text-emerald-700 bg-emerald-50"
      : tone === "down"
        ? "text-rose-700 bg-rose-50"
        : "text-slate-600 bg-slate-100";
  return (
    <div className="bg-white border border-slate-200 rounded-md p-4 overflow-hidden">
      <div className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">
        {label}
      </div>
      <div className="mt-1.5 flex items-end gap-2 flex-wrap min-w-0">
        <div className="text-[28px] font-semibold text-slate-900 leading-none">
          {loading ? <span className="inline-block bg-slate-100 h-7 w-20 rounded animate-pulse" /> : value}
        </div>
        {delta != null && !loading && (
          <span className={`text-[11px] font-medium px-1.5 py-0.5 rounded whitespace-nowrap ${toneClass}`}>
            {delta > 0 ? "+" : ""}{delta}{deltaUnit}
          </span>
        )}
      </div>
      <div className="mt-1 text-[12px] text-slate-500">{sub}</div>
    </div>
  );
}

function YieldCurveChart({ data }: { data: Payload["yieldCurve"] }) {
  // Build SVG line chart. X = years (log-ish), Y = yield %.
  const W = 640;
  const H = 240;
  const padL = 40, padR = 12, padT = 12, padB = 28;
  const innerW = W - padL - padR;
  const innerH = H - padT - padB;

  const all = [...data.today, ...data.m1, ...data.y1];
  const allY = all.map((p) => p.yield_pct).filter((v) => v != null);
  const yMin = Math.min(...allY) - 0.3;
  const yMax = Math.max(...allY) + 0.3;
  const yRange = yMax - yMin || 1;

  // Use sqrt scale for years so 1M..30Y is readable.
  const xScale = (y: number) => Math.sqrt(y);
  const xMax = xScale(30);
  const x = (years: number) => padL + (xScale(years) / xMax) * innerW;
  const y = (yield_pct: number) =>
    padT + (1 - (yield_pct - yMin) / yRange) * innerH;

  function buildPath(snap: CurveSnapshot[]) {
    return snap
      .filter((p) => p.yield_pct != null)
      .map((p, i) => `${i === 0 ? "M" : "L"}${x(p.years).toFixed(1)},${y(p.yield_pct).toFixed(1)}`)
      .join(" ");
  }

  const yTicks = 4;
  const yTickVals = Array.from({ length: yTicks + 1 }, (_, i) => yMin + (yRange * i) / yTicks);

  return (
    <div>
      <svg viewBox={`0 0 ${W} ${H}`} width="100%" preserveAspectRatio="xMidYMid meet">
        {/* Grid */}
        {yTickVals.map((v, i) => (
          <g key={i}>
            <line
              x1={padL}
              x2={padL + innerW}
              y1={y(v)}
              y2={y(v)}
              stroke="#f1f5f9"
              strokeWidth={1}
            />
            <text x={padL - 6} y={y(v)} textAnchor="end" dominantBaseline="middle" fontSize="10" fill="#94a3b8" fontFamily="ui-monospace, monospace">
              {v.toFixed(1)}%
            </text>
          </g>
        ))}
        {/* X labels */}
        {data.today.map((p) => (
          <text
            key={p.tenor}
            x={x(p.years)}
            y={H - 6}
            textAnchor="middle"
            fontSize="10"
            fill="#64748b"
            fontFamily="ui-monospace, monospace"
          >
            {p.tenor}
          </text>
        ))}
        {/* 1Y ago line */}
        <path d={buildPath(data.y1)} fill="none" stroke="#cbd5e1" strokeWidth={1.5} strokeDasharray="3 3" />
        {/* 30d ago line */}
        <path d={buildPath(data.m1)} fill="none" stroke="#94a3b8" strokeWidth={1.5} />
        {/* Today */}
        <path d={buildPath(data.today)} fill="none" stroke="var(--brand-topbar)" strokeWidth={2.2} />
        {/* Today dots */}
        {data.today.map((p) => (
          <circle key={p.tenor} cx={x(p.years)} cy={y(p.yield_pct)} r={3} fill="var(--brand-topbar)" />
        ))}
      </svg>
      <div className="mt-2 flex items-center gap-4 text-[11px] text-slate-600">
        <span className="inline-flex items-center gap-1.5">
          <span className="w-3 h-[2.2px] bg-[color:var(--brand-topbar)]" />
          today
        </span>
        <span className="inline-flex items-center gap-1.5">
          <span className="w-3 h-[1.5px] bg-slate-400" />
          30d ago
        </span>
        <span className="inline-flex items-center gap-1.5">
          <span
            className="w-3 h-[1.5px]"
            style={{ background: "repeating-linear-gradient(to right, #cbd5e1 0 3px, transparent 3px 6px)" }}
          />
          1y ago
        </span>
      </div>
    </div>
  );
}

function PctGauge({
  label,
  box,
  unit,
  decimals,
  richHigh = true,
}: {
  label: string;
  box: PercentileBox;
  unit: string;
  decimals: number;
  richHigh?: boolean;
}) {
  const pct = Math.max(0, Math.min(1, box.pct5y));
  const pctLabel = `${Math.round(pct * 100)}th pct`;
  const tone =
    pct > 0.85
      ? (richHigh ? "amber" : "rose")
      : pct < 0.15
        ? (richHigh ? "rose" : "emerald")
        : "neutral";
  const barColor =
    tone === "amber"
      ? "bg-amber-500"
      : tone === "rose"
        ? "bg-rose-500"
        : tone === "emerald"
          ? "bg-emerald-500"
          : "bg-slate-400";
  return (
    <div>
      <div className="flex items-baseline justify-between mb-1">
        <span className="text-[12.5px] font-medium text-slate-700">{label}</span>
        <span className="text-[11px] text-slate-500 font-mono">{pctLabel}</span>
      </div>
      <div className="relative h-2 bg-slate-100 rounded">
        <div
          className={`absolute left-0 top-0 h-full ${barColor} rounded`}
          style={{ width: `${pct * 100}%` }}
        />
        <div
          className="absolute top-[-3px] w-[2px] h-[14px] bg-slate-900 rounded"
          style={{ left: `calc(${pct * 100}% - 1px)` }}
        />
      </div>
      <div className="mt-1 flex items-baseline justify-between text-[10.5px] text-slate-500 font-mono">
        <span>{box.min5y.toFixed(decimals)}{unit}</span>
        <span className="text-slate-900 font-semibold">{box.current.toFixed(decimals)}{unit}</span>
        <span>{box.max5y.toFixed(decimals)}{unit}</span>
      </div>
    </div>
  );
}

function WatchlistTable({
  rows,
  scenario,
  selected,
  onSelect,
}: {
  rows: WatchlistRow[];
  scenario: Scenario;
  selected: string | null;
  onSelect: (t: string) => void;
}) {
  const sorted = useMemo(() => {
    const withStress = rows.map((r) => ({ r, stress: stressReturnPct(r, scenario) }));
    withStress.sort((a, b) => a.stress - b.stress);
    return withStress;
  }, [rows, scenario]);

  return (
    <div className="overflow-x-auto">
      <table className="w-full text-[12.5px]">
        <thead>
          <tr className="text-left text-[10.5px] font-semibold uppercase tracking-wide text-slate-500 border-b border-slate-200">
            <th className="py-2 pr-3">Ticker</th>
            <th className="py-2 pr-3">Asset class</th>
            <th className="py-2 pr-3 text-right">Dur</th>
            <th className="py-2 pr-3 text-right">Price</th>
            <th className="py-2 pr-3 text-right">1d</th>
            <th className="py-2 pr-3 text-right">30d</th>
            <th className="py-2 pr-3 text-right">1y</th>
            <th className="py-2 pr-3">60d</th>
            <th className="py-2 pr-3 text-right">Stress P&L</th>
          </tr>
        </thead>
        <tbody>
          {sorted.map(({ r, stress }) => {
            const selectedRow = r.ticker === selected;
            return (
              <tr
                key={r.ticker}
                onClick={() => onSelect(r.ticker)}
                className={`border-b border-slate-100 cursor-pointer transition-colors ${
                  selectedRow ? "bg-[color:var(--brand-topbar)]/5" : "hover:bg-slate-50"
                }`}
              >
                <td className="py-2 pr-3 font-mono font-semibold text-slate-900">{r.ticker}</td>
                <td className="py-2 pr-3 text-slate-600 truncate max-w-[180px]">{r.assetClass}</td>
                <td className="py-2 pr-3 text-right font-mono text-slate-700">{r.duration.toFixed(1)}</td>
                <td className="py-2 pr-3 text-right font-mono text-slate-900">{r.price.toFixed(2)}</td>
                <ReturnCell value={r.ret1d} />
                <ReturnCell value={r.ret30d} />
                <ReturnCell value={r.ret252d} />
                <td className="py-2 pr-3">
                  <MiniSparkline
                    points={r.hist60.length > 0 ? r.hist60 : [0, 0]}
                    tone={r.ret30d != null && r.ret30d > 0 ? "up" : "down"}
                  />
                </td>
                <td className="py-2 pr-3">
                  <StressBar pct={stress} />
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

function ReturnCell({ value }: { value: number | null }) {
  if (value == null) {
    return <td className="py-2 pr-3 text-right text-slate-400 font-mono">—</td>;
  }
  const tone = value >= 0 ? "text-emerald-700" : "text-rose-700";
  return (
    <td className={`py-2 pr-3 text-right font-mono ${tone}`}>
      {value >= 0 ? "+" : ""}{value.toFixed(2)}%
    </td>
  );
}

function StressBar({ pct }: { pct: number }) {
  // pct is the % return under stress; show a horizontal bar -10% .. +10% with center 0.
  const clamped = Math.max(-10, Math.min(10, pct));
  const isNeg = clamped < 0;
  const widthPct = Math.abs(clamped) * 4; // 10% → 40px-equivalent
  const label = `${clamped >= 0 ? "+" : ""}${clamped.toFixed(1)}%`;
  return (
    <div className="flex items-center gap-2 min-w-[140px]">
      <div className="relative flex-1 h-3 bg-slate-100 rounded">
        <div className="absolute top-0 bottom-0 w-[1px] bg-slate-400" style={{ left: "50%" }} />
        <div
          className={`absolute top-0 bottom-0 ${isNeg ? "bg-rose-500" : "bg-emerald-500"} rounded`}
          style={{
            width: `${widthPct}%`,
            left: isNeg ? `${50 - widthPct}%` : "50%",
          }}
        />
      </div>
      <span
        className={`font-mono text-[11px] w-12 text-right ${
          isNeg ? "text-rose-700" : "text-emerald-700"
        }`}
      >
        {label}
      </span>
    </div>
  );
}

function DetailRail({ row, scenario }: { row: WatchlistRow; scenario: Scenario }) {
  const stress = stressReturnPct(row, scenario);
  return (
    <div className="space-y-4">
      <div>
        <div className="text-[11px] text-slate-500 mb-0.5 uppercase tracking-wide font-semibold">{row.assetClass}</div>
        <div className="text-[18px] font-semibold text-slate-900 leading-tight">
          {row.ticker} <span className="text-[14px] text-slate-500 font-normal">· {row.name}</span>
        </div>
      </div>

      <div className="grid grid-cols-2 gap-3">
        <Stat label="Last price" value={row.price.toFixed(2)} />
        <Stat label="Duration" value={`${row.duration.toFixed(1)} yr`} />
        <Stat label="1d" value={fmtRet(row.ret1d)} tone={ret(row.ret1d)} />
        <Stat label="30d" value={fmtRet(row.ret30d)} tone={ret(row.ret30d)} />
        <Stat label="252d" value={fmtRet(row.ret252d)} tone={ret(row.ret252d)} />
        <Stat label="60d vol" value={fmtVol(row.hist60)} />
      </div>

      <div className="pt-3 border-t border-slate-100">
        <div className="text-[10.5px] font-semibold uppercase tracking-wide text-slate-500 mb-2">Stress P&amp;L</div>
        <div className="space-y-1.5">
          {SCENARIOS.map((s) => {
            const v = stressReturnPct(row, s);
            const isActive = s.id === scenario.id;
            return (
              <div key={s.id} className="flex items-center gap-2 text-[12px]">
                <span className={`w-32 ${isActive ? "font-semibold text-slate-900" : "text-slate-600"}`}>
                  {s.label}
                </span>
                <div className="flex-1">
                  <StressBar pct={v} />
                </div>
              </div>
            );
          })}
        </div>
      </div>

    </div>
  );
}

function Stat({
  label,
  value,
  tone,
}: {
  label: string;
  value: string;
  tone?: "up" | "down" | null;
}) {
  const toneClass =
    tone === "up"
      ? "text-emerald-700"
      : tone === "down"
        ? "text-rose-700"
        : "text-slate-900";
  return (
    <div>
      <div className="text-[10.5px] uppercase tracking-wide font-semibold text-slate-500">{label}</div>
      <div className={`text-[15px] font-mono font-semibold ${toneClass}`}>{value}</div>
    </div>
  );
}

function fmtRet(v: number | null): string {
  if (v == null) return "—";
  return `${v >= 0 ? "+" : ""}${v.toFixed(2)}%`;
}
function ret(v: number | null): "up" | "down" | null {
  if (v == null) return null;
  return v >= 0 ? "up" : "down";
}
function fmtVol(prices: number[]): string {
  if (prices.length < 2) return "—";
  const rets: number[] = [];
  for (let i = 1; i < prices.length; i++) {
    rets.push(Math.log(prices[i] / prices[i - 1]));
  }
  const mean = rets.reduce((a, b) => a + b, 0) / rets.length;
  const variance = rets.reduce((a, b) => a + (b - mean) ** 2, 0) / rets.length;
  const annualVol = Math.sqrt(variance) * Math.sqrt(252) * 100;
  return `${annualVol.toFixed(1)}%`;
}

function ActionsInbox({ data, scenario }: { data: Payload; scenario: Scenario }) {
  // Generate scenario-aware actions from the data.
  const actions = useMemo(() => {
    const items: { severity: "high" | "med" | "low"; title: string; detail: string; cta: string }[] = [];

    // Always: percentile-based alerts.
    if (data.percentiles.hy.pct5y > 0.85) {
      items.push({
        severity: "med",
        title: `HY OAS sits at ${Math.round(data.percentiles.hy.pct5y * 100)}th pct of 5y range`,
        detail: `Current ${(data.percentiles.hy.current * 100).toFixed(0)}bp vs 5y max ${(data.percentiles.hy.max5y * 100).toFixed(0)}bp. Consider trimming JNK / HYG exposure if breaching policy.`,
        cta: "Open HY policy memo",
      });
    }
    if (data.percentiles.hy.pct5y < 0.15) {
      items.push({
        severity: "med",
        title: `HY OAS sits at ${Math.round(data.percentiles.hy.pct5y * 100)}th pct — historically rich`,
        detail: `Spreads compressed. Tail risk under-priced; review credit hedges.`,
        cta: "Open HY policy memo",
      });
    }
    if (Math.abs(data.kpis.curve2s10s.value) < 10) {
      items.push({
        severity: "low",
        title: `2s10s sits at ${Math.round(data.kpis.curve2s10s.value)}bp — flat range`,
        detail: `Carry trades have minimal slope. Consider moving along curve or into credit.`,
        cta: "Open curve note",
      });
    }

    // Scenario-specific: worst-hit watchlist names.
    const stressed = data.watchlist
      .map((w) => ({ w, s: stressReturnPct(w, scenario) }))
      .sort((a, b) => a.s - b.s)
      .slice(0, 3);
    for (const { w, s } of stressed) {
      if (s < -3) {
        items.push({
          severity: s < -8 ? "high" : "med",
          title: `${w.ticker} drops ${s.toFixed(1)}% under "${scenario.label}"`,
          detail: `${w.name}. Duration ${w.duration.toFixed(1)}y. Notify PM if exposure exceeds hedge limit.`,
          cta: `Notify PM · ${w.ticker}`,
        });
      }
    }
    return items.slice(0, 6);
  }, [data, scenario]);

  if (actions.length === 0) {
    return (
      <div className="text-[12.5px] text-slate-500 italic flex items-center gap-2">
        <CircleDot className="h-3.5 w-3.5" />
        No actions flagged under current scenario.
      </div>
    );
  }

  return (
    <div className="space-y-2">
      {actions.map((a, i) => {
        const sev =
          a.severity === "high"
            ? "border-l-rose-500 bg-rose-50/40"
            : a.severity === "med"
              ? "border-l-amber-500 bg-amber-50/40"
              : "border-l-slate-300 bg-slate-50/50";
        const sevBadge =
          a.severity === "high"
            ? "bg-rose-100 text-rose-700"
            : a.severity === "med"
              ? "bg-amber-100 text-amber-800"
              : "bg-slate-100 text-slate-700";
        return (
          <div
            key={i}
            className={`border border-slate-200 border-l-[3px] ${sev} rounded p-3 flex items-start gap-3`}
          >
            <AlertTriangle className={`h-4 w-4 shrink-0 mt-0.5 ${
              a.severity === "high"
                ? "text-rose-600"
                : a.severity === "med"
                  ? "text-amber-600"
                  : "text-slate-400"
            }`} />
            <div className="flex-1 min-w-0">
              <div className="flex items-start justify-between gap-2 flex-wrap">
                <h3 className="text-[13px] font-semibold text-slate-900">{a.title}</h3>
                <span className={`text-[10px] uppercase tracking-wide font-bold px-1.5 py-0.5 rounded ${sevBadge}`}>
                  {a.severity}
                </span>
              </div>
              <p className="text-[12px] text-slate-600 mt-0.5">{a.detail}</p>
              <button className="mt-2 text-[11.5px] font-medium text-[color:var(--brand-topbar)] hover:underline inline-flex items-center gap-1">
                {a.cta}
                <ChevronRight className="h-3 w-3" />
              </button>
            </div>
          </div>
        );
      })}
    </div>
  );
}

// ---- Loading skeletons --------------------------------------------------

function ChartSkeleton() {
  return <div className="h-[240px] bg-slate-50 rounded animate-pulse" />;
}
function GaugeSkeleton() {
  return (
    <div>
      <div className="flex justify-between mb-1">
        <span className="inline-block bg-slate-100 h-3 w-16 rounded animate-pulse" />
        <span className="inline-block bg-slate-100 h-3 w-12 rounded animate-pulse" />
      </div>
      <div className="h-2 bg-slate-100 rounded animate-pulse" />
    </div>
  );
}
function TableSkeleton() {
  return (
    <div className="space-y-2">
      {Array.from({ length: 8 }).map((_, i) => (
        <div key={i} className="h-7 bg-slate-50 rounded animate-pulse" />
      ))}
    </div>
  );
}
function RailSkeleton() {
  return (
    <div className="space-y-3">
      <div className="h-5 bg-slate-100 rounded animate-pulse" />
      <div className="h-16 bg-slate-50 rounded animate-pulse" />
      <div className="h-32 bg-slate-50 rounded animate-pulse" />
    </div>
  );
}
function ActionsSkeleton() {
  return (
    <div className="space-y-2">
      {Array.from({ length: 3 }).map((_, i) => (
        <div key={i} className="h-14 bg-slate-50 rounded animate-pulse" />
      ))}
    </div>
  );
}
