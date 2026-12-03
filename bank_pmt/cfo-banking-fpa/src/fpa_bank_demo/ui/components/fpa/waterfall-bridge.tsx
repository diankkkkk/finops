import { useQuery } from "@tanstack/react-query";
import { Loader2, Sparkles } from "lucide-react";
import { Fragment, useMemo, type ReactNode } from "react";
import { useAppMode } from "@/lib/app-mode-context";

type BridgeStep = {
  step_label: string;
  step_kind: "baseline" | "delta" | "final";
  contribution_usd: number;
  driver_detail: string;
  display_order: number;
};

type TalkTrackResponse = {
  talk_track: string;
  model: string;
  latency_ms: number;
  source: "fmapi" | "fallback";
};

async function fetchBridge(kpi: string): Promise<BridgeStep[]> {
  const r = await fetch(`/api/fpa/bridge/waterfall?kpi=${encodeURIComponent(kpi)}`);
  if (!r.ok) throw new Error(`HTTP ${r.status}`);
  return r.json();
}

async function fetchTalkTrack(kpi: string, steps: BridgeStep[]): Promise<TalkTrackResponse> {
  const r = await fetch("/api/fpa/ai/bridge-talk-track", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ kpi, steps }),
  });
  if (!r.ok) throw new Error(`HTTP ${r.status}`);
  return r.json();
}

/**
 * Tokenize a CFO talk-track paragraph and wrap signed money / percentages / gain-loss
 * keywords in colored spans. Signed prefixes win; unsigned amounts inherit color from
 * a nearby cue word ("headwind/drag/miss" → red, "tailwind/lift/beat" → green).
 */
const NEG_KEYWORDS = new Set([
  "miss",
  "missed",
  "missing",
  "headwind",
  "headwinds",
  "drag",
  "shortfall",
  "shortfalls",
  "unfavorable",
  "deterioration",
  "loss",
  "losses",
]);
const POS_KEYWORDS = new Set([
  "beat",
  "beats",
  "beating",
  "tailwind",
  "tailwinds",
  "lift",
  "favorable",
  "outperformance",
  "gain",
  "gains",
]);
const NEG_CONTEXT = /(headwind|headwinds|drag|shortfall|miss|losses|loss|unfavorable)/i;
const POS_CONTEXT = /(tailwind|tailwinds|lift|beat|favorable|gain|gains|outperformance)/i;
const TOKEN_REGEX =
  /([+−-]?\$\d[\d.,]*\s?(?:M|MM|B|BN|K)?)|([+−-]?\d[\d.,]*\s?%)|([A-Za-z][A-Za-z'-]*)/g;

function classifyMoney(match: string, context: string): "pos" | "neg" | null {
  if (/^[+]/.test(match)) return "pos";
  if (/^[−-]/.test(match)) return "neg";
  if (NEG_CONTEXT.test(context)) return "neg";
  if (POS_CONTEXT.test(context)) return "pos";
  return null;
}

function formatTalkTrack(text: string): ReactNode[] {
  const out: ReactNode[] = [];
  let last = 0;
  let i = 0;
  for (const m of text.matchAll(TOKEN_REGEX)) {
    const [whole, money, pct, word] = m;
    const start = m.index ?? 0;
    if (start > last) out.push(text.slice(last, start));
    last = start + whole.length;
    if (money) {
      const ctx = text.slice(Math.max(0, start - 20), Math.min(text.length, start + whole.length + 25));
      const cls = classifyMoney(money, ctx);
      if (cls === "pos") {
        out.push(
          <span key={i++} className="text-emerald-700 dark:text-emerald-400 font-semibold">
            {money}
          </span>,
        );
      } else if (cls === "neg") {
        out.push(
          <span key={i++} className="text-red-700 dark:text-red-400 font-semibold">
            {money}
          </span>,
        );
      } else {
        out.push(money);
      }
    } else if (pct) {
      if (/^[+]/.test(pct)) {
        out.push(
          <span key={i++} className="text-emerald-700 dark:text-emerald-400 font-semibold">
            {pct}
          </span>,
        );
      } else if (/^[−-]/.test(pct)) {
        out.push(
          <span key={i++} className="text-red-700 dark:text-red-400 font-semibold">
            {pct}
          </span>,
        );
      } else {
        out.push(pct);
      }
    } else if (word) {
      const lower = word.toLowerCase();
      if (NEG_KEYWORDS.has(lower)) {
        out.push(
          <span key={i++} className="text-red-700 dark:text-red-400">
            {word}
          </span>,
        );
      } else if (POS_KEYWORDS.has(lower)) {
        out.push(
          <span key={i++} className="text-emerald-700 dark:text-emerald-400">
            {word}
          </span>,
        );
      } else {
        out.push(word);
      }
    }
  }
  if (last < text.length) out.push(text.slice(last));
  return out.map((node, idx) =>
    typeof node === "string" ? <Fragment key={`s${idx}`}>{node}</Fragment> : node,
  );
}

function fmtUsd(v: number): string {
  const abs = Math.abs(v);
  if (abs >= 1e9) return `${v < 0 ? "-" : ""}$${(abs / 1e9).toFixed(2)}B`;
  if (abs >= 1e6) return `${v < 0 ? "-" : ""}$${(abs / 1e6).toFixed(1)}M`;
  if (abs >= 1e3) return `${v < 0 ? "-" : ""}$${(abs / 1e3).toFixed(0)}K`;
  return `${v < 0 ? "-" : ""}$${abs.toFixed(0)}`;
}

/**
 * Fix #5 — Real waterfall bridge for "vs Key Assumptions".
 * Renders Plan baseline → +/- driver bucket → Actual as horizontal floating bars.
 */
export function WaterfallBridge({ kpi = "Net income ($)" }: { kpi?: string }) {
  const { mode } = useAppMode();
  const { data, isLoading, isError } = useQuery({
    queryKey: ["fpa", "bridge", kpi],
    queryFn: () => fetchBridge(kpi),
  });

  // Stable signature so the LLM call caches by the actual row content (numbers + drivers),
  // not by reference identity. Avoids re-firing FMAPI on every render.
  const stepsSig = useMemo(() => {
    if (!data) return "";
    return data
      .map((s) => `${s.step_label}:${s.step_kind}:${s.contribution_usd}`)
      .join("|");
  }, [data]);

  const talkTrackQ = useQuery<TalkTrackResponse>({
    queryKey: ["fpa", "bridge_talk_track", kpi, stepsSig],
    queryFn: () => fetchTalkTrack(kpi, data ?? []),
    enabled: mode === "live" && !!data && data.length > 0,
    staleTime: 10 * 60 * 1000,
    refetchOnWindowFocus: false,
  });

  const computed = useMemo(() => {
    if (!data || data.length === 0) return null;
    // Compute running totals so each delta bar floats between cumulative values.
    let cum = 0;
    const items = data.map((s) => {
      const start = s.step_kind === "baseline" || s.step_kind === "final" ? 0 : cum;
      const end =
        s.step_kind === "baseline" || s.step_kind === "final"
          ? s.contribution_usd
          : cum + s.contribution_usd;
      if (s.step_kind === "baseline") cum = s.contribution_usd;
      else if (s.step_kind === "delta") cum = cum + s.contribution_usd;
      else if (s.step_kind === "final") cum = s.contribution_usd;
      return { ...s, start, end, runningAfter: cum };
    });
    const max = Math.max(...items.map((i) => Math.max(i.start, i.end)));
    // % of variance: each delta as share of total absolute delta movement
    const totalAbsDelta = items
      .filter((i) => i.step_kind === "delta")
      .reduce((sum, i) => sum + Math.abs(i.contribution_usd), 0);
    return { items, max, totalAbsDelta };
  }, [data]);

  if (isLoading)
    return <div className="text-sm text-muted-foreground">Loading bridge…</div>;
  if (isError || !computed)
    return <div className="text-sm text-muted-foreground">Bridge data unavailable.</div>;

  const { items, max, totalAbsDelta } = computed;
  // Compute talk-track summary
  const baseline = items.find((i) => i.step_kind === "baseline");
  const final = items.find((i) => i.step_kind === "final");
  const deltas = items.filter((i) => i.step_kind === "delta");
  const favSum = deltas.filter((d) => d.contribution_usd > 0).reduce((s, d) => s + d.contribution_usd, 0);
  const unfavSum = deltas.filter((d) => d.contribution_usd < 0).reduce((s, d) => s + d.contribution_usd, 0);
  const netDelta = (final?.contribution_usd ?? 0) - (baseline?.contribution_usd ?? 0);
  const largestUnfav = deltas
    .filter((d) => d.contribution_usd < 0)
    .sort((a, b) => a.contribution_usd - b.contribution_usd)[0];
  const largestFav = deltas
    .filter((d) => d.contribution_usd > 0)
    .sort((a, b) => b.contribution_usd - a.contribution_usd)[0];
  const fullWidthPx = 820;
  const rowHeight = 42;
  const barHeight = 24;
  const leftPad = 220;
  const rightPad = 130;
  const scale = (v: number) => ((v / max) * (fullWidthPx - leftPad - rightPad)) | 0;

  return (
    <div className="rounded-xl border border-border/90 bg-card/40 shadow-sm ring-1 ring-white/[0.04] p-4">
      <div className="mb-3 flex items-center justify-between">
        <h3 className="text-sm font-semibold text-foreground">
          Waterfall bridge — {kpi.replace(" ($)", "")}
        </h3>
        <span className="text-[10px] uppercase tracking-wide text-muted-foreground">
          Plan → drivers → Actual
        </span>
      </div>
      <svg
        viewBox={`0 0 ${fullWidthPx} ${items.length * rowHeight + 30}`}
        className="w-full"
        role="img"
        aria-label="Net income waterfall bridge"
      >
        {items.map((s, i) => {
          const y = i * rowHeight + 10;
          let x1: number, x2: number;
          let fill: string;
          let label: string;
          if (s.step_kind === "baseline") {
            x1 = leftPad;
            x2 = leftPad + scale(s.contribution_usd);
            fill = "#475569"; // slate-600 — neutral
            label = fmtUsd(s.contribution_usd);
          } else if (s.step_kind === "final") {
            x1 = leftPad;
            x2 = leftPad + scale(s.contribution_usd);
            fill = "#0f766e"; // teal-700 — final
            label = fmtUsd(s.contribution_usd);
          } else {
            // delta: floats from cumulative start to end
            const startScaled = leftPad + scale(s.start);
            const endScaled = leftPad + scale(s.end);
            x1 = Math.min(startScaled, endScaled);
            x2 = Math.max(startScaled, endScaled);
            fill = s.contribution_usd >= 0 ? "#16a34a" : "#dc2626"; // green-600 / red-600
            label = `${s.contribution_usd >= 0 ? "+" : ""}${fmtUsd(s.contribution_usd)}`;
          }
          // % of variance for delta bars
          const pctOfVariance =
            s.step_kind === "delta" && totalAbsDelta > 0
              ? Math.round((Math.abs(s.contribution_usd) / totalAbsDelta) * 100)
              : null;
          return (
            <g key={s.step_label}>
              <text
                x={leftPad - 8}
                y={y + barHeight / 2 + 4}
                textAnchor="end"
                className="fill-foreground"
                fontSize="11"
                fontWeight={s.step_kind !== "delta" ? 600 : 500}
              >
                {s.step_label}
              </text>
              <rect
                x={x1}
                y={y}
                width={Math.max(x2 - x1, 2)}
                height={barHeight}
                fill={fill}
                rx={3}
              />
              <text
                x={x2 + 6}
                y={y + barHeight / 2 + 4}
                className="fill-foreground"
                fontSize="11"
                fontWeight={s.step_kind !== "delta" ? 600 : 500}
              >
                {label}
              </text>
              {pctOfVariance !== null && (
                <text
                  x={x2 + 75}
                  y={y + barHeight / 2 + 4}
                  className="fill-muted-foreground"
                  fontSize="9.5"
                >
                  {pctOfVariance}% of var
                </text>
              )}
            </g>
          );
        })}
      </svg>
      {/* CFO talk-track caption — FMAPI-generated in Live UC, deterministic template otherwise */}
      {(() => {
        const llmText = talkTrackQ.data?.talk_track?.trim();
        const llmActive = mode === "live" && talkTrackQ.data?.source === "fmapi" && !!llmText;
        const llmLoading = mode === "live" && talkTrackQ.isLoading;
        return (
          <div className="mt-3 rounded-md border-l-2 border-red-500/40 bg-red-500/[0.04] px-3 py-2 text-[11.5px] leading-relaxed text-foreground/90">
            <div className="flex items-center gap-2 mb-0.5">
              <span className="font-semibold uppercase tracking-wide text-[9.5px] text-red-700 dark:text-red-300">
                CFO talk-track
              </span>
              {llmActive && (
                <span
                  className="inline-flex items-center gap-1 rounded-full border border-fuchsia-500/35 bg-fuchsia-500/10 px-1.5 py-0.5 text-[9px] font-semibold uppercase tracking-wider text-fuchsia-800 dark:text-fuchsia-200"
                  title={`Talk-track generated by FMAPI ${talkTrackQ.data?.model ?? ""} (${talkTrackQ.data?.latency_ms ?? 0}ms)`}
                >
                  <Sparkles className="h-2.5 w-2.5" />
                  via FMAPI
                </span>
              )}
              {llmLoading && (
                <span className="inline-flex items-center gap-1 rounded-full border border-fuchsia-500/25 bg-fuchsia-500/[0.06] px-1.5 py-0.5 text-[9px] font-medium uppercase tracking-wider text-fuchsia-700 dark:text-fuchsia-300">
                  <Loader2 className="h-2.5 w-2.5 animate-spin" />
                  generating…
                </span>
              )}
            </div>
            {llmActive ? (
              <p className="whitespace-pre-wrap">{formatTalkTrack(llmText)}</p>
            ) : (
              <div>
                {netDelta < 0 ? "$" : "+$"}
                {Math.abs(netDelta / 1e6).toFixed(0)}M {netDelta < 0 ? "miss" : "beat"} vs plan ={" "}
                <span className="text-red-700 dark:text-red-400 font-semibold">
                  ${Math.abs(unfavSum / 1e6).toFixed(0)}M unfavorable
                </span>
                {largestUnfav && (
                  <span className="text-muted-foreground"> (largest: {largestUnfav.step_label})</span>
                )}{" "}
                offset by{" "}
                <span className="text-emerald-700 dark:text-emerald-400 font-semibold">
                  ${(favSum / 1e6).toFixed(0)}M favorable
                </span>
                {largestFav && (
                  <span className="text-muted-foreground"> (largest: {largestFav.step_label})</span>
                )}
                . Net variance is timing-driven, not structural — same revenue and risk run-rates feed Q+1 forecast.
              </div>
            )}
          </div>
        );
      })()}

      <div className="mt-3 space-y-1.5">
        {items
          .filter((s) => s.step_kind === "delta")
          .map((s) => (
            <div key={s.step_label} className="flex items-start gap-2 text-[11px]">
              <span
                className={`mt-0.5 inline-block h-2 w-2 rounded-full ${
                  s.contribution_usd >= 0 ? "bg-emerald-500" : "bg-red-500"
                }`}
              />
              <span className="font-semibold text-foreground min-w-[200px]">
                {s.step_label}
              </span>
              <span className="text-muted-foreground">{s.driver_detail}</span>
            </div>
          ))}
      </div>
    </div>
  );
}
