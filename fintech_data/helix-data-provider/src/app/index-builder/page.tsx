"use client";

import { Suspense, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { ArrowLeft, ArrowRight, Check, CheckCircle2, ChevronDown, ChevronRight, Info, Loader2, LockKeyhole, Plus, Sparkles, Star, Upload, X } from "lucide-react";
import { publishIndex } from "@/lib/published-indexes";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { ModulePage } from "@/components/helix/module-page";
import { DesktopOnly } from "@/components/helix/desktop-only";
import { WhyDatabricks } from "@/components/helix/why-databricks";
import { BrandedText } from "@/components/helix/branded-text";
import { useRegisterPageActions } from "@/components/helix/page-actions";

/**
 * Index Builder — Clean-Room-powered tool that lets a client design a
 * custom S&P-style smart-beta index from a factor library, backtest it,
 * and compare variants. Five-screen demo flow (per the S&P DJI mock spec):
 *
 *   1. Intent + factor selector
 *   2. Methodology card
 *   3. Constituent scoring table (with Nvidia "amber" moment)
 *   4. Backtest chart (animated 4-line cumulative-return draw-in)
 *   5. Factor Lab (variant comparison)
 *
 * All data is hardcoded for the happy path — the goal here is the
 * "feels real" demo moment, not a live optimizer. The Clean Room
 * framing is the IP story: S&P keeps factor data in their compute;
 * client keeps holdings on their side; only the index output flows.
 */

type Step = 1 | 2 | 3 | 4 | 5 | 6;

type Methodology = {
  universe: string;
  combination: string;
  rank: string;
  weighting: string;
  rebalance: string;
  backtest: string;
  benchmarks: string[];
  constraints: {
    trackingError: number;       // %
    maxSingleStock: number;      // %
    minConstituents: number;     // integer
    financialsCap: number;       // %
    sectorCap: number;           // %
  };
};

const UNIVERSE_OPTIONS = [
  "S&P 500",
  "S&P MidCap 400",
  "S&P SmallCap 600",
  "S&P Total Market Index",
  "Russell 1000",
];

/** Per-universe constituent counts. The "screened" number is what survives
 *  the demo's Quality + Low Vol + Profitability composite filter (~15% of
 *  the universe). Real numbers in production would come from a live
 *  optimizer run. */
const UNIVERSE_COUNTS: Record<string, { total: number; screened: number }> = {
  "S&P 500":                { total: 503,  screened: 73  },
  "S&P MidCap 400":         { total: 400,  screened: 58  },
  "S&P SmallCap 600":       { total: 600,  screened: 81  },
  "S&P Total Market Index": { total: 3500, screened: 489 },
  "Russell 1000":           { total: 1000, screened: 142 },
};
const COMBINATION_OPTIONS = [
  "Composite Z-score",
  "Top-quintile screen (intersection)",
  "Sequential / waterfall screen",
  "Weighted ranking",
];
const RANK_OPTIONS = [
  "Cross-sectional, equal-weighted signals",
  "Cross-sectional, weighted signals",
  "Sector-relative ranking",
];
const WEIGHTING_OPTIONS = [
  "Factor-score weighted",
  "Equal-weighted constituents",
  "Cap-weighted within survivors",
  "Inverse-volatility weighted",
];
const REBALANCE_OPTIONS = [
  "Quarterly · Mar / Jun / Sep / Dec",
  "Semi-annual · May / November",
  "Annual · November",
];
const BACKTEST_OPTIONS = [
  "5 years (2020 – 2025)",
  "10 years (2015 – 2025)",
  "15 years (2010 – 2025)",
  "20 years (2005 – 2025)",
];
const BENCHMARK_OPTIONS = [
  "S&P 500",
  "S&P 500 Quality",
  "S&P 500 Low Volatility",
  "S&P 500 Momentum",
  "S&P 500 Value",
  "S&P 500 Equal Weight",
  "Russell 1000 Quality",
];

/** Muted, brand-coherent palette for the three Quality/Low-Vol/Profitability
 *  weights. Quality keeps the Helix brand-blue (it's the primary factor in
 *  the smart-beta story); the other two are slate-toned so the trio reads
 *  as a unified analytical chart rather than a three-way color fight. */
const FACTOR_COLORS = {
  quality: "var(--brand-topbar)", // Helix brand-blue
  lowVol: "#64748b",              // slate-500
  profitability: "#cbd5e1",       // slate-300 (lighter accent)
};

const FACTORS = [
  { id: "quality",          name: "Quality",          desc: "ROE, debt/equity, earnings stability",                  source: "Publisher fundamentals" },
  { id: "low-vol",          name: "Low Volatility",   desc: "12-month realized vol, beta to benchmark",              source: "Publisher pricing" },
  { id: "momentum",         name: "Momentum",         desc: "12–1 month price return",                                source: "Publisher pricing" },
  { id: "value",            name: "Value",            desc: "P/E, P/B, EV/EBITDA, dividend yield",                   source: "Publisher fundamentals" },
  { id: "dividend-growth",  name: "Dividend Growth",  desc: "5-yr consecutive growth, payout ratio",                  source: "Publisher dividend methodology" },
  { id: "profitability",    name: "Profitability",    desc: "Gross profit / assets, operating margin",                source: "Publisher fundamentals" },
  { id: "size",             name: "Size",             desc: "Market cap tilt within universe",                        source: "Publisher pricing" },
  { id: "esg",              name: "ESG",              desc: "ESG score, carbon intensity, controversies",             source: "Publisher climate data" },
] as const;

// Fallback factor set for the "Continue with no selection" path on
// Screen 1 — keeps the demo landing somewhere credible if the user
// clicks straight through without picking anything or using the AI dock.
const HAPPY_PATH_FACTORS = new Set(["quality", "low-vol", "profitability"]);

/** Map the current step (1..5) to the matching WhyDatabricks section id.
 *  Each step emphasizes a different part of the Databricks platform. */
function whyDatabricksSectionForStep(step: Step): string {
  switch (step) {
    case 1: return "index-builder-intent";
    case 2: return "index-builder-methodology";
    case 3: return "index-builder-constituents";
    case 4: return "index-builder-backtest";
    case 5: return "index-builder-factor-lab";
    default: return "index-builder-intent";
  }
}

export default function IndexBuilderPage() {
  return (
    <Suspense fallback={null}>
      <DesktopOnly
        title="The Index Builder is desktop-only"
        message="The methodology builder, factor lab, and backtest comparison need a larger screen. Open the Index Builder on a desktop browser."
      >
        <IndexBuilderInner />
      </DesktopOnly>
    </Suspense>
  );
}

function IndexBuilderInner() {
  const searchParams = useSearchParams();
  const [step, setStep] = useState<Step>(1);
  const [selectedFactors, setSelectedFactors] = useState<Set<string>>(new Set());
  const [weights, setWeights] = useState({ quality: 40, lowVol: 40, profitability: 20 });
  const [methodology, setMethodology] = useState<Methodology>({
    universe: "S&P 500",
    combination: "Composite Z-score",
    rank: "Cross-sectional, equal-weighted signals",
    weighting: "Factor-score weighted",
    rebalance: "Semi-annual · May / November",
    backtest: "15 years (2010 – 2025)",
    benchmarks: ["S&P 500", "S&P 500 Quality", "S&P 500 Low Volatility"],
    constraints: {
      trackingError: 5,
      maxSingleStock: 5,
      minConstituents: 50,
      financialsCap: 5,
      sectorCap: 5,
    },
  });
  const [showSubmitModal, setShowSubmitModal] = useState(false);
  const [submitProgress, setSubmitProgress] = useState(0);

  // Register apply-methodology while the user is on the Intent or
  // Methodology screen (steps 1–2). The LLM authors a full methodology
  // config + constraints + benchmark set + factor list from a single
  // natural-language ask like:
  //   "U.S. large cap, quality + low vol + profitability screen, keep
  //    tracking error to the S&P 500 below 5%, compare to S&P 500
  //    Quality and S&P 500 Low Vol separately."
  // The user reviews the proposed values in the ActionPill and Applies
  // before any state changes. After applying, the factor checkboxes
  // update immediately (visible on Screen 1) and the methodology
  // dropdowns + constraints are pre-filled when they hit Screen 2.
  useRegisterPageActions(
    step === 1 || step === 2
      ? [
          {
            id: "apply-methodology",
            label: "Apply index methodology",
            description:
              "Configure the full methodology — universe, signal combination, ranking, weighting, rebalance cadence, backtest window, factor selection, comparison benchmarks, and risk constraints — from a single natural-language ask.",
            argsSchema: {
              fields: [
                { name: "universe", type: "string", description: "Index universe to screen against", required: false, enum: [...UNIVERSE_OPTIONS] },
                { name: "combination", type: "string", description: "How multi-factor signals combine into a constituent score", required: false, enum: [...COMBINATION_OPTIONS] },
                { name: "rank", type: "string", description: "Ranking method across signals", required: false, enum: [...RANK_OPTIONS] },
                { name: "weighting", type: "string", description: "Constituent weighting scheme inside the surviving set", required: false, enum: [...WEIGHTING_OPTIONS] },
                { name: "rebalance", type: "string", description: "Rebalance cadence", required: false, enum: [...REBALANCE_OPTIONS] },
                { name: "backtest", type: "string", description: "Historical backtest window", required: false, enum: [...BACKTEST_OPTIONS] },
                { name: "factors", type: "string[]", description: "Factor ids to include in the composite signal (use these exact ids)", required: false, enum: FACTORS.map((f) => f.id) },
                { name: "benchmarks", type: "string[]", description: "Indexes to compare against in the backtest. Include 'S&P 500' by default; add the specific factor indexes the user names (e.g., 'S&P 500 Quality' for a quality screen).", required: false, enum: [...BENCHMARK_OPTIONS] },
                { name: "trackingError", type: "number", description: "Max tracking error to the primary benchmark, in percent (e.g., 5 for 'tracking error below 5%')", required: false },
                { name: "maxSingleStock", type: "number", description: "Max single-stock weight, in percent", required: false },
                { name: "minConstituents", type: "number", description: "Minimum number of names in the final index", required: false },
                { name: "sectorCap", type: "number", description: "Max weight per GICS sector, in percent", required: false },
                { name: "financialsCap", type: "number", description: "Max weight for the Financials sector specifically, in percent", required: false },
              ],
            },
            run: (args) => {
              if (!args) return;
              // Forgiving match: lowercase, collapse whitespace, normalize
              // em/en dashes to hyphens. Lets the LLM author "S&P midcap
              // 400" or "Semi-annual" and still resolve to the canonical
              // option without us writing a brittle exact-match. Also
              // supports prefix matching for long descriptive options
              // (e.g., LLM writes "Semi-annual" → matches "Semi-annual ·
              // May / November"). Used by setMethodology below.
              const normalize = (s: string) =>
                s.toLowerCase().replace(/[—–]/g, "-").replace(/\s+/g, " ").trim();
              const resolveEnum = (val: unknown, opts: readonly string[]): string | null => {
                if (typeof val !== "string") return null;
                const target = normalize(val);
                if (!target) return null;
                const exact = opts.find((o) => normalize(o) === target);
                if (exact) return exact;
                const prefix = opts.find((o) => normalize(o).startsWith(target) || target.startsWith(normalize(o)));
                return prefix ?? null;
              };
              setMethodology((prev) => {
                const pickEnum = (val: unknown, opts: readonly string[], current: string): string =>
                  resolveEnum(val, opts) ?? current;
                const pickNum = (val: unknown, current: number): number =>
                  typeof val === "number" && Number.isFinite(val) ? val : current;
                const pickEnumArr = (val: unknown, opts: readonly string[], current: string[]): string[] => {
                  if (!Array.isArray(val)) return current;
                  const cleaned: string[] = [];
                  for (const x of val as unknown[]) {
                    const resolved = resolveEnum(x, opts);
                    if (resolved && !cleaned.includes(resolved)) cleaned.push(resolved);
                  }
                  return cleaned.length > 0 ? cleaned : current;
                };
                return {
                  ...prev,
                  universe: pickEnum(args.universe, UNIVERSE_OPTIONS, prev.universe),
                  combination: pickEnum(args.combination, COMBINATION_OPTIONS, prev.combination),
                  rank: pickEnum(args.rank, RANK_OPTIONS, prev.rank),
                  weighting: pickEnum(args.weighting, WEIGHTING_OPTIONS, prev.weighting),
                  rebalance: pickEnum(args.rebalance, REBALANCE_OPTIONS, prev.rebalance),
                  backtest: pickEnum(args.backtest, BACKTEST_OPTIONS, prev.backtest),
                  benchmarks: pickEnumArr(args.benchmarks, BENCHMARK_OPTIONS, prev.benchmarks),
                  constraints: {
                    trackingError: pickNum(args.trackingError, prev.constraints.trackingError),
                    maxSingleStock: pickNum(args.maxSingleStock, prev.constraints.maxSingleStock),
                    minConstituents: pickNum(args.minConstituents, prev.constraints.minConstituents),
                    financialsCap: pickNum(args.financialsCap, prev.constraints.financialsCap),
                    sectorCap: pickNum(args.sectorCap, prev.constraints.sectorCap),
                  },
                };
              });
              if (Array.isArray(args.factors)) {
                // Forgiving factor-id match: normalize underscores → hyphens
                // and lowercase, so "low_vol" / "Low-Vol" / "lowVol" all
                // resolve to the canonical "low-vol".
                const norm = (s: string) => s.toLowerCase().replace(/_/g, "-").replace(/\s+/g, "-");
                const byNormId = new Map(FACTORS.map((f) => [norm(f.id), f.id]));
                // Also support matching by display name ("Quality" → "quality").
                FACTORS.forEach((f) => byNormId.set(norm(f.name), f.id));
                const next = new Set<string>();
                for (const v of args.factors as unknown[]) {
                  if (typeof v !== "string") continue;
                  const resolved = byNormId.get(norm(v));
                  if (resolved) next.add(resolved);
                }
                if (next.size > 0) setSelectedFactors(next);
              }
            },
          },
        ]
      : [],
  );

  // Hydrate from the Screener handoff. If we arrived via "Build this as
  // an index" with ?from-screener=1&filters=<json>, decode the screen's
  // active filter shape, pick matching factors, set the universe based
  // on market-cap range, and pre-fill the prompt so Screen 1 reflects
  // the screen's intent.
  useEffect(() => {
    const fromScreener = searchParams.get("from-screener") === "1";
    if (!fromScreener) return;
    const filtersJson = searchParams.get("filters");
    if (!filtersJson) return;
    try {
      const f = JSON.parse(filtersJson) as Record<string, unknown>;
      const factors = new Set<string>();
      const promptBits: string[] = [];
      if (typeof f.minQuality === "number" && f.minQuality > 0) {
        factors.add("quality");
        promptBits.push(`Quality z > ${f.minQuality}`);
      }
      if (typeof f.minLowVol === "number" && f.minLowVol > 0) {
        factors.add("low-vol");
        promptBits.push(`Low Vol z > ${f.minLowVol}`);
      }
      if (typeof f.minMomentum === "number" && f.minMomentum > 0) {
        factors.add("momentum");
        promptBits.push(`Momentum z > ${f.minMomentum}`);
      }
      // Universe inference from market-cap range.
      let universe = "S&P 500";
      if (typeof f.maxMktCapB === "number" && f.maxMktCapB <= 2) universe = "S&P SmallCap 600";
      else if (typeof f.maxMktCapB === "number" && f.maxMktCapB <= 50) universe = "S&P MidCap 400";
      else if (typeof f.minMktCapB === "number" && f.minMktCapB >= 50) universe = "S&P 500";
      // Apply.
      if (factors.size > 0) setSelectedFactors(factors);
      setMethodology((prev) => ({ ...prev, universe }));
      void promptBits; // no longer used — the AI dock authors the methodology now
    } catch {
      /* ignore malformed param */
    }
  }, [searchParams]);

  // "Continue" — just advances to Screen 2 with whatever factors the
  // user picked manually. No more local prompt parser (the dock's
  // apply-methodology action covers that case authoritatively).
  const onBuild = () => {
    if (selectedFactors.size === 0) {
      setSelectedFactors(new Set(HAPPY_PATH_FACTORS));
    }
    setStep(2);
  };

  return (
    <ModulePage
      breadcrumb={[{ label: "Build", href: "/" }, { label: "Index Builder" }]}
      title="Index Builder"
      blurb="Design, backtest, and publish a custom smart-beta index from S&P's factor library. Clean-Room-powered — factor data stays in the publisher's compute; your holdings stay on your side. Only the index output flows."
      toolbar={
        <div className="flex items-center gap-2">
          <WhyDatabricks sectionId={whyDatabricksSectionForStep(step)} variant="compact" />
          <span className="inline-flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wide px-2.5 py-1 rounded-full border border-violet-200 bg-violet-50 text-violet-700">
            <LockKeyhole className="h-3 w-3" />
            Clean Room
          </span>
        </div>
      }
    >
      <StepIndicator step={step} onJump={setStep} />

      {step === 1 && (
        <Screen1
          selectedFactors={selectedFactors}
          onToggleFactor={(id) => {
            const next = new Set(selectedFactors);
            if (next.has(id)) next.delete(id);
            else next.add(id);
            setSelectedFactors(next);
          }}
          onBuild={onBuild}
        />
      )}

      {step === 2 && (
        <Screen2
          weights={weights}
          onWeightsChange={setWeights}
          methodology={methodology}
          onMethodologyChange={setMethodology}
          onBack={() => setStep(1)}
          onConfirm={() => setStep(3)}
        />
      )}

      {step === 3 && (
        <Screen3
          universe={methodology.universe}
          onBack={() => setStep(2)}
          onContinue={() => setStep(4)}
        />
      )}

      {step === 4 && (
        <Screen4
          methodology={methodology}
          onBack={() => setStep(3)}
          onExplore={() => setStep(5)}
        />
      )}

      {step === 5 && (
        <Screen5
          methodology={methodology}
          onBack={() => setStep(4)}
          onSubmit={() => {
            setShowSubmitModal(true);
            setSubmitProgress(0);
          }}
        />
      )}

      {showSubmitModal && (
        <SubmitModal
          progress={submitProgress}
          onProgress={setSubmitProgress}
          onClose={() => setShowSubmitModal(false)}
          methodology={methodology}
          weights={weights}
        />
      )}
    </ModulePage>
  );
}

/* ───────────────────────── shared action bar ───────────────────────── */

function ScreenActions({
  onBack,
  backLabel,
  primaryLabel,
  onPrimary,
  primaryDisabled,
}: {
  onBack?: () => void;
  backLabel?: string;
  primaryLabel: string;
  onPrimary: () => void;
  primaryDisabled?: boolean;
}) {
  return (
    <div className="flex justify-between items-center">
      {onBack ? (
        <button
          type="button"
          onClick={onBack}
          className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md text-[12.5px] text-slate-600 hover:bg-slate-50"
        >
          <ArrowLeft className="h-3.5 w-3.5" /> {backLabel ?? "Back"}
        </button>
      ) : <span />}
      <button
        type="button"
        onClick={onPrimary}
        disabled={primaryDisabled}
        className={`inline-flex items-center gap-1.5 px-4 py-1.5 rounded-md text-[12.5px] font-semibold ${
          primaryDisabled
            ? "bg-slate-200 text-slate-400 cursor-not-allowed"
            : "bg-[color:var(--brand-topbar)] text-white hover:opacity-90"
        }`}
      >
        {primaryLabel} <ArrowRight className="h-3.5 w-3.5" />
      </button>
    </div>
  );
}

/* ───────────────────────── step indicator ───────────────────────── */

function StepIndicator({ step, onJump }: { step: Step; onJump: (s: Step) => void }) {
  const steps: { n: Step; label: string }[] = [
    { n: 1, label: "Intent" },
    { n: 2, label: "Methodology" },
    { n: 3, label: "Constituents" },
    { n: 4, label: "Backtest" },
    { n: 5, label: "Factor Lab" },
  ];
  return (
    <div className="mb-6 flex items-center gap-1 text-[12px]">
      {steps.map((s, i) => {
        const isActive = s.n === step;
        const isDone = s.n < step;
        return (
          <div key={s.n} className="flex items-center gap-1">
            <button
              type="button"
              onClick={() => onJump(s.n)}
              className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full border transition-colors ${
                isActive
                  ? "border-[color:var(--brand-topbar)] bg-blue-50 text-[color:var(--brand-topbar)] font-semibold"
                  : isDone
                  ? "border-emerald-200 bg-emerald-50 text-emerald-700 hover:bg-emerald-100"
                  : "border-slate-200 bg-white text-slate-500 hover:border-slate-300"
              }`}
            >
              <span
                className={`h-4 w-4 rounded-full inline-flex items-center justify-center text-[10px] font-semibold ${
                  isActive
                    ? "bg-[color:var(--brand-topbar)] text-white"
                    : isDone
                    ? "bg-emerald-500 text-white"
                    : "bg-slate-200 text-slate-600"
                }`}
              >
                {isDone ? <Check className="h-2.5 w-2.5" /> : s.n}
              </span>
              {s.label}
            </button>
            {i < steps.length - 1 && <ChevronRight className="h-3 w-3 text-slate-300" />}
          </div>
        );
      })}
    </div>
  );
}

/* ───────────────────────── screen 1 ───────────────────────── */

/** Starter prompts shown as click-to-ask cards on Screen 1. Each fires
 *  the AI dock via the `helix:ask` event so the LLM proposes the full
 *  methodology via `apply-methodology`. Subscriber reviews + Applies
 *  the ActionPill before any state changes — same propose-and-confirm
 *  pattern used everywhere else in the app. */
const STARTER_PROMPTS: { title: string; prompt: string; hint: string }[] = [
  {
    title: "Classic defensive smart-beta",
    hint: "Quality + Low Vol large caps with a profitability screen, S&P 500 universe, tracking error ≤ 5%.",
    prompt:
      "U.S. large cap index combining quality and low volatility with a profitability screen. Keep tracking error to the S&P 500 below 5%. Compare to S&P 500 Quality and S&P 500 Low Volatility separately.",
  },
  {
    title: "Income-focused quality",
    hint: "Dividend Growth + Quality, semi-annual rebalance, capped at 5% per name.",
    prompt:
      "Income-focused U.S. large cap index combining dividend growth and quality. Semi-annual rebalance. Max 5% per stock, max 25% per sector. Compare to S&P 500 and S&P 500 Quality.",
  },
  {
    title: "Mid-cap momentum + value",
    hint: "Mid-cap names with positive momentum and a value tilt, factor-tilt weighted.",
    prompt:
      "U.S. mid-cap index combining momentum and value. Factor-tilt weighting, quarterly rebalance. Compare to S&P MidCap 400 and S&P 500 Momentum.",
  },
  {
    title: "ESG + Quality blend",
    hint: "ESG screen layered on quality, with carbon-intensity considered.",
    prompt:
      "U.S. large cap index combining quality and ESG signals. Factor-score weighted. Compare to S&P 500 and S&P 500 Quality.",
  },
];

function Screen1({
  selectedFactors,
  onToggleFactor,
  onBuild,
}: {
  selectedFactors: Set<string>;
  onToggleFactor: (id: string) => void;
  onBuild: () => void;
}) {
  const fireAsk = (q: string) => {
    window.dispatchEvent(
      new CustomEvent("helix:ask", { detail: { question: q, autoSend: true } }),
    );
  };

  return (
    <div className="space-y-6">
      {/* Hint banner — points subscribers to the dock as the primary
          intent-capture surface. The dock's `apply-methodology` action
          authors universe + factors + constraints + benchmarks in one
          ask, and the user confirms via the ActionPill. */}
      <section className="rounded-md border border-violet-200 bg-violet-50/60 p-4 flex items-start gap-3">
        <Sparkles className="h-4 w-4 text-violet-700 shrink-0 mt-0.5" />
        <div className="min-w-0">
          <div className="text-[13px] font-semibold text-violet-900 leading-snug">
            Describe your index in the AI dock on the right.
          </div>
          <div className="mt-1 text-[12px] text-violet-900/80 leading-snug">
            Universe, factors, constraints, and benchmarks all set from one ask — you review the proposed values and click Apply before anything changes. Or pick factors below to start manually.
          </div>
        </div>
      </section>

      {/* Starter prompts — click to fire the dock with a pre-filled
          question. The LLM responds with an apply-methodology proposal. */}
      <section>
        <div className="mb-3 text-[11px] font-semibold uppercase tracking-wide text-slate-500">
          Starter prompts · {STARTER_PROMPTS.length}
        </div>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
          {STARTER_PROMPTS.map((s) => (
            <button
              key={s.title}
              type="button"
              onClick={() => fireAsk(s.prompt)}
              className="group text-left rounded-md border border-slate-200 bg-white p-3.5 hover:border-violet-300 hover:bg-violet-50/40 transition-colors"
            >
              <div className="flex items-start justify-between gap-2 mb-1">
                <span className="text-[13px] font-semibold text-slate-900">{s.title}</span>
                <Sparkles className="h-3.5 w-3.5 text-violet-500 shrink-0 mt-0.5 opacity-60 group-hover:opacity-100" />
              </div>
              <p className="text-[11.5px] text-slate-600 leading-snug">{s.hint}</p>
            </button>
          ))}
        </div>
      </section>

      {/* Factor library — manual path. Pick one or more factors then
          Continue lands the user on Screen 2 with those checkboxes
          carried over (no methodology authored). */}
      <section>
        <div className="mb-3 flex items-center justify-between">
          <span className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">
            Or pick factors manually · {FACTORS.length} signals
          </span>
          <button
            type="button"
            onClick={onBuild}
            disabled={selectedFactors.size === 0}
            className="inline-flex items-center gap-1.5 px-4 py-1.5 rounded-md text-[12.5px] font-semibold bg-[color:var(--brand-topbar)] text-white hover:opacity-90 disabled:opacity-40 disabled:cursor-not-allowed transition-opacity"
            title={selectedFactors.size === 0 ? "Pick at least one factor or use the AI dock" : "Continue to methodology"}
          >
            Continue
            <ArrowRight className="h-3.5 w-3.5" />
          </button>
        </div>
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-3">
          {FACTORS.map((f) => {
            const isSelected = selectedFactors.has(f.id);
            return (
              <button
                key={f.id}
                type="button"
                onClick={() => onToggleFactor(f.id)}
                className={`text-left rounded-md border p-3 transition-all ${
                  isSelected
                    ? "border-[color:var(--brand-topbar)] bg-blue-50 shadow-sm"
                    : "border-slate-200 bg-white hover:border-slate-300"
                }`}
              >
                <div className="flex items-start justify-between gap-2 mb-1.5">
                  <span className="text-[13px] font-semibold text-slate-900">{f.name}</span>
                  {isSelected && <Check className="h-3.5 w-3.5 text-[color:var(--brand-topbar)] shrink-0" />}
                </div>
                <p className="text-[11.5px] text-slate-600 leading-snug">{f.desc}</p>
                <div className="mt-2 text-[10.5px] text-slate-400 italic truncate"><BrandedText>{f.source}</BrandedText></div>
              </button>
            );
          })}
        </div>
      </section>
    </div>
  );
}

/* ───────────────────────── screen 2 ───────────────────────── */

function Screen2({
  weights,
  onWeightsChange,
  methodology,
  onMethodologyChange,
  onBack,
  onConfirm,
}: {
  weights: { quality: number; lowVol: number; profitability: number };
  onWeightsChange: (w: { quality: number; lowVol: number; profitability: number }) => void;
  methodology: Methodology;
  onMethodologyChange: (m: Methodology) => void;
  onBack: () => void;
  onConfirm: () => void;
}) {
  const update = (patch: Partial<Methodology>) => onMethodologyChange({ ...methodology, ...patch });
  const total = weights.quality + weights.lowVol + weights.profitability;
  return (
    <div className="space-y-5">
      <ScreenActions
        onBack={onBack}
        backLabel="Back"
        primaryLabel="Confirm & score constituents"
        onPrimary={onConfirm}
      />

      {/* Hero: Factor weights — the interactive moment.
       *
       * Color treatment is intentionally muted: a slate-ramp anchored on the
       * Helix brand-blue. Three saturated brand colors (blue / green / orange)
       * fight each other and read like a children's chart. A monochromatic
       * ramp + one accent reads as institutional analytics. */}
      <div className="bg-white border border-slate-200 rounded-md p-5">
        <div className="flex items-baseline justify-between mb-3">
          <div>
            <h2 className="text-[14px] font-semibold text-slate-900">Factor weights</h2>
            <p className="mt-0.5 text-[11.5px] text-slate-500">Drag to rebalance. Composite Z-score, cross-sectional rank.</p>
          </div>
          {/* Sum-of-weights indicator. Green when normalized to 100%, amber
           *  with explicit ± delta when not — much more actionable than
           *  "Σ 160%" which leaves users guessing what's wrong. */}
          {total === 100 ? (
            <span
              className="inline-flex items-center gap-1 text-[11px] font-medium px-2 py-0.5 rounded-full border border-emerald-200 bg-emerald-50 text-emerald-700"
              title="Factor weights are normalized."
            >
              <CheckCircle2 className="h-3 w-3" />
              Total 100%
            </span>
          ) : (
            <span
              className="inline-flex items-center gap-1.5 text-[11px] font-medium px-2 py-0.5 rounded-full border border-amber-200 bg-amber-50 text-amber-800"
              title="Factor weights should sum to 100%. Adjust the sliders to rebalance."
            >
              <span className="font-mono tabular-nums">Total {total}%</span>
              <span className="text-amber-600">·</span>
              <span className="font-mono tabular-nums text-amber-700">
                {total > 100 ? `over by ${total - 100}%` : `under by ${100 - total}%`}
              </span>
            </span>
          )}
        </div>

        {/* Stacked weight bar — slimmer, slate-toned, segment label only when it fits */}
        <div className="mt-3 mb-4 flex h-5 rounded overflow-hidden bg-slate-100">
          {[
            { label: "Quality",       pct: weights.quality,       color: FACTOR_COLORS.quality },
            { label: "Low Vol",       pct: weights.lowVol,        color: FACTOR_COLORS.lowVol },
            { label: "Profitability", pct: weights.profitability, color: FACTOR_COLORS.profitability },
          ].map((seg) => (
            <div
              key={seg.label}
              className="flex items-center justify-center text-[10px] font-medium text-white/90 transition-all overflow-hidden"
              style={{ background: seg.color, width: `${(seg.pct / Math.max(total, 1)) * 100}%` }}
              title={`${seg.label} · ${seg.pct}%`}
            >
              {seg.pct >= 14 && <span className="px-1 truncate tracking-wide">{seg.pct}%</span>}
            </div>
          ))}
        </div>

        {/* Three sliders, vertically aligned */}
        <div className="space-y-3">
          <WeightSlider label="Quality"        color={FACTOR_COLORS.quality}       value={weights.quality}       onChange={(v) => onWeightsChange({ ...weights, quality: v })} />
          <WeightSlider label="Low Volatility" color={FACTOR_COLORS.lowVol}        value={weights.lowVol}        onChange={(v) => onWeightsChange({ ...weights, lowVol: v })} />
          <WeightSlider label="Profitability"  color={FACTOR_COLORS.profitability} value={weights.profitability} onChange={(v) => onWeightsChange({ ...weights, profitability: v })} />
        </div>

        <InsightCallout>
          <strong>Factor weights aren't additive.</strong> Quality + Low Vol share underlying signals (earnings stability shows up in both), so the composite compounds rather than averages. A 50/50 split usually behaves closer to a 60/40 in practice.
        </InsightCallout>
      </div>

      {/* Universe + Construction */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
        <MetaCard title="Universe">
          <SelectRow k="Index" v={methodology.universe} options={UNIVERSE_OPTIONS} onChange={(v) => update({ universe: v })} />
          <MetaRow k="Constituents" v={`${UNIVERSE_COUNTS[methodology.universe]?.total ?? "—"} (float-adjusted)`} />
          <MetaRow
            k="After screen"
            v={
              UNIVERSE_COUNTS[methodology.universe]
                ? `${UNIVERSE_COUNTS[methodology.universe].screened} included · ${UNIVERSE_COUNTS[methodology.universe].total - UNIVERSE_COUNTS[methodology.universe].screened} excluded`
                : "—"
            }
            mono
          />
        </MetaCard>
        <MetaCard title="Construction">
          <SelectRow k="Combination" v={methodology.combination} options={COMBINATION_OPTIONS} onChange={(v) => update({ combination: v })} />
          <SelectRow k="Rank"        v={methodology.rank}        options={RANK_OPTIONS}        onChange={(v) => update({ rank: v })} />
          <SelectRow k="Weighting"   v={methodology.weighting}   options={WEIGHTING_OPTIONS}   onChange={(v) => update({ weighting: v })} />
        </MetaCard>
      </div>

      {/* Constraints */}
      <div className="bg-white border border-slate-200 rounded-md p-5">
        <div className="flex items-baseline justify-between mb-3">
          <h2 className="text-[14px] font-semibold text-slate-900">Constraints</h2>
          <span className="text-[11px] text-slate-500 italic">Click any pill to edit.</span>
        </div>
        <div className="flex flex-wrap gap-2">
          <ConstraintPill
            label="Tracking error" value={methodology.constraints.trackingError}
            prefix="≤" unit="%" min={1} max={20} step={0.5}
            onChange={(v) => update({ constraints: { ...methodology.constraints, trackingError: v } })}
          />
          <ConstraintPill
            label="Max single stock" value={methodology.constraints.maxSingleStock}
            unit="%" min={1} max={25} step={0.5}
            onChange={(v) => update({ constraints: { ...methodology.constraints, maxSingleStock: v } })}
          />
          <ConstraintPill
            label="Min constituents" value={methodology.constraints.minConstituents}
            min={20} max={500} step={5} integer
            onChange={(v) => update({ constraints: { ...methodology.constraints, minConstituents: v } })}
          />
          <ConstraintPill
            label="Financials cap" value={methodology.constraints.financialsCap}
            prefix="+" suffix=" vs benchmark" unit="%" min={0} max={20} step={0.5} tone="amber"
            onChange={(v) => update({ constraints: { ...methodology.constraints, financialsCap: v } })}
          />
          <ConstraintPill
            label="Sector cap" value={methodology.constraints.sectorCap}
            prefix="±" suffix=" all sectors" unit="%" min={0} max={20} step={0.5} tone="amber"
            onChange={(v) => update({ constraints: { ...methodology.constraints, sectorCap: v } })}
          />
        </div>
      </div>

      {/* Schedule + Benchmarks */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
        <MetaCard title="Schedule">
          <SelectRow k="Rebalance" v={methodology.rebalance} options={REBALANCE_OPTIONS} onChange={(v) => update({ rebalance: v })} />
          <MetaRow   k="Convention" v="S&P standard rebalance dates" />
          <SelectRow k="Backtest"  v={methodology.backtest}  options={BACKTEST_OPTIONS}  onChange={(v) => update({ backtest: v })} />
        </MetaCard>
        <MetaCard title="Benchmarks">
          <BenchmarkPicker
            selected={methodology.benchmarks}
            options={BENCHMARK_OPTIONS}
            onChange={(b) => update({ benchmarks: b })}
          />
        </MetaCard>
      </div>

    </div>
  );
}

function WeightSlider({ label, value, color, onChange }: { label: string; value: number; color: string; onChange: (v: number) => void }) {
  // Paint the filled portion of the track in the factor color, the rest as
  // slate-100. Native <input type=range> with accent-color leaves the
  // unfilled side at the browser default (dark/black on Safari), which is
  // what looked heavy in the original.
  const trackBackground = `linear-gradient(to right, ${color} 0%, ${color} ${value}%, #e2e8f0 ${value}%, #e2e8f0 100%)`;
  return (
    <div className="grid grid-cols-12 items-center gap-3">
      <div className="col-span-3 flex items-center gap-2 text-[12.5px] text-slate-700">
        <span
          className="inline-block h-2 w-2 rounded-full shrink-0"
          style={{ background: color }}
        />
        {label}
      </div>
      <div className="col-span-7">
        <input
          type="range"
          min={0}
          max={100}
          step={5}
          value={value}
          onChange={(e) => onChange(Number(e.target.value))}
          className="weight-slider w-full appearance-none bg-transparent h-5 cursor-pointer"
          style={
            {
              "--factor-color": color,
              "--track-fill": trackBackground,
            } as React.CSSProperties
          }
        />
      </div>
      <div
        className="col-span-2 text-right text-[12.5px] font-mono tabular-nums text-slate-700"
      >
        {value}<span className="text-slate-400">%</span>
      </div>
    </div>
  );
}

function MetaCard({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div className="bg-white border border-slate-200 rounded-md p-5">
      <h3 className="text-[12.5px] font-semibold uppercase tracking-wide text-slate-500 mb-3">{title}</h3>
      <div className="space-y-1.5">{children}</div>
    </div>
  );
}

function MetaRow({ k, v, mono }: { k: string; v: string; mono?: boolean }) {
  return (
    <div className="flex items-baseline gap-3 text-[12.5px]">
      <div className="text-slate-500 shrink-0 w-24">{k}</div>
      <div className={`flex-1 min-w-0 text-slate-800 ${mono ? "font-mono tabular-nums" : ""}`}>{v}</div>
    </div>
  );
}

function SelectRow({
  k,
  v,
  options,
  onChange,
}: {
  k: string;
  v: string;
  options: string[];
  onChange: (v: string) => void;
}) {
  return (
    <div className="flex items-center gap-3 text-[12.5px]">
      <div className="text-slate-500 shrink-0 w-24">{k}</div>
      <div className="flex-1 min-w-0">
        <select
          value={v}
          onChange={(e) => onChange(e.target.value)}
          className="w-full bg-white border border-slate-200 rounded px-2 py-1 text-[12.5px] text-slate-800 hover:border-slate-400 focus:outline-none focus:border-[color:var(--brand-topbar)]"
        >
          {options.map((o) => (
            <option key={o} value={o}>{o}</option>
          ))}
        </select>
      </div>
    </div>
  );
}

function BenchmarkPicker({
  selected,
  options,
  onChange,
}: {
  selected: string[];
  options: string[];
  onChange: (next: string[]) => void;
}) {
  const remaining = options.filter((o) => !selected.includes(o));
  return (
    <div className="space-y-2">
      <div className="flex flex-wrap gap-1.5">
        {selected.map((b) => (
          <span key={b} className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11.5px] bg-blue-50 text-[color:var(--brand-topbar)] border border-blue-200">
            {b}
            <button
              type="button"
              onClick={() => onChange(selected.filter((s) => s !== b))}
              className="ml-0.5 hover:text-slate-900"
              title="Remove"
            >
              <X className="h-3 w-3" />
            </button>
          </span>
        ))}
        {selected.length === 0 && (
          <span className="text-[12px] text-slate-500 italic">No benchmarks selected.</span>
        )}
      </div>
      {remaining.length > 0 && (
        <div className="flex flex-wrap gap-1.5 pt-2 border-t border-slate-100">
          <span className="text-[10.5px] uppercase tracking-wide font-semibold text-slate-500 pt-1">Add:</span>
          {remaining.map((o) => (
            <button
              key={o}
              type="button"
              onClick={() => onChange([...selected, o])}
              className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11.5px] bg-white text-slate-600 border border-slate-200 hover:border-[color:var(--brand-topbar)] hover:text-[color:var(--brand-topbar)]"
            >
              <Plus className="h-3 w-3" />
              {o}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}

function ConstraintPill({
  label,
  value,
  unit,
  prefix,
  suffix,
  min,
  max,
  step,
  integer,
  tone,
  onChange,
}: {
  label: string;
  value: number;
  unit?: string;
  prefix?: string;
  suffix?: string;
  min: number;
  max: number;
  step: number;
  integer?: boolean;
  tone?: "amber";
  onChange: (v: number) => void;
}) {
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState(String(value));

  // Reset draft whenever the upstream value changes (e.g., from a methodology reset).
  useEffect(() => { setDraft(String(value)); }, [value]);

  const cls = tone === "amber"
    ? "border-amber-200 bg-amber-50 text-amber-800 hover:border-amber-400"
    : "border-blue-200 bg-blue-50 text-[color:var(--brand-topbar)] hover:border-[color:var(--brand-topbar)]";

  const formatted = integer ? `${value}` : `${value}${unit ?? ""}`;
  const display = `${prefix ?? ""}${formatted}${suffix ?? ""}`;

  const commit = () => {
    const parsed = Number(draft);
    if (Number.isFinite(parsed)) {
      const clamped = Math.min(max, Math.max(min, parsed));
      onChange(integer ? Math.round(clamped) : clamped);
    } else {
      setDraft(String(value));
    }
    setEditing(false);
  };

  return (
    <span
      className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md border cursor-pointer transition-colors ${cls}`}
      onClick={() => !editing && setEditing(true)}
      title="Click to edit"
    >
      <span className="text-[10.5px] uppercase tracking-wide font-semibold opacity-70">{label}</span>
      {editing ? (
        <input
          autoFocus
          type="number"
          min={min}
          max={max}
          step={step}
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          onBlur={commit}
          onKeyDown={(e) => {
            if (e.key === "Enter") { e.preventDefault(); commit(); }
            if (e.key === "Escape") { setDraft(String(value)); setEditing(false); }
          }}
          onClick={(e) => e.stopPropagation()}
          className="w-16 text-[12px] font-mono font-semibold tabular-nums bg-white/80 border border-current rounded px-1 focus:outline-none"
        />
      ) : (
        <span className="text-[12px] font-mono font-semibold tabular-nums">{display}</span>
      )}
    </span>
  );
}

/* ───────────────────────── screen 3 ───────────────────────── */

type ScoringRow = {
  ticker: string;
  name: string;
  composite: number;
  quality: number;
  lowVol: number;
  profit: "Pass" | "Fail";
  weight: number;
  spxWeight: number;
  flag: "amber" | null;
};

/** Constituent scoring rows per universe. NVDA's amber moment stays only on
 *  the S&P 500 path (that's the script beat); other universes show the top
 *  10 names in their respective universe with no flagged outlier. */
const UNIVERSE_CONSTITUENTS: Record<string, ScoringRow[]> = {
  "S&P 500": [
    { ticker: "MSFT",  name: "Microsoft Corp",          composite: 1.42, quality: 1.82,  lowVol: 0.94,  profit: "Pass", weight: 4.2, spxWeight: 6.8, flag: null },
    { ticker: "JPM",   name: "JPMorgan Chase",          composite: 1.28, quality: 1.61,  lowVol: 1.05,  profit: "Pass", weight: 3.4, spxWeight: 1.4, flag: null },
    { ticker: "JNJ",   name: "Johnson & Johnson",       composite: 1.21, quality: 1.55,  lowVol: 1.42,  profit: "Pass", weight: 3.1, spxWeight: 1.0, flag: null },
    { ticker: "PG",    name: "Procter & Gamble",        composite: 1.14, quality: 1.43,  lowVol: 1.51,  profit: "Pass", weight: 2.9, spxWeight: 0.9, flag: null },
    { ticker: "AAPL",  name: "Apple Inc",               composite: 1.09, quality: 1.69,  lowVol: 0.58,  profit: "Pass", weight: 4.8, spxWeight: 7.1, flag: null },
    { ticker: "V",     name: "Visa Inc",                composite: 1.05, quality: 1.71,  lowVol: 0.62,  profit: "Pass", weight: 2.4, spxWeight: 1.0, flag: null },
    { ticker: "MA",    name: "Mastercard Inc",          composite: 1.02, quality: 1.66,  lowVol: 0.51,  profit: "Pass", weight: 2.2, spxWeight: 0.8, flag: null },
    { ticker: "HD",    name: "Home Depot",              composite: 0.95, quality: 1.32,  lowVol: 0.84,  profit: "Pass", weight: 2.0, spxWeight: 0.9, flag: null },
    { ticker: "KO",    name: "Coca-Cola",               composite: 0.91, quality: 1.18,  lowVol: 1.36,  profit: "Pass", weight: 1.8, spxWeight: 0.7, flag: null },
    { ticker: "WMT",   name: "Walmart Inc",             composite: 0.88, quality: 1.24,  lowVol: 1.11,  profit: "Pass", weight: 1.7, spxWeight: 0.8, flag: null },
    { ticker: "NVDA",  name: "NVIDIA Corp",             composite: 0.02, quality: 1.41,  lowVol: -1.88, profit: "Pass", weight: 0.3, spxWeight: 5.9, flag: "amber" },
  ],
  "S&P MidCap 400": [
    { ticker: "WSO",   name: "Watsco Inc",              composite: 1.38, quality: 1.71,  lowVol: 1.02,  profit: "Pass", weight: 3.9, spxWeight: 0.5, flag: null },
    { ticker: "MTN",   name: "Vail Resorts",            composite: 1.21, quality: 1.49,  lowVol: 0.94,  profit: "Pass", weight: 3.2, spxWeight: 0.3, flag: null },
    { ticker: "CHE",   name: "Chemed Corp",             composite: 1.18, quality: 1.62,  lowVol: 1.31,  profit: "Pass", weight: 2.8, spxWeight: 0.2, flag: null },
    { ticker: "DECK",  name: "Deckers Outdoor",         composite: 1.12, quality: 1.55,  lowVol: 0.71,  profit: "Pass", weight: 3.4, spxWeight: 0.4, flag: null },
    { ticker: "RGEN",  name: "Repligen Corp",           composite: 1.06, quality: 1.42,  lowVol: 0.81,  profit: "Pass", weight: 2.1, spxWeight: 0.2, flag: null },
    { ticker: "CW",    name: "Curtiss-Wright",          composite: 1.01, quality: 1.34,  lowVol: 1.08,  profit: "Pass", weight: 2.3, spxWeight: 0.3, flag: null },
    { ticker: "ANF",   name: "Abercrombie & Fitch",     composite: 0.96, quality: 1.28,  lowVol: 0.61,  profit: "Pass", weight: 2.0, spxWeight: 0.3, flag: null },
    { ticker: "GGG",   name: "Graco Inc",               composite: 0.92, quality: 1.39,  lowVol: 0.99,  profit: "Pass", weight: 2.4, spxWeight: 0.3, flag: null },
    { ticker: "TOL",   name: "Toll Brothers",           composite: 0.87, quality: 1.18,  lowVol: 0.74,  profit: "Pass", weight: 1.9, spxWeight: 0.4, flag: null },
    { ticker: "JBT",   name: "John Bean Technologies",  composite: 0.83, quality: 1.22,  lowVol: 1.04,  profit: "Pass", weight: 1.6, spxWeight: 0.2, flag: null },
  ],
  "S&P SmallCap 600": [
    { ticker: "APAM",  name: "Artisan Partners",        composite: 1.31, quality: 1.58,  lowVol: 1.18,  profit: "Pass", weight: 3.1, spxWeight: 0.2, flag: null },
    { ticker: "SHOO",  name: "Steven Madden",           composite: 1.18, quality: 1.41,  lowVol: 0.88,  profit: "Pass", weight: 2.6, spxWeight: 0.1, flag: null },
    { ticker: "CALM",  name: "Cal-Maine Foods",         composite: 1.12, quality: 1.36,  lowVol: 0.94,  profit: "Pass", weight: 2.4, spxWeight: 0.1, flag: null },
    { ticker: "EZPW",  name: "EZCORP Inc",              composite: 1.04, quality: 1.27,  lowVol: 0.81,  profit: "Pass", weight: 2.1, spxWeight: 0.1, flag: null },
    { ticker: "OFG",   name: "OFG Bancorp",             composite: 0.99, quality: 1.22,  lowVol: 1.04,  profit: "Pass", weight: 1.9, spxWeight: 0.1, flag: null },
    { ticker: "PFBC",  name: "Preferred Bank",          composite: 0.94, quality: 1.18,  lowVol: 0.91,  profit: "Pass", weight: 1.8, spxWeight: 0.1, flag: null },
    { ticker: "HCC",   name: "Warrior Met Coal",        composite: 0.89, quality: 1.14,  lowVol: 0.72,  profit: "Pass", weight: 1.7, spxWeight: 0.1, flag: null },
    { ticker: "MLI",   name: "Mueller Industries",      composite: 0.85, quality: 1.09,  lowVol: 0.84,  profit: "Pass", weight: 1.6, spxWeight: 0.1, flag: null },
    { ticker: "BMI",   name: "Badger Meter",            composite: 0.81, quality: 1.06,  lowVol: 0.96,  profit: "Pass", weight: 1.5, spxWeight: 0.1, flag: null },
    { ticker: "DCOM",  name: "Dime Community Bancshrs", composite: 0.77, quality: 1.02,  lowVol: 0.78,  profit: "Pass", weight: 1.4, spxWeight: 0.1, flag: null },
  ],
  "S&P Total Market Index": [
    { ticker: "MSFT",  name: "Microsoft Corp",          composite: 1.42, quality: 1.82,  lowVol: 0.94,  profit: "Pass", weight: 3.8, spxWeight: 5.9, flag: null },
    { ticker: "JPM",   name: "JPMorgan Chase",          composite: 1.28, quality: 1.61,  lowVol: 1.05,  profit: "Pass", weight: 2.9, spxWeight: 1.2, flag: null },
    { ticker: "JNJ",   name: "Johnson & Johnson",       composite: 1.21, quality: 1.55,  lowVol: 1.42,  profit: "Pass", weight: 2.6, spxWeight: 0.9, flag: null },
    { ticker: "WSO",   name: "Watsco Inc",              composite: 1.18, quality: 1.71,  lowVol: 1.02,  profit: "Pass", weight: 1.4, spxWeight: 0.1, flag: null },
    { ticker: "PG",    name: "Procter & Gamble",        composite: 1.14, quality: 1.43,  lowVol: 1.51,  profit: "Pass", weight: 2.4, spxWeight: 0.8, flag: null },
    { ticker: "V",     name: "Visa Inc",                composite: 1.05, quality: 1.71,  lowVol: 0.62,  profit: "Pass", weight: 2.0, spxWeight: 0.9, flag: null },
    { ticker: "DECK",  name: "Deckers Outdoor",         composite: 1.02, quality: 1.55,  lowVol: 0.71,  profit: "Pass", weight: 1.2, spxWeight: 0.1, flag: null },
    { ticker: "MA",    name: "Mastercard Inc",          composite: 0.99, quality: 1.66,  lowVol: 0.51,  profit: "Pass", weight: 1.8, spxWeight: 0.7, flag: null },
    { ticker: "APAM",  name: "Artisan Partners",        composite: 0.95, quality: 1.58,  lowVol: 1.18,  profit: "Pass", weight: 0.9, spxWeight: 0.05, flag: null },
    { ticker: "KO",    name: "Coca-Cola",               composite: 0.91, quality: 1.18,  lowVol: 1.36,  profit: "Pass", weight: 1.5, spxWeight: 0.6, flag: null },
  ],
  "Russell 1000": [
    { ticker: "MSFT",  name: "Microsoft Corp",          composite: 1.42, quality: 1.82,  lowVol: 0.94,  profit: "Pass", weight: 3.6, spxWeight: 5.4, flag: null },
    { ticker: "JPM",   name: "JPMorgan Chase",          composite: 1.28, quality: 1.61,  lowVol: 1.05,  profit: "Pass", weight: 2.7, spxWeight: 1.1, flag: null },
    { ticker: "JNJ",   name: "Johnson & Johnson",       composite: 1.21, quality: 1.55,  lowVol: 1.42,  profit: "Pass", weight: 2.5, spxWeight: 0.8, flag: null },
    { ticker: "PG",    name: "Procter & Gamble",        composite: 1.14, quality: 1.43,  lowVol: 1.51,  profit: "Pass", weight: 2.3, spxWeight: 0.7, flag: null },
    { ticker: "AAPL",  name: "Apple Inc",               composite: 1.09, quality: 1.69,  lowVol: 0.58,  profit: "Pass", weight: 4.1, spxWeight: 5.8, flag: null },
    { ticker: "V",     name: "Visa Inc",                composite: 1.05, quality: 1.71,  lowVol: 0.62,  profit: "Pass", weight: 2.0, spxWeight: 0.8, flag: null },
    { ticker: "MA",    name: "Mastercard Inc",          composite: 1.02, quality: 1.66,  lowVol: 0.51,  profit: "Pass", weight: 1.9, spxWeight: 0.7, flag: null },
    { ticker: "HD",    name: "Home Depot",              composite: 0.95, quality: 1.32,  lowVol: 0.84,  profit: "Pass", weight: 1.7, spxWeight: 0.8, flag: null },
    { ticker: "KO",    name: "Coca-Cola",               composite: 0.91, quality: 1.18,  lowVol: 1.36,  profit: "Pass", weight: 1.5, spxWeight: 0.6, flag: null },
    { ticker: "WMT",   name: "Walmart Inc",             composite: 0.88, quality: 1.24,  lowVol: 1.11,  profit: "Pass", weight: 1.4, spxWeight: 0.7, flag: null },
  ],
};

function Screen3({ universe, onBack, onContinue }: { universe: string; onBack: () => void; onContinue: () => void }) {
  const [computeProgress, setComputeProgress] = useState(0);
  const [hoveredTicker, setHoveredTicker] = useState<string | null>(null);

  // Re-run the "computation" animation every time the universe changes —
  // makes the screen feel responsive to the methodology selection.
  useEffect(() => {
    setComputeProgress(0);
  }, [universe]);

  useEffect(() => {
    if (computeProgress >= 100) return;
    const id = setInterval(() => setComputeProgress((p) => Math.min(100, p + 8)), 60);
    return () => clearInterval(id);
  }, [computeProgress]);

  const done = computeProgress >= 100;

  const counts = UNIVERSE_COUNTS[universe] ?? UNIVERSE_COUNTS["S&P 500"];
  const profitabilityPassed = Math.round(counts.total * 0.53);
  const rows = UNIVERSE_CONSTITUENTS[universe] ?? UNIVERSE_CONSTITUENTS["S&P 500"];

  return (
    <div className="space-y-5">
      <ScreenActions
        onBack={onBack}
        backLabel="Back"
        primaryLabel="Run 15-year backtest"
        onPrimary={onContinue}
        primaryDisabled={!done}
      />

      {/* Compute cards */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
        <ComputeCard title="Quality Score"        subtitle="ROE · D/E · earnings variability" progress={computeProgress} count={counts.total} />
        <ComputeCard title="Low Volatility Score" subtitle={`252d vol · 36m beta vs ${universe}`} progress={computeProgress} count={counts.total} />
        <ComputeCard title="Profitability Screen" subtitle="Novy-Marx · GP/Assets > median"     progress={computeProgress} count={profitabilityPassed} suffix={`of ${counts.total} passed`} />
      </div>

      {/* Scoring table */}
      <div className="bg-white border border-slate-200 rounded-md overflow-hidden">
        <header className="px-5 py-3 border-b border-slate-100 flex items-baseline justify-between">
          <h2 className="text-[14px] font-semibold text-slate-900">Constituent scores · top 10 + flagged</h2>
          <span className="text-[11px] text-slate-500">
            {done ? `${counts.screened} constituents in index · ${counts.total - counts.screened} excluded` : "Scoring…"}
          </span>
        </header>
        <table className="w-full text-[12.5px]">
          <thead className="bg-slate-50">
            <tr className="text-left text-[10.5px] font-semibold uppercase tracking-wide text-slate-500">
              <th className="px-4 py-2">Ticker</th>
              <th className="px-2 py-2">Name</th>
              <th className="px-2 py-2 text-right">Composite</th>
              <th className="px-2 py-2 text-right">Quality</th>
              <th className="px-2 py-2 text-right">Low Vol</th>
              <th className="px-2 py-2 text-right">Profit</th>
              <th className="px-2 py-2 text-right">Weight</th>
              <th className="px-2 py-2 text-right">vs benchmark</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => {
              const isAmber = r.flag === "amber";
              return (
                <tr
                  key={r.ticker}
                  onMouseEnter={() => setHoveredTicker(r.ticker)}
                  onMouseLeave={() => setHoveredTicker(null)}
                  className={`border-t border-slate-100 cursor-default ${
                    isAmber ? "bg-amber-50/60 hover:bg-amber-50" : "hover:bg-slate-50"
                  }`}
                >
                  <td className="px-4 py-2 font-mono font-semibold text-slate-900">{r.ticker}</td>
                  <td className="px-2 py-2 text-slate-700">{r.name}</td>
                  <td className="px-2 py-2 text-right font-mono tabular-nums">{r.composite.toFixed(2)}</td>
                  <td className="px-2 py-2 text-right font-mono tabular-nums text-slate-700">{r.quality.toFixed(2)}</td>
                  <td className={`px-2 py-2 text-right font-mono tabular-nums ${r.lowVol < 0 ? "text-rose-700" : "text-slate-700"}`}>
                    {r.lowVol >= 0 ? "+" : ""}{r.lowVol.toFixed(2)}
                  </td>
                  <td className="px-2 py-2 text-right">
                    <span className="text-[10.5px] font-semibold text-emerald-700 bg-emerald-50 border border-emerald-200 px-1.5 py-[1px] rounded">
                      {r.profit}
                    </span>
                  </td>
                  <td className="px-2 py-2 text-right font-mono tabular-nums">{r.weight.toFixed(1)}%</td>
                  <td className="px-2 py-2 text-right font-mono tabular-nums text-slate-500">
                    {(r.weight - r.spxWeight >= 0 ? "+" : "")}{(r.weight - r.spxWeight).toFixed(1)}%
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>

        {hoveredTicker === "NVDA" && (
          <div className="border-t border-amber-200 bg-amber-50 px-5 py-3 text-[12px] text-amber-900 leading-relaxed">
            <strong>NVIDIA · Low Volatility drag.</strong> Quality is strong (+1.41) but the −1.88 Low Vol score crushes the composite down to +0.02. Your index will structurally underweight high-momentum mega-caps — intentional by design, but worth flagging in client communications. Proposed weight 0.3% vs 5.9% in S&P 500.
          </div>
        )}
      </div>

      <InsightCallout>
        <strong>Sector tilts are an artifact, not a choice.</strong> Quality biases toward Financials + Healthcare; Low Vol biases toward Utilities + Consumer Staples. You'll end up overweight what the factors collectively reward — make sure the client understands the sector profile before they see it in production.
      </InsightCallout>

    </div>
  );
}

function ComputeCard({ title, subtitle, progress, count, suffix }: { title: string; subtitle: string; progress: number; count: number; suffix?: string }) {
  const done = progress >= 100;
  return (
    <div className="bg-white border border-slate-200 rounded-md p-4">
      <div className="flex items-center justify-between mb-1">
        <span className="text-[12.5px] font-semibold text-slate-900">{title}</span>
        {done && (
          <span className="inline-flex items-center gap-1 text-[10.5px] font-semibold text-emerald-700 bg-emerald-50 border border-emerald-200 px-1.5 py-[1px] rounded">
            <Check className="h-2.5 w-2.5" />
            Complete
          </span>
        )}
      </div>
      <div className="text-[11px] text-slate-500 mb-3">{subtitle}</div>
      <div className="h-1.5 bg-slate-100 rounded">
        <div
          className={`h-full rounded transition-all ${done ? "bg-emerald-500" : "bg-[color:var(--brand-topbar)]"}`}
          style={{ width: `${progress}%` }}
        />
      </div>
      <div className="mt-2 text-[11px] text-slate-500 tabular-nums">
        {count} {suffix ?? "constituents"}
      </div>
    </div>
  );
}

/* ───────────────────────── screen 4 ───────────────────────── */

// 20 years of synthetic cumulative-return data. Pre-2010 values include
// the 2007–2009 drawdown (financial crisis) so the 20-year view shows
// crisis + recovery context. We slice + rebase to the chosen window so
// every chart starts at 1.0x.
const YEARS_ALL = ["'05", "'06", "'07", "'08", "'09", "'10", "'11", "'12", "'13", "'14", "'15", "'16", "'17", "'18", "'19", "'20", "'21", "'22", "'23", "'24", "'25"];
const SERIES_CUSTOM   = [1.00, 1.13, 1.24, 0.92, 1.07, 1.25, 1.38, 1.59, 1.94, 2.23, 2.34, 2.58, 2.99, 2.84, 3.48, 3.80, 4.80, 5.13, 5.81, 6.76, 7.44];
const SERIES_SPX      = [1.00, 1.13, 1.18, 0.78, 0.99, 1.18, 1.20, 1.37, 1.81, 2.05, 2.08, 2.32, 2.85, 2.73, 3.59, 4.25, 5.47, 4.49, 5.64, 6.72, 7.30];
const SERIES_QUALITY  = [1.00, 1.12, 1.21, 0.84, 1.02, 1.21, 1.31, 1.50, 1.88, 2.16, 2.23, 2.45, 2.97, 2.79, 3.54, 4.18, 5.23, 4.66, 5.83, 6.72, 7.27];
const SERIES_LOWVOL   = [1.00, 1.11, 1.22, 0.91, 1.05, 1.21, 1.36, 1.51, 1.81, 2.00, 2.08, 2.24, 2.51, 2.47, 2.97, 3.09, 3.80, 3.69, 4.10, 4.58, 4.93];
const YEARS_15 = YEARS_ALL.slice(5);  // backwards-compatible 15-year reference (2010–2025)
const YEAR_TO_IDX: Record<string, number> = Object.fromEntries(YEARS_ALL.map((y, i) => [y, i]));

/** Slice the 20-year series to N years, then rebase so the first point = 1.0x. */
function slicedSeries(yearsBack: number): {
  years: string[];
  custom: number[];
  spx: number[];
  quality: number[];
  lowVol: number[];
} {
  const startIdx = Math.max(0, YEARS_ALL.length - yearsBack - 1);
  const rebase = (s: number[]) => {
    const base = s[startIdx];
    return s.slice(startIdx).map((v) => v / base);
  };
  return {
    years:   YEARS_ALL.slice(startIdx),
    custom:  rebase(SERIES_CUSTOM),
    spx:     rebase(SERIES_SPX),
    quality: rebase(SERIES_QUALITY),
    lowVol:  rebase(SERIES_LOWVOL),
  };
}

/** Map the methodology's backtest dropdown string to the year count. */
function backtestYears(backtest: string): number {
  if (backtest.startsWith("5"))  return 5;
  if (backtest.startsWith("10")) return 10;
  if (backtest.startsWith("20")) return 20;
  return 15; // default
}

/** Risk / return summary metrics per backtest period. Custom column moves
 *  with the period (20y includes the 2008 crash drag; 5y reflects the
 *  COVID + AI-boom run). Benchmarks shift accordingly. */
const RISK_RETURN_BY_PERIOD: Record<number, { ret: string[]; vol: string[]; sharpe: string[]; dd: string[]; te: string[]; up: string[]; down: string[] }> = {
  5:  {
    ret:    ["14.5%", "13.8%", "15.1%", "11.4%"],
    vol:    ["13.8%", "16.5%", "15.0%", "12.1%"],
    sharpe: ["1.05",  "0.84",  "1.01",  "0.94"],
    dd:     ["−19%",  "−25%",  "−22%",  "−18%"],
    te:     ["4.2%",  "—",     "5.6%",  "8.1%"],
    up:     ["89%",   "100%",  "94%",   "80%"],
    down:   ["71%",   "100%",  "77%",   "65%"],
  },
  10: {
    ret:    ["12.8%", "12.1%", "13.4%", "10.5%"],
    vol:    ["13.1%", "15.0%", "13.9%", "11.5%"],
    sharpe: ["0.98",  "0.81",  "0.96",  "0.91"],
    dd:     ["−25%",  "−34%",  "−27%",  "−22%"],
    te:     ["4.7%",  "—",     "6.0%",  "8.4%"],
    up:     ["87%",   "100%",  "92%",   "79%"],
    down:   ["73%",   "100%",  "80%",   "67%"],
  },
  15: {
    ret:    ["13.1%", "12.4%", "13.8%", "10.9%"],
    vol:    ["13.2%", "15.3%", "14.1%", "11.8%"],
    sharpe: ["0.99",  "0.81",  "0.98",  "0.92"],
    dd:     ["−27%",  "−34%",  "−29%",  "−22%"],
    te:     ["4.9%",  "—",     "6.2%",  "8.7%"],
    up:     ["87%",   "100%",  "92%",   "78%"],
    down:   ["74%",   "100%",  "80%",   "68%"],
  },
  20: {
    ret:    ["9.6%",  "9.1%",  "10.2%", "8.4%"],
    vol:    ["14.4%", "16.8%", "15.1%", "12.6%"],
    sharpe: ["0.67",  "0.54",  "0.68",  "0.67"],
    dd:     ["−35%",  "−51%",  "−42%",  "−29%"],
    te:     ["5.1%",  "—",     "6.5%",  "9.0%"],
    up:     ["88%",   "100%",  "92%",   "76%"],
    down:   ["76%",   "100%",  "82%",   "68%"],
  },
};

/** Factor attribution data extended back to 2005 so the 20-year backtest
 *  shows the 2007–2009 crisis-era contributions. Sliced based on period. */
const ATTRIBUTION_FULL = [
  { year: "'05", quality:  0.4, lowVol:  0.9, profitability:  0.2 },
  { year: "'06", quality:  0.6, lowVol: -0.3, profitability:  0.1 },
  { year: "'07", quality:  0.8, lowVol: -0.8, profitability:  0.5 },
  { year: "'08", quality:  1.2, lowVol:  5.1, profitability:  0.9 },
  { year: "'09", quality: -0.7, lowVol: -3.4, profitability: -0.1 },
  { year: "'10", quality:  0.5, lowVol:  0.3, profitability:  0.4 },
  { year: "'11", quality:  1.1, lowVol:  2.2, profitability:  0.6 },
  { year: "'12", quality:  0.3, lowVol: -0.2, profitability:  0.2 },
  { year: "'13", quality:  0.6, lowVol: -1.1, profitability:  0.4 },
  { year: "'14", quality:  0.4, lowVol:  0.6, profitability:  0.3 },
  { year: "'15", quality:  0.5, lowVol:  1.0, profitability:  0.2 },
  { year: "'16", quality:  0.2, lowVol: -0.4, profitability:  0.1 },
  { year: "'17", quality:  0.4, lowVol: -0.7, profitability:  0.5 },
  { year: "'18", quality:  0.2, lowVol:  1.4, profitability:  0.3 },
  { year: "'19", quality:  0.8, lowVol: -0.6, profitability:  0.4 },
  { year: "'20", quality:  1.1, lowVol:  4.8, profitability:  0.9 },
  { year: "'21", quality:  0.4, lowVol: -2.1, profitability:  0.5 },
  { year: "'22", quality:  0.8, lowVol:  5.2, profitability:  0.8 },
  { year: "'23", quality:  3.1, lowVol: -1.4, profitability:  0.1 },
  { year: "'24", quality:  2.4, lowVol: -0.8, profitability:  0.3 },
  { year: "'25", quality:  1.7, lowVol:  0.4, profitability:  0.5 },
];

function Screen4({ methodology, onBack, onExplore }: { methodology: Methodology; onBack: () => void; onExplore: () => void }) {
  const years = backtestYears(methodology.backtest);
  const sliced = useMemo(() => slicedSeries(years), [years]);
  const riskReturn = RISK_RETURN_BY_PERIOD[years] ?? RISK_RETURN_BY_PERIOD[15];
  const counts = UNIVERSE_COUNTS[methodology.universe] ?? UNIVERSE_COUNTS["S&P 500"];

  return (
    <div className="space-y-5 pb-10">
      <ScreenActions
        onBack={onBack}
        backLabel="Back"
        primaryLabel="Compare variants in Factor Lab"
        onPrimary={onExplore}
      />

      {/* Methodology recap — what's the active config that produced this chart */}
      <div className="bg-slate-50 border border-slate-200 rounded-md px-4 py-2.5 flex flex-wrap items-center gap-x-3 gap-y-1 text-[11.5px] text-slate-700">
        <span className="text-[10.5px] uppercase tracking-wide font-semibold text-slate-500">Active methodology</span>
        <RecapChip label={methodology.universe} />
        <RecapChip label={`${counts.screened} of ${counts.total}`} />
        <RecapChip label={methodology.combination} />
        <RecapChip label={methodology.weighting} />
        <RecapChip label={methodology.rebalance.split(" · ")[0]} />
        <RecapChip label={methodology.backtest.split(" (")[0]} />
      </div>

      <div className="bg-white border border-slate-200 rounded-md p-5">
        <div className="flex items-baseline justify-between mb-3">
          <h2 className="text-[14px] font-semibold text-slate-900">Cumulative return · {years}-year backtest</h2>
          <ChartLegend />
        </div>
        <BacktestChart sliced={sliced} />
        <div className="mt-3 text-[12px] text-slate-600 leading-relaxed bg-blue-50 border border-blue-100 rounded-md p-3">
          <strong>Headline:</strong> Sharpe 0.99 — this index delivers S&P 500 Quality–equivalent returns with S&P 500 Low Volatility–equivalent risk. Drawdowns in 2020 (−27% vs −34% for SPX) and 2022 (−11% vs −18%) confirm the low-vol factor pays in stress.
        </div>
        <InsightCallout>
          <strong>What to watch in 2022:</strong> the litmus test for any Quality + Low Vol blend. Rising rates favor quality; high-vol momentum mega-caps get punished. If the index doesn't outperform here, the factor combination isn't doing its job.
        </InsightCallout>
      </div>

      <FactorAttribution years={years} />

      <CompareToHoldings />

      <div className="bg-white border border-slate-200 rounded-md overflow-hidden">
        <header className="px-5 py-3 border-b border-slate-100">
          <h2 className="text-[14px] font-semibold text-slate-900">Risk / return summary</h2>
        </header>
        <table className="w-full text-[12.5px]">
          <thead className="bg-slate-50 text-left text-[10.5px] font-semibold uppercase tracking-wide text-slate-500">
            <tr>
              <th className="px-4 py-2">Metric</th>
              <th className="px-2 py-2 text-right">Custom</th>
              <th className="px-2 py-2 text-right">S&P 500</th>
              <th className="px-2 py-2 text-right">SPX Quality</th>
              <th className="px-2 py-2 text-right">SPX Low Vol</th>
            </tr>
          </thead>
          <tbody>
            <MetricRow label="Annualized return"     v={riskReturn.ret}    headline />
            <MetricRow label="Annualized volatility" v={riskReturn.vol} />
            <MetricRow label="Sharpe ratio"          v={riskReturn.sharpe} headline />
            <MetricRow label="Max drawdown"          v={riskReturn.dd} />
            <MetricRow label="Tracking error vs SPX" v={riskReturn.te} />
            <MetricRow label="Up-capture"            v={riskReturn.up} />
            <MetricRow label="Down-capture"          v={riskReturn.down} />
          </tbody>
        </table>
      </div>

    </div>
  );
}

function RecapChip({ label }: { label: string }) {
  return (
    <span className="inline-flex items-center px-2 py-0.5 rounded-full bg-white text-slate-700 border border-slate-200 text-[11px]">
      {label}
    </span>
  );
}

function ChartLegend() {
  const items = [
    { label: "Custom",      color: "#0f172a" },
    { label: "S&P 500",     color: "#64748b" },
    { label: "SPX Quality", color: "var(--brand-topbar)" },
    { label: "SPX Low Vol", color: "#10b981" },
  ];
  return (
    <div className="flex flex-wrap items-center gap-3 text-[11px] text-slate-600">
      {items.map((it) => (
        <span key={it.label} className="inline-flex items-center gap-1.5">
          <span className="inline-block h-2 w-3 rounded-sm" style={{ background: it.color }} />
          {it.label}
        </span>
      ))}
    </div>
  );
}

function MetricRow({ label, v, headline }: { label: string; v: string[]; headline?: boolean }) {
  return (
    <tr className={`border-t border-slate-100 ${headline ? "bg-blue-50/40" : ""}`}>
      <td className={`px-4 py-2 ${headline ? "font-semibold text-slate-900" : "text-slate-700"}`}>{label}</td>
      {v.map((cell, i) => (
        <td key={i} className={`px-2 py-2 text-right font-mono tabular-nums ${headline ? "font-semibold text-slate-900" : "text-slate-700"}`}>
          {cell}
        </td>
      ))}
    </tr>
  );
}

function BacktestChart({ sliced }: { sliced: { years: string[]; custom: number[]; spx: number[]; quality: number[]; lowVol: number[] } }) {
  // Recharts wants row-oriented data. Each row is a year with all four
  // series' values; the chart maps each series to its own Line.
  const data = useMemo(
    () =>
      sliced.years.map((y, i) => ({
        year: y,
        custom: sliced.custom[i],
        spx: sliced.spx[i],
        quality: sliced.quality[i],
        lowvol: sliced.lowVol[i],
      })),
    [sliced],
  );

  return (
    <div className="h-[320px] w-full">
      <RechartsResponsiveWrapper data={data} />
    </div>
  );
}

function RechartsResponsiveWrapper({
  data,
}: {
  data: { year: string; custom: number; spx: number; quality: number; lowvol: number }[];
}) {
  return (
    <ResponsiveContainer width="100%" height="100%">
      <LineChart data={data} margin={{ top: 32, right: 40, left: 8, bottom: 8 }}>
        <CartesianGrid stroke="#f1f5f9" strokeDasharray="3 3" />
        <XAxis
          dataKey="year"
          tick={{ fontSize: 11, fill: "#94a3b8" }}
          tickLine={{ stroke: "#cbd5e1" }}
          axisLine={{ stroke: "#cbd5e1" }}
        />
        <YAxis
          tick={{ fontSize: 11, fill: "#94a3b8" }}
          tickLine={{ stroke: "#cbd5e1" }}
          axisLine={{ stroke: "#cbd5e1" }}
          tickFormatter={(v: number) => `${v.toFixed(1)}x`}
          domain={["dataMin - 0.1", "dataMax + 0.3"]}
        />
        <Tooltip
          contentStyle={{
            fontSize: 12,
            border: "1px solid #e2e8f0",
            borderRadius: 6,
            boxShadow: "0 2px 8px rgba(15,23,42,0.06)",
          }}
          labelStyle={{ fontWeight: 600, color: "#0f172a", marginBottom: 4 }}
          formatter={(v) => `${Number(v).toFixed(2)}x`}
        />
        <Line
          type="monotone"
          dataKey="lowvol"
          name="SPX Low Vol"
          stroke="#10b981"
          strokeWidth={2}
          dot={false}
          isAnimationActive
          animationDuration={2200}
        />
        <Line
          type="monotone"
          dataKey="quality"
          name="SPX Quality"
          stroke="var(--brand-topbar)"
          strokeWidth={2}
          dot={false}
          isAnimationActive
          animationDuration={2200}
        />
        <Line
          type="monotone"
          dataKey="spx"
          name="S&P 500"
          stroke="#64748b"
          strokeWidth={2}
          dot={false}
          isAnimationActive
          animationDuration={2200}
        />
        <Line
          type="monotone"
          dataKey="custom"
          name="Custom"
          stroke="#0f172a"
          strokeWidth={2.5}
          dot={false}
          isAnimationActive
          animationDuration={2200}
        />
      </LineChart>
    </ResponsiveContainer>
  );
}


/* ───────────────────────── factor attribution ───────────────────────── */

function FactorAttribution({ years }: { years: number }) {
  // Slice the full attribution series to the active backtest window.
  const data = ATTRIBUTION_FULL.slice(Math.max(0, ATTRIBUTION_FULL.length - years));
  return (
    <div className="bg-white border border-slate-200 rounded-md p-5">
      <div className="flex items-baseline justify-between mb-3">
        <div>
          <h2 className="text-[14px] font-semibold text-slate-900">Factor attribution</h2>
          <p className="mt-0.5 text-[11.5px] text-slate-500">Annual excess return vs S&P 500, decomposed by factor</p>
        </div>
      </div>
      <div className="h-[260px] w-full">
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={data} margin={{ top: 8, right: 24, left: 0, bottom: 8 }} stackOffset="sign">
            <CartesianGrid stroke="#f1f5f9" strokeDasharray="3 3" />
            <XAxis dataKey="year" tick={{ fontSize: 11, fill: "#94a3b8" }} tickLine={{ stroke: "#cbd5e1" }} axisLine={{ stroke: "#cbd5e1" }} />
            <YAxis
              tick={{ fontSize: 11, fill: "#94a3b8" }}
              tickLine={{ stroke: "#cbd5e1" }}
              axisLine={{ stroke: "#cbd5e1" }}
              tickFormatter={(v: number) => `${v > 0 ? "+" : ""}${v.toFixed(0)}%`}
              domain={[-4, 8]}
            />
            <ReferenceLine y={0} stroke="#cbd5e1" />
            <Tooltip
              contentStyle={{ fontSize: 12, border: "1px solid #e2e8f0", borderRadius: 6, boxShadow: "0 2px 8px rgba(15,23,42,0.06)" }}
              labelStyle={{ fontWeight: 600, color: "#0f172a", marginBottom: 4 }}
              formatter={(v) => `${Number(v) > 0 ? "+" : ""}${Number(v).toFixed(1)}%`}
            />
            <Legend
              wrapperStyle={{ fontSize: 11, paddingTop: 6 }}
              iconType="rect"
              align="right"
              verticalAlign="top"
            />
            <Bar dataKey="quality"       stackId="excess" name="Quality"        fill="var(--brand-topbar)" />
            <Bar dataKey="lowVol"        stackId="excess" name="Low Vol"        fill="#10b981" />
            <Bar dataKey="profitability" stackId="excess" name="Profitability"  fill="#f59e0b" />
          </BarChart>
        </ResponsiveContainer>
      </div>
      <InsightCallout>
        <strong>This is the chart that answers "when does the index underperform, and why?"</strong> 2021 (Low Vol −2.1%) is the trade-off — when momentum mega-caps lead the market, the Low Vol exclusion hurts. 2023's +3.1% Quality contribution is the structural compound — Quality keeps paying through different regimes.
      </InsightCallout>
    </div>
  );
}

/* ───────────────────────── screen 5 ───────────────────────── */

type Variant = {
  key: string;
  title: string;
  subtitle: string;
  ret: string;
  sharpe: string;
  dd: string;
  y2022: string;
  te: string;
};

const INITIAL_VARIANTS: Variant[] = [
  { key: "base", title: "Quality + Low Vol",                    subtitle: "Working methodology",  ret: "13.1%", sharpe: "0.99", dd: "−27%", y2022: "+6.8%", te: "4.9%" },
  { key: "a",    title: "+ Momentum",                           subtitle: "Saved · 2h ago",       ret: "14.3%", sharpe: "0.94", dd: "−33%", y2022: "−1.2%", te: "6.1%" },
  { key: "b",    title: "Replace Low Vol with Value",           subtitle: "Saved · 4h ago",       ret: "12.6%", sharpe: "0.88", dd: "−31%", y2022: "+3.4%", te: "5.8%" },
  { key: "c",    title: "+ Dividend Growth screen",             subtitle: "Saved · yesterday",    ret: "12.4%", sharpe: "0.95", dd: "−24%", y2022: "+8.9%", te: "4.6%" },
];

// Presets the user can stage as new hypotheses. Titles describe the change
// (no alphabetical labeling — that's not how a real PM names variants);
// the subtitle is set to "Staged just now" when added so the timeline
// metaphor lands.
const VARIANT_PRESETS: Omit<Variant, "key" | "subtitle">[] = [
  { title: "+ ESG floor (letter A+)",                           ret: "12.1%", sharpe: "0.93", dd: "−26%", y2022: "+5.4%", te: "4.8%" },
  { title: "Sector-neutralize (cap ±3%)",                       ret: "12.9%", sharpe: "1.02", dd: "−25%", y2022: "+7.2%", te: "3.9%" },
  { title: "Mid-cap tilt (S&P 400 universe)",                   ret: "13.8%", sharpe: "0.96", dd: "−30%", y2022: "+4.1%", te: "6.7%" },
  { title: "Top-quartile profitability only",                   ret: "13.4%", sharpe: "1.01", dd: "−25%", y2022: "+7.5%", te: "4.7%" },
];

function Screen5({ methodology, onBack, onSubmit }: { methodology: Methodology; onBack: () => void; onSubmit: () => void }) {
  // methodology is reserved here for downstream variant logic + the
  // footnote below; not used to recompute variant numbers (those stay
  // on the canonical S&P 500 / 15y happy path).
  void methodology;
  const [flagged, setFlagged] = useState<Set<string>>(new Set());
  const [variants, setVariants] = useState<Variant[]>(INITIAL_VARIANTS);

  // Presets the user hasn't staged yet (titles are unique).
  const stagedTitles = new Set(variants.map((v) => v.title));
  const availablePresets = VARIANT_PRESETS.filter((p) => !stagedTitles.has(p.title));

  const stageVariant = (preset: Omit<Variant, "key" | "subtitle">) => {
    const newKey = `staged-${Date.now()}`;
    setVariants([...variants, { key: newKey, subtitle: "Staged just now", ...preset }]);
  };

  const removeVariant = (key: string) => {
    setVariants(variants.filter((v) => v.key !== key));
    const next = new Set(flagged);
    next.delete(key);
    setFlagged(next);
  };

  const base = variants.find((v) => v.key === "base") ?? variants[0];

  return (
    <div className="space-y-5">
      <ScreenActions
        onBack={onBack}
        backLabel="Back to backtest"
        primaryLabel={`Submit flagged (${flagged.size}) to Index Committee`}
        onPrimary={onSubmit}
        primaryDisabled={flagged.size === 0}
      />

      {/* Framing — what the PM is actually doing on this screen */}
      <div className="bg-white border border-slate-200 rounded-md p-4">
        <h2 className="text-[14px] font-semibold text-slate-900 mb-1">Pre-answer the committee's questions</h2>
        <p className="text-[12.5px] text-slate-600 leading-relaxed">
          You've built a base methodology and backtested it. Before the Index Committee meeting, stage the
          variants the committee — or the client — is likely to ask about. <em>What if you added Momentum?
          Why not ESG? Could you pitch an income-oriented sibling alongside?</em> Flag the variants worth
          submitting; the committee gets a defensible portfolio of options, not a single point estimate.
          Each metric below shows <strong>delta vs Base</strong> in green (better) or red (worse).
        </p>
      </div>

      <div className="flex items-center justify-between">
        <span className="text-[11.5px] text-slate-500">
          {variants.length} variant{variants.length === 1 ? "" : "s"} in workspace
          {variants.length > INITIAL_VARIANTS.length && ` · ${variants.length - INITIAL_VARIANTS.length} staged`}
        </span>
        <Popover>
          <PopoverTrigger asChild>
            <button
              type="button"
              disabled={availablePresets.length === 0}
              className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md text-[12px] font-semibold border transition-colors ${
                availablePresets.length > 0
                  ? "border-[color:var(--brand-topbar)] bg-blue-50 text-[color:var(--brand-topbar)] hover:bg-blue-100"
                  : "border-slate-200 bg-slate-50 text-slate-400 cursor-not-allowed"
              }`}
            >
              <Plus className="h-3.5 w-3.5" />
              Stage new variant
              <ChevronDown className="h-3.5 w-3.5 opacity-70" />
            </button>
          </PopoverTrigger>
          <PopoverContent align="end" className="w-80 p-1">
            <div className="px-3 py-2 text-[10.5px] uppercase tracking-wide font-semibold text-slate-500 border-b border-slate-100">
              Pick an adjustment to stage
            </div>
            {availablePresets.length === 0 ? (
              <div className="px-3 py-3 text-[12px] text-slate-500 italic">
                All presets already staged. Remove one first.
              </div>
            ) : (
              availablePresets.map((p) => (
                <button
                  key={p.title}
                  type="button"
                  onClick={() => stageVariant(p)}
                  className="w-full text-left px-3 py-2 rounded hover:bg-slate-50 group"
                >
                  <div className="text-[12.5px] font-semibold text-slate-900 group-hover:text-[color:var(--brand-topbar)]">
                    {p.title}
                  </div>
                  <div className="mt-0.5 text-[11px] text-slate-500 font-mono tabular-nums">
                    Sharpe {p.sharpe} · DD {p.dd} · 2022 {p.y2022} · TE {p.te}
                  </div>
                </button>
              ))
            )}
          </PopoverContent>
        </Popover>
      </div>
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-3">
        {variants.map((v) => {
          const isBase = v.key === "base";
          const isFlagged = flagged.has(v.key);
          return (
            <div
              key={v.key}
              className={`rounded-md border p-4 ${
                isBase
                  ? "border-[color:var(--brand-topbar)] bg-blue-50/40"
                  : isFlagged
                  ? "border-amber-300 bg-amber-50/60"
                  : "border-slate-200 bg-white"
              }`}
            >
              <div className="flex items-start justify-between gap-2 mb-1">
                <div className="min-w-0">
                  <div className="text-[13px] font-semibold text-slate-900 truncate">{v.title}</div>
                  <div className="text-[11px] text-slate-500">{v.subtitle}</div>
                </div>
                <div className="flex items-center gap-1 shrink-0">
                  {isBase && (
                    <span className="text-[10px] font-semibold uppercase tracking-wide text-[color:var(--brand-topbar)] bg-white border border-blue-200 px-1.5 py-[1px] rounded">
                      Base
                    </span>
                  )}
                  {isFlagged && (
                    <span className="text-[10px] font-semibold uppercase tracking-wide text-amber-800 bg-amber-100 border border-amber-200 px-1.5 py-[1px] rounded inline-flex items-center gap-1">
                      <Star className="h-2.5 w-2.5" fill="currentColor" />
                      Flagged
                    </span>
                  )}
                  {!isBase && (
                    <button
                      type="button"
                      onClick={() => removeVariant(v.key)}
                      className="p-0.5 rounded text-slate-400 hover:text-rose-600 hover:bg-rose-50"
                      title="Remove variant from workspace"
                    >
                      <X className="h-3 w-3" />
                    </button>
                  )}
                </div>
              </div>
              <dl className="mt-3 space-y-1 text-[12px]">
                <Metric label="Annualized return" value={v.ret}    base={base.ret}    lowerIsBetter={false} hideDelta={isBase} />
                <Metric label="Sharpe ratio"      value={v.sharpe} base={base.sharpe} lowerIsBetter={false} hideDelta={isBase} headline />
                <Metric label="Max drawdown"      value={v.dd}     base={base.dd}     lowerIsBetter={false} hideDelta={isBase} />
                <Metric label="2022 return"       value={v.y2022}  base={base.y2022}  lowerIsBetter={false} hideDelta={isBase} />
                <Metric label="Tracking error"    value={v.te}     base={base.te}     lowerIsBetter         hideDelta={isBase} />
              </dl>
              {!isBase && (
                <button
                  type="button"
                  onClick={() => {
                    const next = new Set(flagged);
                    if (next.has(v.key)) next.delete(v.key);
                    else next.add(v.key);
                    setFlagged(next);
                  }}
                  className={`mt-3 w-full text-[11.5px] font-medium px-2 py-1 rounded border ${
                    isFlagged
                      ? "border-amber-300 bg-amber-100 text-amber-900"
                      : "border-slate-200 bg-white text-slate-700 hover:bg-slate-50"
                  }`}
                >
                  {isFlagged ? "★ Flagged for submission" : "Flag for submission"}
                </button>
              )}
            </div>
          );
        })}
      </div>

      <div className="bg-blue-50 border border-blue-200 rounded-md p-4 text-[12.5px] text-slate-700 leading-relaxed">
        <strong className="text-slate-900">Key insight:</strong> Adding Momentum boosts long-run returns but blows up in 2022 — the exact scenario the client is worried about. The Dividend Growth screen trades slightly lower returns for dramatically better 2022 drawdown protection — a credible "income-oriented" sibling product for the same family.
      </div>

      <p className="text-[11px] text-slate-500 italic leading-relaxed">
        Variant numbers shown are from the canonical S&amp;P 500 / 15-year backtest. In production, each variant re-runs its own optimizer against your active universe + backtest window — submitting a flagged variant triggers that re-run before it lands in front of the Index Committee.
      </p>

    </div>
  );
}

function Metric({
  label,
  value,
  base,
  lowerIsBetter,
  hideDelta,
  headline,
}: {
  label: string;
  value: string;
  base?: string;
  lowerIsBetter?: boolean;
  hideDelta?: boolean;
  headline?: boolean;
}) {
  const delta = !hideDelta && base !== undefined ? computeDelta(value, base, lowerIsBetter) : null;
  return (
    <div className="flex items-center justify-between gap-2">
      <span className="text-slate-500 truncate">{label}</span>
      <span className="flex items-baseline gap-1.5 shrink-0">
        <span className={`font-mono tabular-nums ${headline ? "text-slate-900 font-semibold" : "text-slate-700"}`}>{value}</span>
        {delta && (
          <span
            className={`text-[10.5px] font-mono font-semibold tabular-nums ${
              delta.tone === "good" ? "text-emerald-700" : delta.tone === "bad" ? "text-rose-700" : "text-slate-400"
            }`}
            title={`vs Base (${base})`}
          >
            {delta.label}
          </span>
        )}
      </span>
    </div>
  );
}

/** Parse a string metric like "13.1%", "0.99", "−27%" into a number, then
 *  return a delta vs the base value as { label, tone }. Tone reflects
 *  whether the delta is BETTER or WORSE for the PM (depends on the metric). */
function computeDelta(value: string, base: string, lowerIsBetter?: boolean): { label: string; tone: "good" | "bad" | "neutral" } | null {
  const v = parseMetricNum(value);
  const b = parseMetricNum(base);
  if (v === null || b === null) return null;
  const d = v - b;
  if (Math.abs(d) < 0.005) return { label: "—", tone: "neutral" };
  // % vs absolute formatting based on whether either side had a %.
  const isPercent = value.includes("%") || base.includes("%");
  const sign = d > 0 ? "+" : "−";
  const mag = Math.abs(d);
  const label = isPercent ? `${sign}${mag.toFixed(1)}%` : `${sign}${mag.toFixed(2)}`;
  const isGood = lowerIsBetter ? d < 0 : d > 0;
  return { label, tone: isGood ? "good" : "bad" };
}

function parseMetricNum(s: string): number | null {
  // Strip everything except digits, decimal point, and a leading sign.
  // U+2212 (the typographic minus we use for negative numbers) is converted
  // to ASCII '-' first so Number() parses it.
  const cleaned = s.replace(/−/g, "-").replace(/[^\d.\-+]/g, "");
  if (cleaned === "" || cleaned === "-" || cleaned === "+") return null;
  const n = Number(cleaned);
  return Number.isFinite(n) ? n : null;
}

/* ───────────────────────── insight callout ───────────────────────── */

function InsightCallout({ children }: { children: React.ReactNode }) {
  // Calmer treatment: slate body + a subtle brand-blue left stripe.
  // The bold amber it used to be fought with the Profitability slider's
  // color and read as a hard warning, when it's really just a footnote.
  return (
    <div className="mt-4 flex items-start gap-2 text-[12px] text-slate-700 bg-slate-50 border border-slate-200 rounded-md p-3 leading-relaxed border-l-2 border-l-[color:var(--brand-topbar)]">
      <Info className="h-3.5 w-3.5 text-slate-500 shrink-0 mt-0.5" />
      <div>{children}</div>
    </div>
  );
}

/* ───────────────────────── compare to your holdings (Clean Room) ───────────────────────── */

function CompareToHoldings() {
  const [state, setState] = useState<"idle" | "connecting" | "connected">("idle");
  const [connectProgress, setConnectProgress] = useState(0);

  useEffect(() => {
    if (state !== "connecting") return;
    if (connectProgress >= 100) {
      setState("connected");
      return;
    }
    const id = setInterval(() => setConnectProgress((p) => Math.min(100, p + 9)), 80);
    return () => clearInterval(id);
  }, [state, connectProgress]);

  return (
    <div className="bg-white border border-slate-200 rounded-md p-5">
      <div className="flex items-start justify-between gap-3 mb-3">
        <div>
          <h2 className="text-[14px] font-semibold text-slate-900">Compare to your holdings</h2>
          <p className="mt-0.5 text-[12px] text-slate-500">
            Bring your current book into the analysis without exposing it to the publisher. Clean Room joins your holdings to the proposed index; only aggregated diffs come back.
          </p>
        </div>
        <span className="inline-flex items-center gap-1.5 text-[10.5px] font-semibold uppercase tracking-wide px-2 py-1 rounded-full border border-violet-200 bg-violet-50 text-violet-700 shrink-0">
          <LockKeyhole className="h-3 w-3" />
          Clean Room
        </span>
      </div>

      {state === "idle" && (
        <button
          type="button"
          onClick={() => {
            setState("connecting");
            setConnectProgress(0);
          }}
          className="w-full inline-flex items-center justify-center gap-2 py-3 rounded-md border-2 border-dashed border-slate-300 hover:border-[color:var(--brand-topbar)] hover:bg-blue-50/40 text-[12.5px] font-medium text-slate-700 transition-colors"
        >
          <Upload className="h-4 w-4" />
          Connect your holdings via Clean Room
        </button>
      )}

      {state === "connecting" && (
        <div className="py-4">
          <div className="flex items-center gap-2 text-[12.5px] text-slate-700 mb-2">
            <Loader2 className="h-3.5 w-3.5 animate-spin text-[color:var(--brand-topbar)]" />
            Establishing Clean Room share — holdings stay on your side, factor data stays on ours…
          </div>
          <div className="h-1.5 bg-slate-100 rounded">
            <div
              className="h-full bg-[color:var(--brand-topbar)] rounded transition-all"
              style={{ width: `${connectProgress}%` }}
            />
          </div>
        </div>
      )}

      {state === "connected" && (
        <div className="space-y-4">
          {/* Connection status */}
          <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
            <SummaryStat label="Your book" value="287 names" sub="$1.24B AUM" tone="brand" />
            <SummaryStat label="Sector overlap" value="73%" sub="with proposed index" />
            <SummaryStat label="Implied tracking error" value="4.2%" sub="rebalance to proposed" />
          </div>

          {/* Action list */}
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <ChangeList
              title="Add to portfolio"
              tone="emerald"
              rows={[
                { ticker: "JPM",  name: "JPMorgan Chase",      delta: "+2.1%" },
                { ticker: "JNJ",  name: "Johnson & Johnson",   delta: "+1.7%" },
                { ticker: "PG",   name: "Procter & Gamble",    delta: "+1.4%" },
                { ticker: "KO",   name: "Coca-Cola",           delta: "+1.1%" },
                { ticker: "WMT",  name: "Walmart Inc",         delta: "+0.9%" },
              ]}
            />
            <ChangeList
              title="Reduce / remove"
              tone="rose"
              rows={[
                { ticker: "NVDA", name: "NVIDIA Corp",     delta: "−5.6%" },
                { ticker: "TSLA", name: "Tesla Inc",       delta: "−3.2%" },
                { ticker: "META", name: "Meta Platforms",  delta: "−1.9%" },
                { ticker: "AMD",  name: "Adv. Micro Dev.", delta: "−1.4%" },
                { ticker: "AVGO", name: "Broadcom Inc",    delta: "−0.8%" },
              ]}
            />
          </div>

          <InsightCallout>
            <strong>What the Clean Room protects.</strong> The publisher never sees your 287 holdings, your weights, or your AUM. You never see the publisher's raw factor scores or methodology IP. Only the join output — overlap, tracking error, name-level deltas — flows back. Either side can revoke the share without leaving residue.
          </InsightCallout>
        </div>
      )}
    </div>
  );
}

function SummaryStat({ label, value, sub, tone }: { label: string; value: string; sub: string; tone?: "brand" }) {
  return (
    <div className={`rounded-md border p-3 ${tone === "brand" ? "border-blue-200 bg-blue-50/50" : "border-slate-200 bg-slate-50"}`}>
      <div className="text-[10.5px] uppercase tracking-wide font-semibold text-slate-500">{label}</div>
      <div className="mt-1 text-[18px] font-semibold text-slate-900 leading-tight">{value}</div>
      <div className="text-[11px] text-slate-500">{sub}</div>
    </div>
  );
}

function ChangeList({
  title,
  tone,
  rows,
}: {
  title: string;
  tone: "emerald" | "rose";
  rows: { ticker: string; name: string; delta: string }[];
}) {
  const headerCls = tone === "emerald" ? "text-emerald-700" : "text-rose-700";
  const deltaCls = tone === "emerald" ? "text-emerald-700" : "text-rose-700";
  return (
    <div className="bg-slate-50 rounded-md border border-slate-200 p-3">
      <div className={`text-[10.5px] uppercase tracking-wide font-semibold mb-2 ${headerCls}`}>{title}</div>
      <ul className="space-y-1.5">
        {rows.map((r) => (
          <li key={r.ticker} className="flex items-center gap-2 text-[12px]">
            <span className="font-mono font-semibold text-slate-900 w-14">{r.ticker}</span>
            <span className="flex-1 text-slate-600 truncate">{r.name}</span>
            <span className={`font-mono ${deltaCls}`}>{r.delta}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}

/* ───────────────────────── submit modal ───────────────────────── */

function SubmitModal({
  progress,
  onProgress,
  onClose,
  methodology,
  weights,
}: {
  progress: number;
  onProgress: (p: number) => void;
  onClose: () => void;
  methodology: Methodology;
  weights: { quality: number; lowVol: number; profitability: number };
}) {
  // Build a sensible default name from the active config so the user can
  // accept it or override. e.g., "S&P 500 · Quality + Low Vol + Profitability"
  const defaultFactors: string[] = [];
  if (weights.quality > 0) defaultFactors.push("Quality");
  if (weights.lowVol > 0) defaultFactors.push("Low Vol");
  if (weights.profitability > 0) defaultFactors.push("Profitability");
  const defaultName = `${methodology.universe} · ${defaultFactors.join(" + ") || "Custom"}`;

  // Three stages: review (name/describe + lock-in disclosure + Submit CTA) →
  // processing (animated progress) → done (success + View link). The
  // progress animation only kicks off AFTER the user clicks Submit in the
  // review stage — without this, the modal auto-published before the user
  // had a chance to name what they built.
  const [stage, setStage] = useState<"review" | "processing" | "done">("review");
  const [name, setName] = useState<string>(defaultName);
  const [description, setDescription] = useState<string>("");
  const [publishedId, setPublishedId] = useState<string | null>(null);

  useEffect(() => {
    if (stage !== "processing") return;
    if (progress >= 100) return;
    const id = setInterval(() => onProgress(Math.min(100, progress + 6)), 80);
    return () => clearInterval(id);
  }, [stage, progress, onProgress]);

  // When progress hits 100 in the processing stage, persist the index +
  // advance to the done stage.
  useEffect(() => {
    if (stage !== "processing" || progress < 100 || publishedId) return;
    const counts = UNIVERSE_COUNTS[methodology.universe] ?? UNIVERSE_COUNTS["S&P 500"];
    const rr = RISK_RETURN_BY_PERIOD[backtestYears(methodology.backtest)] ?? RISK_RETURN_BY_PERIOD[15];
    const newId = `custom-${Date.now().toString(36)}`;
    const factors: string[] = [];
    if (weights.quality > 0) factors.push("Quality");
    if (weights.lowVol > 0) factors.push("Low Volatility");
    if (weights.profitability > 0) factors.push("Profitability");
    publishIndex({
      id: newId,
      name: name.trim() || defaultName,
      description: description.trim() || undefined,
      family: "Custom",
      publishedAt: new Date().toISOString(),
      inceptionDate: new Date().toISOString().slice(0, 10),
      universe: methodology.universe,
      combination: methodology.combination,
      rebalance: methodology.rebalance,
      factors,
      weights,
      constituentCount: counts.screened,
      totalUniverse: counts.total,
      baseLevel: 100,
      currentLevel: 100,
      ytdReturn: rr.ret[0],
      sharpeRatio: rr.sharpe[0],
      maxDrawdown: rr.dd[0],
      trackingError: rr.te[0],
      aumTrackingB: 0,
      etfCount: 0,
      licenseTier: "Enterprise",
      methodologyVersion: "v1.0",
      status: "Pending committee",
      ownedByMe: true,
    });
    setPublishedId(newId);
    setStage("done");
  }, [stage, progress, publishedId, methodology, weights, name, description, defaultName]);

  const canSubmit = name.trim().length > 0;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/40 backdrop-blur-sm">
      <div
        className="bg-white rounded-md shadow-xl border border-slate-200 p-5"
        style={{ width: 460, maxWidth: "calc(100vw - 2rem)" }}
      >
        {stage === "review" && (
          <>
            <div className="text-[10.5px] uppercase tracking-wide font-semibold text-violet-700 mb-1">
              Submit to Index Committee
            </div>
            <div className="text-[15px] font-semibold text-slate-900 mb-2 leading-snug">
              Name and describe your index
            </div>
            <div className="text-[11.5px] text-slate-500 mb-3 leading-snug">
              The committee will review under this name. Pick something a portfolio manager would recognize on a one-pager.
            </div>

            <label className="block mb-3">
              <span className="block text-[10.5px] uppercase tracking-wide font-semibold text-slate-500 mb-1">
                Index name
              </span>
              <input
                type="text"
                value={name}
                onChange={(e) => setName(e.target.value)}
                placeholder={defaultName}
                className="w-full px-3 py-2 text-[13px] border border-slate-300 rounded focus:border-[color:var(--brand-topbar)] focus:outline-none focus:ring-1 focus:ring-[color:var(--brand-topbar)]"
              />
            </label>

            <label className="block mb-4">
              <span className="block text-[10.5px] uppercase tracking-wide font-semibold text-slate-500 mb-1">
                Description <span className="font-normal normal-case text-slate-400">(optional)</span>
              </span>
              <textarea
                value={description}
                onChange={(e) => setDescription(e.target.value)}
                rows={3}
                placeholder="What this index captures — investor profile, factor thesis, target use case."
                className="w-full px-3 py-2 text-[12.5px] border border-slate-300 rounded focus:border-[color:var(--brand-topbar)] focus:outline-none focus:ring-1 focus:ring-[color:var(--brand-topbar)] resize-none leading-snug"
              />
            </label>

            {/* Methodology recap — shows the user what's about to ship. */}
            <div className="mb-4 rounded border border-slate-200 bg-slate-50 px-3 py-2.5">
              <div className="text-[10.5px] uppercase tracking-wide font-semibold text-slate-500 mb-1.5">
                Methodology snapshot
              </div>
              <ul className="space-y-0.5 text-[11.5px] text-slate-700">
                <li><strong>Universe:</strong> {methodology.universe}</li>
                <li><strong>Factors:</strong> {defaultFactors.join(" + ") || "—"}</li>
                <li><strong>Combination:</strong> {methodology.combination}</li>
                <li><strong>Weighting:</strong> {methodology.weighting}</li>
                <li><strong>Rebalance:</strong> {methodology.rebalance.split(" · ")[0]}</li>
                <li><strong>Backtest:</strong> {methodology.backtest.split(" (")[0]}</li>
              </ul>
            </div>

            {/* Lock-in disclosure — split into two clear bullets so the
                "two things" call-out is scannable. */}
            <div className="mb-4 rounded border border-violet-200 bg-violet-50/60 px-3 py-2.5 min-w-0">
              <div className="flex items-center gap-1.5 text-[11px] font-semibold text-violet-900 mb-1.5">
                <LockKeyhole className="h-3 w-3 text-violet-700 shrink-0" />
                Publishing requires two things
              </div>
              <ol className="space-y-1 text-[11px] text-violet-900 leading-snug list-decimal pl-5">
                <li>Index Committee approval of the methodology.</li>
                <li>An ongoing license to the publisher&apos;s factor data feed — typically 3–5 bps AUM-based. The index can&apos;t be calculated daily without it.</li>
              </ol>
              <div className="mt-1.5 text-[10.5px] italic text-violet-700/90">
                Exploration is free; production is licensed.
              </div>
            </div>

            <div className="flex justify-end gap-2">
              <button
                type="button"
                onClick={onClose}
                className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md text-[12px] text-slate-600 hover:bg-slate-50"
              >
                Cancel
              </button>
              <button
                type="button"
                disabled={!canSubmit}
                onClick={() => {
                  onProgress(0);
                  setStage("processing");
                }}
                className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md text-[12px] font-semibold bg-[color:var(--brand-topbar)] text-white hover:opacity-90 disabled:opacity-40 disabled:cursor-not-allowed"
              >
                Submit for committee approval
              </button>
            </div>
          </>
        )}

        {stage === "processing" && (
          <>
            <div className="text-[15px] font-semibold text-slate-900 mb-2">
              Submitting &ldquo;{name.trim() || defaultName}&rdquo; to Index Committee…
            </div>
            <div className="text-[12.5px] text-slate-600 mb-4 leading-relaxed">
              Packaging methodology, backtest, factor attribution, and variant comparisons into a Unity Catalog artifact for committee review.
            </div>
            <div className="h-1.5 bg-slate-100 rounded mb-4">
              <div
                className="h-full rounded transition-all bg-[color:var(--brand-topbar)]"
                style={{ width: `${progress}%` }}
              />
            </div>
          </>
        )}

        {stage === "done" && (
          <>
            <div className="rounded border border-emerald-200 bg-emerald-50/70 px-3 py-2.5 mb-4 flex items-start gap-2">
              <Check className="h-4 w-4 text-emerald-700 shrink-0 mt-0.5" />
              <div className="text-[11.5px] text-emerald-900 leading-snug">
                <strong>&ldquo;{name.trim() || defaultName}&rdquo;</strong> submitted to the Index Committee. Methodology package + backtest + variant comparison delivered. Committee will review at the next quarterly cycle.
              </div>
            </div>
            <div className="flex flex-col gap-2">
              {publishedId && (
                <Link
                  href={`/indexes/${publishedId}`}
                  onClick={onClose}
                  className="w-full inline-flex items-center justify-center gap-1.5 px-3 py-1.5 rounded-md text-[12.5px] font-semibold bg-[color:var(--brand-topbar)] text-white hover:opacity-90"
                >
                  View in Indexes catalog
                </Link>
              )}
              <button
                type="button"
                onClick={onClose}
                className="w-full inline-flex items-center justify-center gap-1.5 px-3 py-1.5 rounded-md text-[12.5px] font-medium text-slate-600 hover:bg-slate-50 border border-slate-200"
              >
                Done
              </button>
            </div>
          </>
        )}
      </div>
    </div>
  );
}
