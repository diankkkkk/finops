import { NextResponse } from "next/server";
import { unstable_cache } from "next/cache";
import { executeSql } from "@/lib/databricks-sql";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";
export const REGIME_ALLOCATION_CACHE_TAG = "dashboards-regime-allocation";

// ---- Signals -----------------------------------------------------------

type SignalId = "growth" | "inflation" | "labor" | "credit" | "spreads";

type SignalDef = {
  id: SignalId;
  series: string;
  label: string;
  inputDesc: string;
  computeMode: "yoy_pct" | "level" | "level_decimal_to_bp";
};

const SIGNALS: SignalDef[] = [
  { id: "growth",    series: "GDP",        label: "Growth",    inputDesc: "GDP YoY",         computeMode: "yoy_pct" },
  { id: "inflation", series: "CPIAUCSL",   label: "Inflation", inputDesc: "CPI YoY",         computeMode: "yoy_pct" },
  { id: "labor",     series: "UNRATE",     label: "Labor",     inputDesc: "Unemployment",    computeMode: "level" },
  { id: "credit",    series: "DRTSCILM",   label: "Credit",    inputDesc: "Net % tightening", computeMode: "level" },
  { id: "spreads",   series: "BAMLC0A0CM", label: "Spreads",   inputDesc: "US IG OAS",       computeMode: "level_decimal_to_bp" },
];

// ---- Regimes -----------------------------------------------------------

type RegimeId = "Expansion" | "Late Cycle" | "Recession" | "Recovery";

// Classification labels per signal. Order matters — these are the bucket
// names shown in the UI.
const SIGNAL_BUCKETS: Record<SignalId, { high: string; mid: string; low: string }> = {
  growth:    { high: "Expansionary", mid: "Moderate",     low: "Contracting" },
  inflation: { high: "Above target", mid: "On target",    low: "Below target" },
  labor:     { high: "Slack",        mid: "Balanced",     low: "Tight" }, // unrate ↑ = slack
  credit:    { high: "Tightening",   mid: "Neutral",      low: "Easing" },
  spreads:   { high: "Widening",     mid: "Normal",       low: "Tight" },
};

// Classification thresholds. These define the buckets each signal falls into.
// Tuned to historical norms; kept simple on purpose.
const THRESHOLDS: Record<SignalId, { high: number; low: number }> = {
  growth:    { high: 3.0,   low: 1.0 },   // GDP YoY %
  inflation: { high: 3.0,   low: 1.5 },   // CPI YoY %
  labor:     { high: 5.0,   low: 4.0 },   // UNRATE %
  credit:    { high: 10.0,  low: -10.0 }, // DRTSCILM net %
  spreads:   { high: 150.0, low: 100.0 }, // IG OAS in bp
};

// Regime fingerprints. For each regime, which bucket each signal should be in.
// 1 point per match; top score wins; confidence = score/5.
const REGIME_FINGERPRINTS: Record<RegimeId, Record<SignalId, "high" | "mid" | "low">> = {
  "Expansion":  { growth: "high", inflation: "mid",  labor: "low",  credit: "low",  spreads: "low"  },
  "Late Cycle": { growth: "mid",  inflation: "high", labor: "low",  credit: "high", spreads: "high" },
  "Recession":  { growth: "low",  inflation: "low",  labor: "high", credit: "high", spreads: "high" },
  "Recovery":   { growth: "mid",  inflation: "low",  labor: "mid",  credit: "low",  spreads: "mid"  },
};

// ---- Types -------------------------------------------------------------

type Row = unknown[];

export type SignalReading = {
  id: SignalId;
  series: string;
  label: string;
  inputDesc: string;
  asOf: string;
  rawValue: number;     // raw value from FRED (level OR YoY computed)
  displayValue: string; // pre-formatted
  bucket: "high" | "mid" | "low";
  bucketLabel: string;  // e.g. "Above target"
  history: { date: string; value: number }[]; // 60 thinned points (sparkline)
  longHistory: { date: string; value: number }[]; // ~180 thinned points over ~5y (detail chart)
  bucketDistribution: { high: number; mid: number; low: number }; // fractions over the long window
  thresholds: { high: number; low: number };
  bucketLabels: { high: string; mid: string; low: string };
};

export type PersonaImplication = {
  personaId: string;
  personaName: string;
  text: string;
};

export type RegimePayload = {
  asOf: string;
  regime: RegimeId;
  confidence: number; // 0..1
  alignedSignals: number;
  totalSignals: number;
  signals: SignalReading[];
  implications: Record<RegimeId, Record<string, string>>; // regime → personaId → text
};

// ---- Persona implications (static lookup) ------------------------------

const IMPLICATIONS: Record<RegimeId, Record<string, string>> = {
  "Expansion": {
    "alice-acme":     "Momentum + cyclical factors dominate; Value lags. Trim defensive overweights. Watch for late-cycle rotation signals on the next CPI print.",
    "priya-acme":     "Pull factor returns for momentum + cyclicals over last 6mo. Compare top-quintile vs bottom-quintile in equity_universe_enriched.",
    "marcus-helios":  "Risk-on. Long equity beta, short duration. IG tight to fair → favor HY carry. Dollar typically softens; EM + commodities lead.",
    "sarah-beacon":   "Policy mix well-positioned. Re-check ESG drift and concentration; rebalance modestly back to target if equities have run.",
    "diana-compass":  "Markets constructive. Best regime to evaluate Helix's equity-universe + analyst-reports coverage.",
  },
  "Late Cycle": {
    "alice-acme":     "Quality + Low-Vol lead. Value > Growth historically. Trim high-beta names; check ESG-aligned defensive substitutes.",
    "priya-acme":     "Backtest Quality + Low-Vol factor portfolios over last 4 cycle peaks. Pull bond-ETF returns by duration bucket vs 10Y. Sample SQL ready in workbench.",
    "marcus-helios":  "Defensive. Steepeners + IG carry favored over HY. Trim risk; consider gold + low-vol equity. Watch banks for rolling credit stress.",
    "sarah-beacon":   "60/30/10 looks rich on equities. Consider +2yr duration, trim ~5% from S&P. Run a 2022-style + 2008 stress on the plan.",
    "diana-compass":  "Right regime to evaluate Helix's stress-testing + fixed-income coverage. Try the bond ETF universe + macro scenarios.",
  },
  "Recession": {
    "alice-acme":     "Low-Vol + Quality dominate. Growth begins to lead late-recession as rates fall. Watch for Value/Growth reversal signals.",
    "priya-acme":     "Pull aggregate bond-ETF returns across all post-1972 recessions. Check 60/40 max-drawdown by recession era — workbench has the join template.",
    "marcus-helios":  "Duration is king. Long Treasuries; IG carry attractive at wide spreads. Avoid HY (default risk). Hold off steepeners until Fed pivot is priced.",
    "sarah-beacon":   "Rebalancing pressure. Equities likely below policy weight → rebalance back in. Long duration helps plan-level liquidity.",
    "diana-compass":  "Dislocations create opportunity. Helix's research notes + bank-financials surface who's solvent — try the Research Inbox.",
  },
  "Recovery": {
    "alice-acme":     "Value + post-recovery Momentum rotation. Quality lags as low-quality bounces. Watch for sector leadership shifts week-over-week.",
    "priya-acme":     "Pull 1y-after-bottom returns by sector vs current sector weights. Compare to typical post-recession leadership (cyclicals, financials, small-caps).",
    "marcus-helios":  "Pro-cyclical + small caps + EM lead. HY carries well; IG fair. Curve steepens as Fed eases. Long equity, short duration.",
    "sarah-beacon":   "Lean into equity overweight vs neutral if mandate allows. ESG concentration risk: tech tends to dominate early recovery — diversify.",
    "diana-compass":  "Catch-up regime. Helix's equity-prices + corporate-actions data is most active here — best moment to evaluate.",
  },
};

const PERSONA_NAMES: Record<string, string> = {
  "alice-acme":    "Alice (Quant Director)",
  "priya-acme":    "Priya (Junior Quant)",
  "marcus-helios": "Marcus (Multi-Asset HF)",
  "sarah-beacon":  "Sarah (Pension Strategist)",
  "diana-compass": "Diana (Wealth Trial)",
};

// ---- Data fetch + classification ---------------------------------------

async function fetchSeries(): Promise<Row[]> {
  // Pull 5+ years so the drill-down chart has runway and the YoY computation
  // for GDP / CPI has prior-year anchors well before the chart start.
  const ids = SIGNALS.map((s) => `'${s.series}'`).join(",");
  const sql = `
    SELECT date, series_id, value
    FROM fred_series
    WHERE series_id IN (${ids})
      AND date >= date_sub(current_date(), 2200)
    ORDER BY date ASC
  `;
  const result = await executeSql(sql);
  return result.rows;
}

function yoyPct(series: { date: string; value: number }[]): number {
  if (series.length === 0) return 0;
  const last = series[series.length - 1];
  // Find the value ~365 days prior.
  const lastDate = new Date(last.date);
  const targetDate = new Date(lastDate);
  targetDate.setFullYear(targetDate.getFullYear() - 1);
  // Walk back through series until date <= target.
  let prior = series[0].value;
  for (let i = series.length - 1; i >= 0; i--) {
    if (new Date(series[i].date) <= targetDate) {
      prior = series[i].value;
      break;
    }
  }
  if (prior === 0) return 0;
  return ((last.value - prior) / prior) * 100;
}

function bucket(id: SignalId, value: number): "high" | "mid" | "low" {
  const t = THRESHOLDS[id];
  if (value >= t.high) return "high";
  if (value <= t.low) return "low";
  return "mid";
}

function thinHistory(series: { date: string; value: number }[], n = 60): { date: string; value: number }[] {
  if (series.length <= n) return series;
  const stride = Math.max(1, Math.floor(series.length / n));
  return series.filter((_, i) => i % stride === 0).slice(-n);
}

/** Compute, for the full history, how often the signal was in each bucket
 *  (high / mid / low) using the same thresholds. Used in the detail rail to
 *  show "21% of the past 5y was 'Above target'". */
function bucketDistribution(
  id: SignalId,
  values: number[],
): { high: number; mid: number; low: number } {
  const t = THRESHOLDS[id];
  let high = 0, mid = 0, low = 0;
  for (const v of values) {
    if (v >= t.high) high++;
    else if (v <= t.low) low++;
    else mid++;
  }
  const total = values.length || 1;
  return { high: high / total, mid: mid / total, low: low / total };
}

function buildPayload(rows: Row[]): RegimePayload {
  const bySeries = new Map<string, { date: string; value: number }[]>();
  for (const r of rows) {
    const [d, sid, v] = r as [string, string, number | null];
    if (v == null) continue;
    const arr = bySeries.get(sid) ?? [];
    arr.push({ date: d, value: Number(v) });
    bySeries.set(sid, arr);
  }

  const signals: SignalReading[] = [];
  let asOf = "";

  for (const def of SIGNALS) {
    const series = bySeries.get(def.series) ?? [];
    if (series.length === 0) continue;
    const last = series[series.length - 1];
    asOf = asOf > last.date ? asOf : last.date;

    let rawValue: number;
    let displayValue: string;
    if (def.computeMode === "yoy_pct") {
      rawValue = yoyPct(series);
      displayValue = `${rawValue >= 0 ? "+" : ""}${rawValue.toFixed(1)}% YoY`;
    } else if (def.computeMode === "level_decimal_to_bp") {
      // IG OAS comes as decimal (e.g. 0.0142 for 142bp).
      rawValue = last.value * 100;
      displayValue = `${Math.round(rawValue)}bp`;
    } else {
      rawValue = last.value;
      displayValue =
        def.id === "labor" || def.id === "credit"
          ? `${rawValue.toFixed(1)}%`
          : rawValue.toFixed(2);
    }

    const b = bucket(def.id, rawValue);
    const bLabel = SIGNAL_BUCKETS[def.id][b];

    // For the detail-rail chart, thin the long history more coarsely so the
    // line stays readable. ~180 points works well across ~5y of data.
    const longHistory = thinHistory(series, 180);
    // For the distribution stat, compute over the full unthinned series in
    // the buckets that will be displayed. For YoY series we need a YoY series;
    // for level series we use the raw values. Approximate by sampling.
    let distributionValues: number[];
    if (def.computeMode === "yoy_pct") {
      distributionValues = [];
      for (let i = 12; i < series.length; i += 4) {
        const cur = series[i].value;
        const prior = series[Math.max(0, i - 12)].value;
        if (prior !== 0) distributionValues.push(((cur - prior) / prior) * 100);
      }
    } else if (def.computeMode === "level_decimal_to_bp") {
      distributionValues = series.map((s) => s.value * 100);
    } else {
      distributionValues = series.map((s) => s.value);
    }
    const dist = bucketDistribution(def.id, distributionValues);

    signals.push({
      id: def.id,
      series: def.series,
      label: def.label,
      inputDesc: def.inputDesc,
      asOf: last.date,
      rawValue,
      displayValue,
      bucket: b,
      bucketLabel: bLabel,
      history: thinHistory(series),
      longHistory,
      bucketDistribution: dist,
      thresholds: THRESHOLDS[def.id],
      bucketLabels: SIGNAL_BUCKETS[def.id],
    });
  }

  // Classify regime: score each fingerprint by match count.
  let bestRegime: RegimeId = "Expansion";
  let bestScore = -1;
  for (const [regime, fp] of Object.entries(REGIME_FINGERPRINTS) as [RegimeId, Record<SignalId, "high" | "mid" | "low">][]) {
    let score = 0;
    for (const s of signals) {
      if (fp[s.id] === s.bucket) score++;
    }
    if (score > bestScore) {
      bestScore = score;
      bestRegime = regime;
    }
  }

  // Build per-persona implications keyed by all 4 regimes (page can preview).
  const implications: Record<RegimeId, Record<string, string>> = IMPLICATIONS;

  return {
    asOf,
    regime: bestRegime,
    confidence: bestScore / signals.length,
    alignedSignals: bestScore,
    totalSignals: signals.length,
    signals,
    implications,
  };
}

const getPayload = unstable_cache(
  async (): Promise<RegimePayload> => {
    const rows = await fetchSeries();
    return buildPayload(rows);
  },
  ["dashboards-regime-allocation-payload"],
  { tags: [REGIME_ALLOCATION_CACHE_TAG], revalidate: 3600 },
);

export async function GET() {
  try {
    const payload = await getPayload();
    return NextResponse.json({ ...payload, personaNames: PERSONA_NAMES });
  } catch (err) {
    const message = err instanceof Error ? err.message : String(err);
    return NextResponse.json({ error: message }, { status: 500 });
  }
}
