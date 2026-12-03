"use client";

import { useMemo, useState } from "react";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { ArrowLeft, ChevronRight } from "lucide-react";
import { BrandedText } from "@/components/helix/branded-text";
import { WhyDatabricks } from "@/components/helix/why-databricks";

// ---- Data model --------------------------------------------------------

type BankSnapshot = {
  ticker: string;
  name: string;
  category: string;
  totalAssetsB: number;
  commonEquityB: number;
  netIncomeB: number;
  netInterestIncomeB: number;
  eps: number | null;
  roe: number;
  leverage: number;
};
type QuarterPoint = {
  periodEnd: string;
  totalAssetsB: number;
  commonEquityB: number;
  netIncomeB: number;
  netInterestIncomeB: number;
  eps: number | null;
  roe: number;
  leverage: number;
};
type ScenarioRow = {
  scenario: string;
  description: string | null;
  quarterEnd: string;
  variable: string;
  value: number;
};
type Payload = {
  asOf: string;
  banks: BankSnapshot[];
  history: Record<string, QuarterPoint[]>;
  scenarios: ScenarioRow[];
};

type ScenarioId = "Baseline" | "Adverse" | "Severely Adverse";

const METRICS: { id: keyof QuarterPoint; label: string; format: (v: number) => string; isPct?: boolean }[] = [
  { id: "commonEquityB", label: "Common equity (annualized)", format: (v) => `$${v.toFixed(1)}B` },
  { id: "netIncomeB", label: "Net income (quarterly)", format: (v) => `$${v.toFixed(2)}B` },
  { id: "netInterestIncomeB", label: "Net interest income", format: (v) => `$${v.toFixed(2)}B` },
  { id: "roe", label: "ROE (annualized)", format: (v) => `${v.toFixed(1)}%`, isPct: true },
  { id: "leverage", label: "Equity / Assets", format: (v) => `${v.toFixed(1)}%`, isPct: true },
];

const CATEGORIES = ["All", "GSIB", "Large", "Regional", "Custodian", "Broker", "Specialty"];

// ---- Page --------------------------------------------------------------

export default function BankCapitalEarningsPage() {
  const [scenario, setScenario] = useState<ScenarioId>("Baseline");
  const [category, setCategory] = useState<string>("All");
  const [selectedTicker, setSelectedTicker] = useState<string | null>(null);

  const { data, isLoading, error } = useQuery<Payload>({
    queryKey: ["desks", "bank-capital-earnings"],
    queryFn: async () => {
      const res = await fetch("/api/dashboards/bank-capital", { cache: "no-store" });
      if (!res.ok) throw new Error(`Fetch failed: ${res.status}`);
      return res.json();
    },
    refetchOnWindowFocus: true,
    staleTime: 60_000,
  });

  const filtered = useMemo(() => {
    if (!data) return [];
    return data.banks.filter((b) => category === "All" || b.category === category);
  }, [data, category]);

  const focused = filtered.find((b) => b.ticker === selectedTicker) ?? filtered[0];
  const history = focused && data ? data.history[focused.ticker] ?? [] : [];

  // Aggregate KPI strip across all 25 banks (NOT category-filtered).
  const totals = useMemo(() => {
    if (!data) return null;
    const totalAssets = data.banks.reduce((acc, b) => acc + b.totalAssetsB, 0);
    const totalEquity = data.banks.reduce((acc, b) => acc + b.commonEquityB, 0);
    const totalNI = data.banks.reduce((acc, b) => acc + b.netIncomeB, 0);
    const wAvgROE = totalEquity > 0 ? (totalNI * 4 / totalEquity) * 100 : 0;
    return {
      assetsT: totalAssets / 1000,
      equityB: totalEquity,
      qNetIncomeB: totalNI,
      roe: wAvgROE,
    };
  }, [data]);

  return (
    <div className="px-10 py-6 h-full flex flex-col bg-[#FAFAFC] min-h-screen">
      <nav className="flex items-center gap-1 text-[12px] text-slate-500 mb-3">
        <Link href="/markets" className="hover:text-slate-900 inline-flex items-center gap-1">
          <ArrowLeft className="h-3 w-3" />
          <BrandedText>Markets</BrandedText>
        </Link>
        <ChevronRight className="h-3 w-3" />
        <span className="text-slate-900 font-medium">Banks</span>
      </nav>

      <div className="flex items-start justify-between mb-6 gap-4">
        <div>
          <h1 className="text-[28px] font-semibold tracking-tight text-slate-900">
            Bank Capital &amp; Earnings
          </h1>
          <p className="mt-1 text-[12px] text-slate-500">
            as of {data?.asOf ?? "—"} · live SQL · bank_financials_quarterly
          </p>
          <p className="mt-2 text-[13px] text-slate-600 max-w-3xl">
            Top-25 US banks. Eight quarters of capital and earnings; CCAR macro scenarios show the
            stress path. Click any bank to see its trajectory; toggle scenario to overlay the macro path.
          </p>
        </div>
        <div className="shrink-0">
          <WhyDatabricks sectionId="markets-banks" />
        </div>
      </div>

      {/* KPI strip */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-3 mb-5">
        <KpiCard label="Total assets" value={totals ? `$${totals.assetsT.toFixed(1)}T` : "—"} sub="25 banks aggregate" loading={isLoading} />
        <KpiCard label="Common equity" value={totals ? `$${totals.equityB.toFixed(0)}B` : "—"} sub="all-bank stack" loading={isLoading} />
        <KpiCard label="Quarterly net income" value={totals ? `$${totals.qNetIncomeB.toFixed(1)}B` : "—"} sub="aggregate" loading={isLoading} />
        <KpiCard label="Weighted ROE" value={totals ? `${totals.roe.toFixed(1)}%` : "—"} sub="annualized" loading={isLoading} />
      </div>

      {/* Filter chips */}
      <div className="flex flex-wrap gap-1.5 mb-5">
        {CATEGORIES.map((c) => (
          <button
            key={c}
            onClick={() => setCategory(c)}
            className={`px-3 py-1.5 rounded-full text-[11.5px] font-medium border transition-all ${
              c === category
                ? "bg-[color:var(--brand-topbar)] text-white border-[color:var(--brand-topbar)]"
                : "bg-white text-slate-700 border-slate-200 hover:border-slate-300"
            }`}
          >
            {c}
          </button>
        ))}
      </div>

      {/* Master/detail */}
      <div className="grid grid-cols-1 lg:grid-cols-5 gap-5 mb-5">
        <div className="lg:col-span-2">
          <SectionCard title="Banks" subtitle={`${filtered.length} of ${data?.banks.length ?? 0}`}>
            {data ? (
              <BankList rows={filtered} selected={focused?.ticker ?? null} onSelect={setSelectedTicker} />
            ) : (
              <ListSkeleton />
            )}
          </SectionCard>
        </div>
        <div className="lg:col-span-3">
          <SectionCard
            title="Quarterly timeline"
            subtitle={focused ? `${focused.ticker} · ${focused.name} · scenario: ${scenario}` : "select a bank"}
          >
            {focused && history.length > 0 ? (
              <BankTimeline
                bank={focused}
                history={history}
                scenario={scenario}
                scenarios={data?.scenarios ?? []}
                onScenarioChange={setScenario}
              />
            ) : (
              <ChartSkeleton />
            )}
          </SectionCard>
        </div>
      </div>

      {error && (
        <div className="mt-5 p-3 bg-rose-50 border border-rose-200 rounded text-[12px] text-rose-700">
          {(error as Error).message}
        </div>
      )}
    </div>
  );
}

// ---- Bank list ---------------------------------------------------------

function BankList({
  rows,
  selected,
  onSelect,
}: {
  rows: BankSnapshot[];
  selected: string | null;
  onSelect: (t: string) => void;
}) {
  return (
    <div className="space-y-1">
      <div className="grid grid-cols-12 text-[10.5px] font-semibold uppercase tracking-wide text-slate-500 border-b border-slate-200 pb-2 mb-1">
        <span className="col-span-2">Ticker</span>
        <span className="col-span-4">Bank</span>
        <span className="col-span-3 text-right">Assets</span>
        <span className="col-span-3 text-right">ROE</span>
      </div>
      {rows.map((b) => {
        const isSelected = b.ticker === selected;
        return (
          <div
            key={b.ticker}
            onClick={() => onSelect(b.ticker)}
            className={`grid grid-cols-12 py-2 px-2 -mx-2 rounded cursor-pointer text-[12.5px] items-center ${
              isSelected ? "bg-[color:var(--brand-topbar)]/10" : "hover:bg-slate-50"
            }`}
          >
            <span className="col-span-2 font-mono font-semibold text-slate-900">{b.ticker}</span>
            <span className="col-span-4 text-slate-700 truncate" title={b.name}>{b.name}</span>
            <span className="col-span-3 text-right text-slate-700 font-mono">${(b.totalAssetsB / 1000).toFixed(1)}T</span>
            <span className={`col-span-3 text-right font-mono ${b.roe < 5 ? "text-rose-700" : b.roe > 12 ? "text-emerald-700" : "text-slate-700"}`}>
              {b.roe.toFixed(1)}%
            </span>
          </div>
        );
      })}
    </div>
  );
}

// ---- Bank timeline -----------------------------------------------------

function BankTimeline({
  bank,
  history,
  scenario,
  scenarios,
  onScenarioChange,
}: {
  bank: BankSnapshot;
  history: QuarterPoint[];
  scenario: ScenarioId;
  scenarios: ScenarioRow[];
  onScenarioChange: (s: ScenarioId) => void;
}) {
  // Pick a scenario overlay metric: 10Y treasury under the chosen scenario.
  const overlayPoints = useMemo(() => {
    const filtered = scenarios.filter(
      (s) => s.scenario === scenario && s.variable === "10-Year Treasury Yield (%)",
    );
    filtered.sort((a, b) => a.quarterEnd.localeCompare(b.quarterEnd));
    return filtered.map((s) => ({ periodEnd: s.quarterEnd, value: s.value }));
  }, [scenarios, scenario]);

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap gap-1.5">
        {(["Baseline", "Adverse", "Severely Adverse"] as ScenarioId[]).map((s) => (
          <button
            key={s}
            onClick={() => onScenarioChange(s)}
            className={`px-3 py-1.5 rounded text-[12px] font-medium border transition-all ${
              s === scenario
                ? "bg-[color:var(--brand-topbar)] text-white border-[color:var(--brand-topbar)]"
                : "bg-white text-slate-700 border-slate-200 hover:border-slate-300"
            }`}
          >
            {s}
          </button>
        ))}
      </div>

      {/* Versioned timeline (PM Document Lineage analogue) */}
      <VersionTimeline history={history} />

      {/* Metric strip */}
      <div className="grid grid-cols-2 md:grid-cols-3 gap-3">
        {METRICS.map((m) => (
          <TimelineStrip
            key={String(m.id)}
            label={m.label}
            history={history}
            metric={m.id}
            format={m.format}
            isPct={m.isPct}
          />
        ))}
      </div>

      {/* Macro overlay */}
      {overlayPoints.length > 0 && (
        <div className="pt-3 border-t border-slate-100">
          <div className="text-[10.5px] font-semibold uppercase tracking-wide text-slate-500 mb-2">
            CCAR macro overlay · 10Y Treasury under "{scenario}"
          </div>
          <MacroOverlay points={overlayPoints} />
        </div>
      )}

      {/* Footer summary */}
      <div className="pt-3 border-t border-slate-100 grid grid-cols-2 md:grid-cols-4 gap-3 text-[12px]">
        <SummaryLine label="Category" value={bank.category} />
        <SummaryLine label="EPS (latest)" value={bank.eps != null ? `$${bank.eps.toFixed(2)}` : "—"} />
        <SummaryLine label="Equity/Assets" value={`${bank.leverage.toFixed(1)}%`} tone={bank.leverage < 8 ? "warn" : "good"} />
        <SummaryLine label="ROE" value={`${bank.roe.toFixed(1)}%`} tone={bank.roe < 5 ? "warn" : "good"} />
      </div>
    </div>
  );
}

function SummaryLine({ label, value, tone }: { label: string; value: string; tone?: "good" | "warn" }) {
  const cls = tone === "warn" ? "text-amber-700" : tone === "good" ? "text-emerald-700" : "text-slate-900";
  return (
    <div>
      <div className="text-[10.5px] uppercase tracking-wide font-semibold text-slate-500">{label}</div>
      <div className={`text-[14px] font-mono font-semibold ${cls}`}>{value}</div>
    </div>
  );
}

// ---- Version timeline (PM Document Lineage analogue) ------------------

function VersionTimeline({ history }: { history: QuarterPoint[] }) {
  if (history.length === 0) return null;
  return (
    <div className="flex items-center gap-2 overflow-x-auto pb-2">
      {history.map((q, i) => {
        const prev = i > 0 ? history[i - 1] : null;
        const roeDelta = prev ? q.roe - prev.roe : 0;
        const tone =
          !prev
            ? "neutral"
            : roeDelta > 0.5
              ? "good"
              : roeDelta < -0.5
                ? "warn"
                : "neutral";
        const isLast = i === history.length - 1;
        const ring =
          tone === "good"
            ? "bg-emerald-50 border-emerald-200 text-emerald-800"
            : tone === "warn"
              ? "bg-rose-50 border-rose-200 text-rose-800"
              : "bg-slate-50 border-slate-200 text-slate-700";
        return (
          <div key={q.periodEnd} className="flex items-center gap-1.5 shrink-0">
            <div className={`flex flex-col items-center justify-center w-[88px] rounded border ${ring} ${isLast ? "ring-2 ring-[color:var(--brand-topbar)]/40" : ""} p-2`}>
              <span className="text-[10px] font-mono uppercase">{q.periodEnd}</span>
              <span className="text-[16px] font-semibold font-mono">{q.roe.toFixed(1)}%</span>
              <span className="text-[9.5px]">ROE</span>
              {prev && (
                <span className="text-[10px] font-mono mt-0.5">
                  {roeDelta >= 0 ? "+" : ""}{roeDelta.toFixed(1)}pp
                </span>
              )}
            </div>
            {!isLast && <span className="text-slate-300">→</span>}
          </div>
        );
      })}
    </div>
  );
}

// ---- Per-metric mini-line strip ----------------------------------------

function TimelineStrip({
  label,
  history,
  metric,
  format,
}: {
  label: string;
  history: QuarterPoint[];
  metric: keyof QuarterPoint;
  format: (v: number) => string;
  isPct?: boolean;
}) {
  const W = 200, H = 56;
  const values = history.map((q) => Number(q[metric] ?? 0));
  const min = Math.min(...values);
  const max = Math.max(...values);
  const range = max - min || 1;
  const path = values
    .map((v, i) => {
      const x = (i / Math.max(1, values.length - 1)) * (W - 8) + 4;
      const y = H - 14 - ((v - min) / range) * (H - 22);
      return `${i === 0 ? "M" : "L"}${x.toFixed(1)},${y.toFixed(1)}`;
    })
    .join(" ");
  const last = values[values.length - 1];
  const first = values[0];
  const delta = last - first;
  return (
    <div className="bg-white border border-slate-200 rounded-md p-3">
      <div className="flex items-baseline justify-between mb-1">
        <span className="text-[11px] font-semibold text-slate-700">{label}</span>
        <span className={`text-[11px] font-mono ${delta >= 0 ? "text-emerald-700" : "text-rose-700"}`}>
          {delta >= 0 ? "+" : ""}{delta.toFixed(1)}
        </span>
      </div>
      <svg viewBox={`0 0 ${W} ${H}`} width="100%">
        <path d={path} fill="none" stroke="var(--brand-topbar)" strokeWidth={1.6} />
        {values.map((v, i) => {
          const x = (i / Math.max(1, values.length - 1)) * (W - 8) + 4;
          const y = H - 14 - ((v - min) / range) * (H - 22);
          return <circle key={i} cx={x} cy={y} r={2} fill="var(--brand-topbar)" />;
        })}
        <text x={W - 4} y={H - 2} textAnchor="end" fontSize="9" fill="#94a3b8" fontFamily="ui-monospace, monospace">
          {format(last)}
        </text>
      </svg>
    </div>
  );
}

// ---- Macro overlay -----------------------------------------------------

function MacroOverlay({ points }: { points: { periodEnd: string; value: number }[] }) {
  const W = 480, H = 80;
  const padL = 32, padR = 16;
  const innerW = W - padL - padR;
  const values = points.map((p) => p.value);
  const min = Math.min(...values) - 0.5;
  const max = Math.max(...values) + 0.5;
  const range = max - min || 1;
  const path = points
    .map((p, i) => {
      const x = padL + (i / Math.max(1, points.length - 1)) * innerW;
      const y = 20 + (1 - (p.value - min) / range) * (H - 36);
      return `${i === 0 ? "M" : "L"}${x.toFixed(1)},${y.toFixed(1)}`;
    })
    .join(" ");
  return (
    <svg viewBox={`0 0 ${W} ${H}`} width="100%">
      <line x1={padL} x2={padL + innerW} y1={H - 16} y2={H - 16} stroke="#e2e8f0" />
      <path d={path} fill="none" stroke="#7c3aed" strokeWidth={1.6} />
      {points.map((p, i) => {
        const x = padL + (i / Math.max(1, points.length - 1)) * innerW;
        const y = 20 + (1 - (p.value - min) / range) * (H - 36);
        return (
          <g key={i}>
            <circle cx={x} cy={y} r={2.5} fill="#7c3aed" />
            <text x={x} y={H - 4} fontSize="9" textAnchor="middle" fill="#94a3b8" fontFamily="ui-monospace, monospace">
              {p.periodEnd.slice(2, 7)}
            </text>
          </g>
        );
      })}
      <text x={padL - 4} y={20 + 4} fontSize="9" textAnchor="end" fill="#94a3b8" fontFamily="ui-monospace, monospace">
        {max.toFixed(1)}%
      </text>
      <text x={padL - 4} y={H - 18} fontSize="9" textAnchor="end" fill="#94a3b8" fontFamily="ui-monospace, monospace">
        {min.toFixed(1)}%
      </text>
    </svg>
  );
}

// ---- Shared shells -----------------------------------------------------

function SectionCard({ title, subtitle, children }: { title: string; subtitle?: string; children: React.ReactNode }) {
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
function KpiCard({ label, value, sub, loading }: { label: string; value: string; sub?: string; loading?: boolean }) {
  return (
    <div className="bg-white border border-slate-200 rounded-md p-4 overflow-hidden">
      <div className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">{label}</div>
      <div className="mt-1.5 text-[24px] font-semibold text-slate-900 leading-none">
        {loading ? <span className="inline-block bg-slate-100 h-6 w-20 rounded animate-pulse" /> : value}
      </div>
      {sub && <div className="mt-1 text-[12px] text-slate-500">{sub}</div>}
    </div>
  );
}
function ListSkeleton() { return <div className="space-y-2">{Array.from({ length: 8 }).map((_, i) => <div key={i} className="h-7 bg-slate-50 rounded animate-pulse" />)}</div>; }
function ChartSkeleton() { return <div className="h-[320px] bg-slate-50 rounded animate-pulse" />; }
