"use client";

import { useState } from "react";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { ArrowLeft, ChevronRight, Check, AlertTriangle } from "lucide-react";
import { BrandedText } from "@/components/helix/branded-text";
import { WhyDatabricks } from "@/components/helix/why-databricks";
import { usePersona } from "@/components/helix/persona-context";

// ---- Data model --------------------------------------------------------

type SignalId = "growth" | "inflation" | "labor" | "credit" | "spreads";

type SignalReading = {
  id: SignalId;
  series: string;
  label: string;
  inputDesc: string;
  asOf: string;
  rawValue: number;
  displayValue: string;
  bucket: "high" | "mid" | "low";
  bucketLabel: string;
  history: { date: string; value: number }[];
  longHistory: { date: string; value: number }[];
  bucketDistribution: { high: number; mid: number; low: number };
  thresholds: { high: number; low: number };
  bucketLabels: { high: string; mid: string; low: string };
};

type RegimeId = "Expansion" | "Late Cycle" | "Recession" | "Recovery";

type Payload = {
  asOf: string;
  regime: RegimeId;
  confidence: number;
  alignedSignals: number;
  totalSignals: number;
  signals: SignalReading[];
  implications: Record<RegimeId, Record<string, string>>;
  personaNames: Record<string, string>;
};

const REGIME_DESCRIPTIONS: Record<RegimeId, string> = {
  Expansion:    "Growth above trend · inflation moderate · labor tightening · credit easing · spreads tight",
  "Late Cycle": "Growth slowing · inflation hot · labor tight · credit tightening · spreads widening",
  Recession:    "Growth contracting · inflation falling · labor loosening · credit tight · spreads wide",
  Recovery:     "Growth picking up · inflation low · labor improving · credit easing · spreads tightening",
};

const REGIME_TONES: Record<RegimeId, { bg: string; border: string; text: string; pillBg: string }> = {
  Expansion:    { bg: "bg-emerald-50",  border: "border-emerald-200", text: "text-emerald-900", pillBg: "bg-emerald-100 text-emerald-800" },
  "Late Cycle": { bg: "bg-amber-50",    border: "border-amber-200",   text: "text-amber-900",   pillBg: "bg-amber-100 text-amber-800"   },
  Recession:    { bg: "bg-rose-50",     border: "border-rose-200",    text: "text-rose-900",    pillBg: "bg-rose-100 text-rose-800"     },
  Recovery:     { bg: "bg-sky-50",      border: "border-sky-200",     text: "text-sky-900",     pillBg: "bg-sky-100 text-sky-800"       },
};

// ---- Page --------------------------------------------------------------

export default function RegimeAllocationPage() {
  const { persona } = usePersona();
  const [selectedSignalId, setSelectedSignalId] = useState<SignalId | null>(null);

  const { data, isLoading, error } = useQuery<Payload>({
    queryKey: ["desks", "regime-allocation"],
    queryFn: async () => {
      const res = await fetch("/api/dashboards/regime-allocation", { cache: "no-store" });
      if (!res.ok) throw new Error(`Fetch failed: ${res.status}`);
      return res.json();
    },
    refetchOnWindowFocus: true,
    staleTime: 60_000,
  });

  return (
    <div className="px-10 py-6 h-full flex flex-col bg-[#FAFAFC] min-h-screen">
      <nav className="flex items-center gap-1 text-[12px] text-slate-500 mb-3">
        <Link href="/markets" className="hover:text-slate-900 inline-flex items-center gap-1">
          <ArrowLeft className="h-3 w-3" />
          <BrandedText>Markets</BrandedText>
        </Link>
        <ChevronRight className="h-3 w-3" />
        <span className="text-slate-900 font-medium">Macro &amp; Regime</span>
      </nav>

      <div className="flex items-start justify-between mb-6 gap-4">
        <div>
          <h1 className="text-[28px] font-semibold tracking-tight text-slate-900">Regime &amp; Allocation</h1>
          <p className="mt-1 text-[12px] text-slate-500">
            as of {data?.asOf ?? "—"} · live SQL · fred_series
          </p>
          <p className="mt-2 text-[13px] text-slate-600 max-w-3xl">
            Five macro signals classified live, combined into a regime call. Each persona sees the same
            regime but a different &quot;so what&quot; — the implication is tailored to their book.
          </p>
        </div>
        <div className="shrink-0">
          <WhyDatabricks sectionId="markets-macro" />
        </div>
      </div>

      {isLoading && (
        <div className="space-y-4">
          <div className="h-[112px] bg-slate-50 rounded animate-pulse" />
          <div className="grid grid-cols-5 gap-3">
            {Array.from({ length: 5 }).map((_, i) => (
              <div key={i} className="h-[140px] bg-slate-50 rounded animate-pulse" />
            ))}
          </div>
          <div className="h-[160px] bg-slate-50 rounded animate-pulse" />
        </div>
      )}

      {data && (
        <>
          {/* Regime call card */}
          <RegimeCard data={data} />

          {/* Default: first signal that DISAGREES with the regime, so the
              detail rail opens on the most interesting tension. */}
          {(() => {
            const fp = REGIME_FINGERPRINT_LOOKUP[data.regime];
            const defaultSignal =
              data.signals.find((s) => fp[s.id] !== s.bucket) ?? data.signals[0];
            const selected =
              data.signals.find((s) => s.id === selectedSignalId) ?? defaultSignal;
            return (
              <div className="grid grid-cols-1 lg:grid-cols-5 gap-3 mb-5">
                {/* 5 signal cards in a 5-col strip on lg, stack on smaller */}
                <div className="lg:col-span-5">
                  <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-5 gap-3">
                    {data.signals.map((s) => (
                      <SignalCard
                        key={s.id}
                        signal={s}
                        regime={data.regime}
                        selected={selected.id === s.id}
                        onClick={() => setSelectedSignalId(s.id)}
                      />
                    ))}
                  </div>
                </div>

                {/* Detail panel for selected signal */}
                <div className="lg:col-span-5">
                  <SignalDetail signal={selected} regime={data.regime} />
                </div>
              </div>
            );
          })()}

          {/* Next move for the active persona. No tabs — we already know who
              the viewer is, so this is a single recommendation, not a picker. */}
          <NextMoveCard
            regime={data.regime}
            text={
              data.implications[data.regime][persona.id] ??
              "No implication recorded for this persona under this regime."
            }
            personaName={persona.firstName}
          />
        </>
      )}

      {error && (
        <div className="mt-5 p-3 bg-rose-50 border border-rose-200 rounded text-[12px] text-rose-700">
          {(error as Error).message}
        </div>
      )}
    </div>
  );
}

// ---- Regime call card --------------------------------------------------

function RegimeCard({ data }: { data: Payload }) {
  const tone = REGIME_TONES[data.regime];
  const dots = Array.from({ length: data.totalSignals }, (_, i) => i < data.alignedSignals);
  return (
    <div className={`${tone.bg} ${tone.border} border rounded-md p-5 mb-5`}>
      <div className="flex items-start justify-between flex-wrap gap-4">
        <div>
          <div className="text-[10.5px] uppercase tracking-wide font-semibold text-slate-600">Current regime</div>
          <h2 className={`text-[28px] font-semibold tracking-tight ${tone.text} mt-0.5`}>
            {data.regime}
          </h2>
          <p className={`text-[13px] mt-1 ${tone.text} opacity-80`}>
            {REGIME_DESCRIPTIONS[data.regime]}
          </p>
        </div>
        <div className="text-right">
          <div className="text-[10.5px] uppercase tracking-wide font-semibold text-slate-600">Confidence</div>
          <div className="flex items-center justify-end gap-1.5 mt-1">
            {dots.map((on, i) => (
              <span
                key={i}
                className={`h-2.5 w-2.5 rounded-full ${
                  on ? `${tone.pillBg.split(" ")[0]} border ${tone.border.replace("border-", "border-")}` : "bg-slate-200"
                }`}
              />
            ))}
          </div>
          <div className={`text-[12px] mt-1 ${tone.text}`}>
            {data.alignedSignals} of {data.totalSignals} signals aligned
          </div>
        </div>
      </div>
    </div>
  );
}

// ---- Signal card -------------------------------------------------------

function SignalCard({
  signal,
  regime,
  selected,
  onClick,
}: {
  signal: SignalReading;
  regime: RegimeId;
  selected: boolean;
  onClick: () => void;
}) {
  // A signal is "aligned" with the regime if its bucket matches that regime's fingerprint.
  const fpBucket = REGIME_FINGERPRINT_LOOKUP[regime][signal.id];
  const aligned = fpBucket === signal.bucket;
  const icon = aligned ? <Check className="h-3 w-3" /> : <AlertTriangle className="h-3 w-3" />;
  const iconCls = aligned ? "text-emerald-700 bg-emerald-50" : "text-amber-700 bg-amber-50";
  const ring = selected ? "ring-2 ring-[color:var(--brand-topbar)]/40 border-[color:var(--brand-topbar)]/30" : "";

  return (
    <button
      onClick={onClick}
      className={`bg-white border border-slate-200 rounded-md p-3 flex flex-col text-left cursor-pointer hover:border-slate-300 transition-all ${ring}`}
    >
      <div className="flex items-start justify-between gap-2">
        <div>
          <div className="text-[10.5px] uppercase tracking-wide font-semibold text-slate-500">{signal.label}</div>
          <div className="text-[11px] text-slate-500">{signal.inputDesc}</div>
        </div>
        <span className={`inline-flex items-center justify-center h-5 w-5 rounded-full ${iconCls}`}>{icon}</span>
      </div>
      <div className="mt-2">
        <div className="text-[18px] font-mono font-semibold text-slate-900 leading-tight">{signal.displayValue}</div>
        <div
          className={`mt-1 inline-block text-[10.5px] font-semibold uppercase tracking-wide px-1.5 py-0.5 rounded ${
            aligned ? "bg-emerald-50 text-emerald-800" : "bg-amber-50 text-amber-800"
          }`}
        >
          → {signal.bucketLabel}
        </div>
      </div>
      <Sparkline points={signal.history.map((h) => h.value)} />
      <div className="mt-1 text-[10px] text-slate-400 font-mono">
        {signal.series} · {signal.asOf}
      </div>
    </button>
  );
}

// ---- Signal detail rail ------------------------------------------------

function SignalDetail({ signal, regime }: { signal: SignalReading; regime: RegimeId }) {
  const fpBucket = REGIME_FINGERPRINT_LOOKUP[regime][signal.id];
  const aligned = fpBucket === signal.bucket;
  return (
    <div className="bg-white border border-slate-200 rounded-md">
      <header className="px-5 py-3 border-b border-slate-100 flex items-baseline justify-between flex-wrap gap-2">
        <div>
          <h2 className="text-[14px] font-semibold text-slate-900">
            {signal.label}
            <span className="ml-2 text-[12px] font-normal text-slate-500 font-mono">
              {signal.series} · {signal.inputDesc}
            </span>
          </h2>
        </div>
        <div className="flex items-center gap-2 text-[11px]">
          <span className="text-slate-500">{regime} expects</span>
          <span className="px-1.5 py-0.5 rounded font-mono font-semibold bg-slate-100 text-slate-700">
            {signal.bucketLabels[fpBucket]}
          </span>
          <span className="text-slate-400">·</span>
          <span className="text-slate-500">currently</span>
          <span
            className={`px-1.5 py-0.5 rounded font-mono font-semibold ${
              aligned ? "bg-emerald-50 text-emerald-800" : "bg-amber-50 text-amber-800"
            }`}
          >
            {signal.bucketLabel}
          </span>
        </div>
      </header>
      <div className="p-5">
        <div className="grid grid-cols-1 lg:grid-cols-4 gap-5">
          <div className="lg:col-span-3">
            <HistoryChart signal={signal} />
          </div>
          <div>
            <BucketDistribution signal={signal} />
          </div>
        </div>
      </div>
    </div>
  );
}

function HistoryChart({ signal }: { signal: SignalReading }) {
  const W = 700, H = 230;
  const padL = 40, padR = 12, padT = 12, padB = 26;
  const innerW = W - padL - padR;
  const innerH = H - padT - padB;

  // For YoY-mode signals (growth, inflation), recompute YoY from the level
  // longHistory so the chart matches the rawValue + thresholds the API uses.
  const isYoY = signal.id === "growth" || signal.id === "inflation";
  const pts: { date: string; value: number }[] = isYoY
    ? (() => {
        const out: { date: string; value: number }[] = [];
        // Compute YoY by walking back ~12 periods (heuristic since data is
        // already thinned). This produces a smoothed YoY trace.
        const window = Math.max(4, Math.floor(signal.longHistory.length / 5));
        for (let i = window; i < signal.longHistory.length; i++) {
          const cur = signal.longHistory[i].value;
          const prior = signal.longHistory[i - window].value;
          if (prior !== 0) {
            out.push({ date: signal.longHistory[i].date, value: ((cur - prior) / prior) * 100 });
          }
        }
        return out;
      })()
    : signal.id === "spreads"
      ? signal.longHistory.map((p) => ({ date: p.date, value: p.value * 100 })) // decimal → bp
      : signal.longHistory;

  if (pts.length < 2) {
    return <div className="text-[12px] text-slate-400 italic">Not enough history.</div>;
  }

  const yLow = signal.thresholds.low;
  const yHigh = signal.thresholds.high;
  const allVals = pts.map((p) => p.value).concat([yLow, yHigh]);
  const yMin = Math.min(...allVals) - 0.5;
  const yMax = Math.max(...allVals) + 0.5;
  const yRange = yMax - yMin || 1;

  const x = (i: number) => padL + (i / Math.max(1, pts.length - 1)) * innerW;
  const y = (v: number) => padT + (1 - (v - yMin) / yRange) * innerH;

  // Threshold band overlays:
  //   Above high → high-bucket color
  //   Between → mid color
  //   Below low → low color
  const highY = y(yHigh);
  const lowY = y(yLow);
  const topY = padT;
  const bottomY = padT + innerH;

  const path = pts
    .map((p, i) => `${i === 0 ? "M" : "L"}${x(i).toFixed(1)},${y(p.value).toFixed(1)}`)
    .join(" ");

  const labelFormat = (v: number) => {
    if (signal.id === "spreads") return `${Math.round(v)}bp`;
    if (signal.id === "growth" || signal.id === "inflation") return `${v.toFixed(1)}%`;
    return v.toFixed(1);
  };

  return (
    <div>
      <svg viewBox={`0 0 ${W} ${H}`} width="100%" preserveAspectRatio="xMidYMid meet">
        {/* Background threshold bands (drawn lightly). The "high" zone is at
            top of chart because higher value = up. */}
        <rect x={padL} y={topY} width={innerW} height={Math.max(0, highY - topY)} fill="#fef3c7" opacity={0.4} />
        <rect x={padL} y={highY} width={innerW} height={Math.max(0, lowY - highY)} fill="#f1f5f9" opacity={0.5} />
        <rect x={padL} y={lowY} width={innerW} height={Math.max(0, bottomY - lowY)} fill="#dbeafe" opacity={0.4} />

        {/* Threshold lines */}
        <line x1={padL} x2={padL + innerW} y1={highY} y2={highY} stroke="#cbd5e1" strokeDasharray="3 3" />
        <line x1={padL} x2={padL + innerW} y1={lowY} y2={lowY} stroke="#cbd5e1" strokeDasharray="3 3" />

        {/* Threshold labels (right side) */}
        <text x={padL + innerW - 4} y={highY - 3} textAnchor="end" fontSize="9.5" fill="#92400e" fontFamily="ui-monospace, monospace">
          {labelFormat(yHigh)} · {signal.bucketLabels.high}
        </text>
        <text x={padL + innerW - 4} y={lowY + 11} textAnchor="end" fontSize="9.5" fill="#1e40af" fontFamily="ui-monospace, monospace">
          {labelFormat(yLow)} · {signal.bucketLabels.low}
        </text>

        {/* Series line */}
        <path d={path} fill="none" stroke="var(--brand-topbar)" strokeWidth={1.8} />

        {/* Current point */}
        {pts.length > 0 && (
          <circle
            cx={x(pts.length - 1)}
            cy={y(pts[pts.length - 1].value)}
            r={4}
            fill="var(--brand-topbar)"
          />
        )}

        {/* Y-axis ticks */}
        {[yMin, yMin + yRange * 0.25, yMin + yRange * 0.5, yMin + yRange * 0.75, yMax].map((v, i) => (
          <text
            key={i}
            x={padL - 6}
            y={y(v)}
            textAnchor="end"
            dominantBaseline="middle"
            fontSize="9.5"
            fill="#94a3b8"
            fontFamily="ui-monospace, monospace"
          >
            {labelFormat(v)}
          </text>
        ))}

        {/* X-axis labels: first, middle, last */}
        {[0, Math.floor(pts.length / 2), pts.length - 1].map((i) => (
          <text key={i} x={x(i)} y={H - 6} textAnchor="middle" fontSize="9.5" fill="#94a3b8" fontFamily="ui-monospace, monospace">
            {pts[i].date.slice(0, 7)}
          </text>
        ))}
      </svg>
    </div>
  );
}

function BucketDistribution({ signal }: { signal: SignalReading }) {
  const d = signal.bucketDistribution;
  const rows: { label: string; pct: number; tone: string; current: boolean }[] = [
    { label: signal.bucketLabels.high, pct: d.high, tone: "bg-amber-400", current: signal.bucket === "high" },
    { label: signal.bucketLabels.mid,  pct: d.mid,  tone: "bg-slate-400", current: signal.bucket === "mid" },
    { label: signal.bucketLabels.low,  pct: d.low,  tone: "bg-sky-500",   current: signal.bucket === "low" },
  ];
  return (
    <div>
      <div className="text-[10.5px] font-semibold uppercase tracking-wide text-slate-500 mb-2">
        Time in each bucket · ~5y
      </div>
      <div className="space-y-2.5">
        {rows.map((r) => (
          <div key={r.label}>
            <div className="flex items-baseline justify-between text-[11.5px] mb-1">
              <span className={r.current ? "font-semibold text-slate-900" : "text-slate-600"}>
                {r.label}{r.current && " · now"}
              </span>
              <span className="font-mono text-slate-500">{Math.round(r.pct * 100)}%</span>
            </div>
            <div className="h-1.5 bg-slate-100 rounded">
              <div className={`h-full ${r.tone} rounded`} style={{ width: `${r.pct * 100}%` }} />
            </div>
          </div>
        ))}
      </div>
      <p className="mt-4 text-[11px] text-slate-500 leading-snug">
        Thresholds: <span className="font-mono">≥ {signal.thresholds.high}</span> = {signal.bucketLabels.high} ·
        {" "}<span className="font-mono">≤ {signal.thresholds.low}</span> = {signal.bucketLabels.low}
      </p>
    </div>
  );
}

function Sparkline({ points }: { points: number[] }) {
  if (points.length < 2) return null;
  const W = 200, H = 32;
  const min = Math.min(...points);
  const max = Math.max(...points);
  const range = max - min || 1;
  const d = points
    .map((p, i) => {
      const x = (i / (points.length - 1)) * W;
      const y = H - ((p - min) / range) * H;
      return `${i === 0 ? "M" : "L"}${x.toFixed(1)},${y.toFixed(1)}`;
    })
    .join(" ");
  return (
    <svg viewBox={`0 0 ${W} ${H}`} width="100%" className="mt-2">
      <path d={d} fill="none" stroke="var(--brand-topbar)" strokeWidth={1.4} />
    </svg>
  );
}

// Mirror of REGIME_FINGERPRINTS in the API. Tightly coupled — keep in sync.
const REGIME_FINGERPRINT_LOOKUP: Record<RegimeId, Record<SignalId, "high" | "mid" | "low">> = {
  "Expansion":  { growth: "high", inflation: "mid",  labor: "low",  credit: "low",  spreads: "low"  },
  "Late Cycle": { growth: "mid",  inflation: "high", labor: "low",  credit: "high", spreads: "high" },
  "Recession":  { growth: "low",  inflation: "low",  labor: "high", credit: "high", spreads: "high" },
  "Recovery":   { growth: "mid",  inflation: "low",  labor: "mid",  credit: "low",  spreads: "mid"  },
};

// ---- Next-move card ----------------------------------------------------

function NextMoveCard({
  regime,
  text,
  personaName,
}: {
  regime: RegimeId;
  text: string;
  personaName: string;
}) {
  const tone = REGIME_TONES[regime];
  return (
    <section className={`bg-white border border-slate-200 rounded-md flex overflow-hidden`}>
      {/* Slim accent rail matched to the regime tone. */}
      <div className={`w-1 ${tone.pillBg.split(" ")[0]}`} aria-hidden />
      <div className="flex-1 px-5 py-4">
        <div className="flex items-baseline justify-between gap-3 mb-1">
          <h2 className="text-[14px] font-semibold text-slate-900">
            {personaName}&apos;s next move
          </h2>
          <span className="text-[11px] text-slate-500">under <span className="font-medium text-slate-700">{regime}</span></span>
        </div>
        <p className="text-[14px] text-slate-700 leading-relaxed">{text}</p>
      </div>
    </section>
  );
}
