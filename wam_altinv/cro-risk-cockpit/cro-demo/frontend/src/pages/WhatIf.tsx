import { useState, useEffect } from "react";
import { Plus, X, PlayCircle, TrendingUp, TrendingDown, BarChart2, XCircle } from "lucide-react";
import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  Legend,
  ResponsiveContainer,
} from "recharts";
import { postApi } from "@/lib/api";
import { formatCurrency, formatPct } from "@/lib/formatters";
import { useFund } from "@/context/FundContext";

const ASSET_CLASSES = [
  "Equity",
  "Fixed Income",
  "FX",
  "Commodity",
  "Derivatives",
] as const;

type AssetClass = (typeof ASSET_CLASSES)[number];

interface PositionChange {
  id: string;
  ticker: string;
  asset_class: AssetClass;
  delta_market_value: number;
}

interface BeforeAfterMetrics {
  nav: number;
  var_95_1d: number;
  var_95_pct: number;
  es_97_5?: number | null;
  tracking_error: number;
  dv01?: number | null;
  cs01?: number | null;
}

interface FactorExposure {
  asset_class: string;
  before_exposure: number;
  after_exposure: number;
}

interface ImpactRow {
  ticker: string;
  asset_class: string;
  delta_market_value: number;
  var_impact: number;
  dv01_impact?: number;
  cs01_impact?: number;
}

interface WhatIfResult {
  is_fi_book?: boolean;
  before: BeforeAfterMetrics;
  after: BeforeAfterMetrics;
  factor_impact: FactorExposure[];
  position_impacts: ImpactRow[];
}

function DeltaBadge({ before, after, isCurrency = false, invertColor = false }: {
  before: number;
  after: number;
  isCurrency?: boolean;
  invertColor?: boolean;
}) {
  const delta = after - before;
  if (Math.abs(delta) < 0.0001) return null;
  const isPositive = delta > 0;
  const isGood = invertColor ? !isPositive : isPositive;
  return (
    <span
      className={`inline-flex items-center gap-0.5 text-xs font-semibold ml-2 ${
        isGood ? "text-emerald-400" : "text-red-400"
      }`}
    >
      {isPositive ? (
        <TrendingUp size={11} />
      ) : (
        <TrendingDown size={11} />
      )}
      {isPositive ? "+" : ""}
      {isCurrency ? formatCurrency(delta, true) : formatPct(delta / 100)}
    </span>
  );
}

function CompareRow({
  label,
  before,
  after,
  isCurrency = false,
  invertColor = false,
  format,
}: {
  label: string;
  before: number;
  after: number;
  isCurrency?: boolean;
  invertColor?: boolean;
  format?: (v: number) => string;
}) {
  const fmt = format ?? (isCurrency ? (v: number) => formatCurrency(v, true) : (v: number) => formatPct(v / 100));
  return (
    <div className="py-3 border-b border-[#1E3A5F] last:border-0">
      <div className="text-xs font-semibold text-slate-400 uppercase tracking-wide mb-1">{label}</div>
      <div className="flex items-center gap-4">
        <div className="flex-1">
          <div className="text-xs text-slate-500 mb-0.5">Before</div>
          <div className="text-sm font-bold text-slate-200">{fmt(before)}</div>
        </div>
        <div className="text-slate-500">→</div>
        <div className="flex-1">
          <div className="text-xs text-slate-500 mb-0.5">After</div>
          <div className="text-sm font-bold text-white flex items-center">
            {fmt(after)}
            <DeltaBadge before={before} after={after} isCurrency={isCurrency} invertColor={invertColor} />
          </div>
        </div>
      </div>
    </div>
  );
}

let _idCounter = 0;
function nextId() {
  return `change-${++_idCounter}`;
}

// Demo-ready preset scenarios keyed by fund_id. Each preset auto-loads a
// realistic trade basket so the demo lands in one click without typing.
type PresetChange = { ticker: string; asset_class: AssetClass; delta_market_value: number };
const DEMO_PRESETS: Record<string, { label: string; description: string; changes: PresetChange[] }> = {
  SCOTIA_GBM_RATES: {
    label: "Add USD duration · trim CAD long end",
    description: "+$50M UST-10Y, −$30M CAN-30Y — partial duration offset across two sovereign curves",
    changes: [
      { ticker: "UST-10Y", asset_class: "Fixed Income", delta_market_value:  50_000_000 },
      { ticker: "CAN-30Y", asset_class: "Fixed Income", delta_market_value: -30_000_000 },
    ],
  },
  SCOTIA_GBM_LATAM: {
    label: "Rotate Mexico → Brazil long end",
    description: "−$25M MEX-10Y, +$25M BRA-10Y — sovereign rotation within LatAm USD curves",
    changes: [
      { ticker: "MEX-10Y", asset_class: "Fixed Income", delta_market_value: -25_000_000 },
      { ticker: "BRA-10Y", asset_class: "Fixed Income", delta_market_value:  25_000_000 },
    ],
  },
};

export default function WhatIf() {
  const { selectedFund } = useFund();

  // Form state
  const [ticker, setTicker] = useState("");
  const [assetClass, setAssetClass] = useState<AssetClass>("Equity");
  const [amount, setAmount] = useState("");

  // Changes list
  const [changes, setChanges] = useState<PositionChange[]>([]);

  // Pick up a "preset" loaded from the CRO dashboard (Send to What-If button)
  useEffect(() => {
    const raw = sessionStorage.getItem('whatif_preset')
    if (!raw) return
    try {
      const preset = JSON.parse(raw)
      if (Array.isArray(preset) && preset.length > 0) {
        setChanges(preset.map((c: any) => ({
          id: nextId(),
          ticker: String(c.ticker || '').toUpperCase(),
          asset_class: (c.asset_class || 'Fixed Income') as AssetClass,
          delta_market_value: Number(c.delta_market_value) || 0,
        })))
      }
    } catch { /* ignore */ }
    sessionStorage.removeItem('whatif_preset')
  }, []);

  // Result
  const [result, setResult] = useState<WhatIfResult | null>(null);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState<string | null>(null);

  function addChange() {
    const parsed = parseFloat(amount);
    if (!ticker.trim() || isNaN(parsed) || parsed === 0) return;
    setChanges((prev) => [
      ...prev,
      {
        id: nextId(),
        ticker: ticker.trim().toUpperCase(),
        asset_class: assetClass,
        delta_market_value: parsed,
      },
    ]);
    setTicker("");
    setAmount("");
  }

  function removeChange(id: string) {
    setChanges((prev) => prev.filter((c) => c.id !== id));
    setResult(null);
  }

  // One-click demo: load the preset for the current fund and immediately
  // POST to /api/whatif/analyze. Bypasses the useState batching delay by
  // building the payload inline from the preset.
  async function loadDemoPreset() {
    const preset = DEMO_PRESETS[selectedFund];
    if (!preset) return;
    const newChanges = preset.changes.map((c) => ({ ...c, id: nextId() }));
    setChanges(newChanges);
    setRunning(true);
    setError(null);
    setResult(null);
    try {
      const res = await postApi("/api/whatif/analyze", {
        fund_id: selectedFund,
        changes: preset.changes,
      });
      setResult(res as WhatIfResult);
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : "Analysis failed");
    } finally {
      setRunning(false);
    }
  }

  async function runAnalysis() {
    if (changes.length === 0) return;
    setRunning(true);
    setError(null);
    setResult(null);
    try {
      const res = await postApi("/api/whatif/analyze", {
        fund_id: selectedFund,
        changes: changes.map(({ ticker, asset_class, delta_market_value }) => ({
          ticker,
          asset_class,
          delta_market_value,
        })),
      });
      setResult(res as WhatIfResult);
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : "Analysis failed");
    } finally {
      setRunning(false);
    }
  }

  function handleKeyDown(e: React.KeyboardEvent) {
    if (e.key === "Enter") addChange();
  }

  return (
    <div className="p-6 space-y-6">
      {/* Page Header */}
      <div className="flex items-center justify-between">
        <div>
          <div className="flex items-center gap-2 mb-1">
            <span className="inline-flex items-center gap-1 text-[10px] font-bold uppercase tracking-widest text-databricks-red bg-blue-500/10 border border-blue-500/40 px-2 py-0.5 rounded">
              Portfolio Manager · Pre-Trade Risk Impact
            </span>
          </div>
          <h1 className="text-2xl font-bold text-white">What-If Analyzer</h1>
          <p className="text-sm text-slate-400 mt-0.5">
            Simulate portfolio changes and see risk impact — {selectedFund}
          </p>
        </div>
        <div className="px-3 py-1.5 bg-blue-500/10 border border-blue-500/40 rounded-lg">
          <span className="text-xs font-semibold text-databricks-red uppercase tracking-wide">
            {selectedFund}
          </span>
        </div>
      </div>

      {/* Main Layout */}
      <div className="flex gap-5 items-start">
        {/* Left Panel — Position Changes */}
        <div className="w-1/3 flex-shrink-0 space-y-4">
          <div className="bg-[#0B1220] rounded-xl  border border-[#1E3A5F] p-5">
            <h2 className="text-sm font-semibold text-slate-200 mb-4">Position Changes</h2>

            {/* Demo preset — one-click scenario for the current fund */}
            {DEMO_PRESETS[selectedFund] && (
              <button
                onClick={loadDemoPreset}
                disabled={running}
                className="w-full mb-4 p-3 rounded-lg border border-databricks-red/40 bg-databricks-red/5 hover:bg-databricks-red/10 transition-colors text-left disabled:opacity-50 disabled:cursor-not-allowed"
              >
                <div className="text-[12px] font-semibold text-white">{DEMO_PRESETS[selectedFund].label}</div>
                <div className="text-[10px] text-slate-400 mt-0.5">{DEMO_PRESETS[selectedFund].description}</div>
              </button>
            )}

            {/* Add Change Form */}
            <div className="space-y-3">
              <div>
                <label className="text-xs font-semibold text-slate-400 uppercase tracking-wide block mb-1">
                  Ticker
                </label>
                <input
                  type="text"
                  value={ticker}
                  onChange={(e) => setTicker(e.target.value)}
                  onKeyDown={handleKeyDown}
                  placeholder="e.g. AAPL"
                  className="w-full px-3 py-2 text-sm border border-[#1E3A5F] rounded-lg focus:outline-none focus:ring-2 focus:ring-brand-primary focus:border-transparent font-mono uppercase placeholder:font-sans placeholder:normal-case"
                />
              </div>

              <div>
                <label className="text-xs font-semibold text-slate-400 uppercase tracking-wide block mb-1">
                  Asset Class
                </label>
                <select
                  value={assetClass}
                  onChange={(e) => setAssetClass(e.target.value as AssetClass)}
                  className="w-full px-3 py-2 text-sm text-slate-200 border border-[#1E3A5F] rounded-lg focus:outline-none focus:ring-2 focus:ring-databricks-red focus:border-transparent bg-[#0B1220] cursor-pointer hover:border-[#2A4A78]"
                >
                  {ASSET_CLASSES.map((ac) => (
                    <option key={ac} value={ac} className="bg-[#0B1220] text-slate-200">
                      {ac}
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <label className="text-xs font-semibold text-slate-400 uppercase tracking-wide block mb-1">
                  Trade Size ($)
                </label>
                <input
                  type="number"
                  value={amount}
                  onChange={(e) => setAmount(e.target.value)}
                  onKeyDown={handleKeyDown}
                  placeholder="e.g. 1000000 or -500000"
                  className="w-full px-3 py-2 text-sm border border-[#1E3A5F] rounded-lg focus:outline-none focus:ring-2 focus:ring-brand-primary focus:border-transparent"
                />
                <p className="text-xs text-slate-500 mt-1">Positive = buy · Negative = sell</p>
              </div>

              <button
                onClick={addChange}
                disabled={!ticker.trim() || !amount || isNaN(parseFloat(amount))}
                className="w-full flex items-center justify-center gap-2 px-4 py-2 bg-gray-900 text-white rounded-lg text-sm font-medium hover:bg-gray-700 disabled:opacity-40 disabled:cursor-not-allowed transition-colors"
              >
                <Plus size={15} />
                Add Position
              </button>
            </div>
          </div>

          {/* Changes List */}
          {changes.length > 0 && (
            <div className="bg-[#0B1220] rounded-xl  border border-[#1E3A5F] overflow-hidden">
              <div className="px-4 py-3 border-b border-[#1E3A5F] flex items-center justify-between">
                <span className="text-xs font-semibold text-slate-300">
                  {changes.length} change{changes.length !== 1 ? "s" : ""}
                </span>
                <button
                  onClick={() => { setChanges([]); setResult(null); }}
                  className="text-xs text-slate-500 hover:text-red-500 transition-colors"
                >
                  Clear all
                </button>
              </div>
              <div data-tour="whatif-basket" className="divide-y divide-[#143460]">
                {changes.map((c) => (
                  <div
                    key={c.id}
                    className="flex items-center gap-3 px-4 py-3 hover:bg-white/[0.03]"
                  >
                    <div className="flex-1 min-w-0">
                      <div className="flex items-center gap-2">
                        <span className="font-mono font-bold text-white text-sm">{c.ticker}</span>
                        <span className="text-xs text-slate-500 bg-[#143460] px-1.5 py-0.5 rounded">
                          {c.asset_class}
                        </span>
                      </div>
                      <div
                        className={`text-sm font-semibold mt-0.5 ${
                          c.delta_market_value >= 0 ? "text-emerald-400" : "text-red-400"
                        }`}
                      >
                        {c.delta_market_value >= 0 ? "+" : ""}
                        {formatCurrency(c.delta_market_value, true)}
                      </div>
                    </div>
                    <button
                      onClick={() => removeChange(c.id)}
                      className="text-slate-500 hover:text-red-500 transition-colors flex-shrink-0"
                    >
                      <X size={15} />
                    </button>
                  </div>
                ))}
              </div>

              {/* Run Button */}
              <div className="p-4 border-t border-[#1E3A5F]">
                <button
                  data-tour="whatif-analyze"
                  onClick={runAnalysis}
                  disabled={running || changes.length === 0}
                  className="w-full flex items-center justify-center gap-2 px-4 py-2.5 bg-brand-primary text-white rounded-lg text-sm font-semibold hover:bg-blue-700 disabled:opacity-50 disabled:cursor-not-allowed transition-colors"
                >
                  {running ? (
                    <>
                      <div className="animate-spin rounded-full h-4 w-4 border-2 border-white border-t-transparent" />
                      Running…
                    </>
                  ) : (
                    <>
                      <PlayCircle size={16} />
                      Run Analysis
                    </>
                  )}
                </button>
                {error && (
                  <div className="flex items-center gap-2 mt-3 text-xs text-red-600 bg-red-500/10 px-3 py-2 rounded-lg">
                    <XCircle size={13} />
                    {error}
                  </div>
                )}
              </div>
            </div>
          )}

          {/* Empty state */}
          {changes.length === 0 && (
            <div className="text-center py-8 text-slate-500">
              <BarChart2 size={28} className="mx-auto mb-2 opacity-50" />
              <p className="text-sm">Add position changes above to model scenario impact</p>
            </div>
          )}
        </div>

        {/* Right Panel — Results */}
        <div className="flex-1 space-y-4">
          {!result && !running && (
            <div className="bg-[#0B1220] rounded-xl  border border-dashed border-[#1E3A5F] p-12 flex items-center justify-center">
              <div className="text-center text-slate-500">
                <PlayCircle size={36} className="mx-auto mb-3 opacity-40" />
                <p className="text-sm font-medium">Run analysis to see results</p>
                <p className="text-xs mt-1">Add positions and click "Run Analysis"</p>
              </div>
            </div>
          )}

          {running && (
            <div className="bg-[#0B1220] rounded-xl  border border-[#1E3A5F] p-12 flex items-center justify-center">
              <div className="text-center">
                <div className="animate-spin rounded-full h-10 w-10 border-2 border-brand-primary border-t-transparent mx-auto mb-3" />
                <p className="text-sm text-slate-400">Computing risk impact…</p>
              </div>
            </div>
          )}

          {result && (
            <>
              {/* Before / After Comparison */}
              <div data-tour="whatif-delta" className="bg-[#0B1220] rounded-xl  border border-[#1E3A5F] p-5">
                <h2 className="text-sm font-semibold text-slate-200 mb-4">
                  Before / After Comparison
                  {result.is_fi_book && (
                    <span className="ml-2 text-[10px] font-bold uppercase tracking-widest text-databricks-red align-middle">
                      Fixed-Income Book · FRTB metrics
                    </span>
                  )}
                </h2>
                <div className="grid grid-cols-2 gap-6">
                  <div>
                    <CompareRow
                      label="Portfolio NAV"
                      before={result.before.nav}
                      after={result.after.nav}
                      isCurrency
                    />
                    <CompareRow
                      label="VaR 95% ($)"
                      before={result.before.var_95_1d}
                      after={result.after.var_95_1d}
                      isCurrency
                      invertColor
                    />
                    <CompareRow
                      label="VaR 95% (%)"
                      before={result.before.var_95_pct}
                      after={result.after.var_95_pct}
                      invertColor
                    />
                    {result.is_fi_book && result.before.es_97_5 != null && (
                      <CompareRow
                        label="Expected Shortfall (ES, 97.5%)"
                        before={result.before.es_97_5}
                        after={result.after.es_97_5 ?? 0}
                        isCurrency
                        invertColor
                      />
                    )}
                  </div>
                  <div>
                    <CompareRow
                      label="Tracking Error"
                      before={result.before.tracking_error}
                      after={result.after.tracking_error}
                      invertColor
                    />
                    {result.is_fi_book && result.before.dv01 != null && (
                      <CompareRow
                        label="DV01 (per +1bp)"
                        before={result.before.dv01}
                        after={result.after.dv01 ?? 0}
                        isCurrency
                        invertColor
                      />
                    )}
                    {result.is_fi_book && result.before.cs01 != null && (
                      <CompareRow
                        label="CS01 (per +1bp)"
                        before={result.before.cs01}
                        after={result.after.cs01 ?? 0}
                        isCurrency
                        invertColor
                      />
                    )}
                  </div>
                </div>
              </div>

              {/* Factor Exposure Chart */}
              {result.factor_impact?.length > 0 && (
                <div className="bg-[#0B1220] rounded-xl  border border-[#1E3A5F] p-5">
                  <h2 className="text-sm font-semibold text-slate-200 mb-4">
                    Factor Exposure Shift by Asset Class
                  </h2>
                  <ResponsiveContainer width="100%" height={220}>
                    <BarChart
                      data={result.factor_impact}
                      margin={{ top: 5, right: 20, bottom: 5, left: 10 }}
                      barCategoryGap="25%"
                    >
                      <CartesianGrid strokeDasharray="3 3" stroke="#f0f0f0" />
                      <XAxis
                        dataKey="asset_class"
                        tick={{ fontSize: 11, fill: "#9ca3af" }}
                        axisLine={{ stroke: "#e5e7eb" }}
                        tickLine={false}
                      />
                      <YAxis
                        tickFormatter={(v) => formatCurrency(v, true)}
                        tick={{ fontSize: 11, fill: "#9ca3af" }}
                        axisLine={{ stroke: "#e5e7eb" }}
                        tickLine={false}
                        width={65}
                      />
                      <Tooltip
                        formatter={(value: number, name: string) => [
                          formatCurrency(value, true),
                          name === "before" ? "Before" : "After",
                        ]}
                        contentStyle={{
                          borderRadius: "8px",
                          border: "1px solid #e5e7eb",
                          boxShadow: "0 4px 6px -1px rgba(0,0,0,.1)",
                        }}
                      />
                      <Legend
                        formatter={(value) => (value === "before" ? "Before" : "After")}
                        wrapperStyle={{ fontSize: "12px" }}
                      />
                      <Bar dataKey="before_exposure" fill="#94a3b8" radius={[3, 3, 0, 0]} name="before" />
                      <Bar dataKey="after_exposure" fill="#0066B3" radius={[3, 3, 0, 0]} name="after" />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              )}

              {/* Impact Breakdown Table */}
              {result.position_impacts?.length > 0 && (
                <div className="bg-[#0B1220] rounded-xl  border border-[#1E3A5F] overflow-hidden">
                  <div className="px-5 py-4 border-b border-[#1E3A5F]">
                    <h2 className="text-sm font-semibold text-slate-200">
                      Trade-Level Risk Impact
                      {result.is_fi_book && (
                        <span className="ml-2 text-[10px] font-bold uppercase tracking-widest text-databricks-red align-middle">
                          DV01 / CS01 included
                        </span>
                      )}
                    </h2>
                  </div>
                  <div className="overflow-x-auto">
                    <table className="w-full text-sm">
                      <thead>
                        <tr className="bg-white/[0.03] border-b border-[#1E3A5F]">
                          <th className="text-left px-5 py-3 text-xs font-semibold text-slate-400 uppercase tracking-wide">
                            Ticker
                          </th>
                          <th className="text-left px-5 py-3 text-xs font-semibold text-slate-400 uppercase tracking-wide">
                            Asset Class
                          </th>
                          <th className="text-right px-5 py-3 text-xs font-semibold text-slate-400 uppercase tracking-wide">
                            Trade Size
                          </th>
                          <th className="text-right px-5 py-3 text-xs font-semibold text-slate-400 uppercase tracking-wide">
                            VaR Impact
                          </th>
                          {result.is_fi_book && (
                            <>
                              <th className="text-right px-5 py-3 text-xs font-semibold text-slate-400 uppercase tracking-wide">
                                DV01 Impact
                              </th>
                              <th className="text-right px-5 py-3 text-xs font-semibold text-slate-400 uppercase tracking-wide">
                                CS01 Impact
                              </th>
                            </>
                          )}
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-[#143460]">
                        {result.position_impacts.map((row, i) => (
                          <tr key={i} className="hover:bg-white/[0.03] transition-colors">
                            <td className="px-5 py-3 font-mono font-bold text-white">
                              {row.ticker}
                            </td>
                            <td className="px-5 py-3">
                              <span className="text-xs font-medium text-slate-400 bg-[#143460] px-2 py-0.5 rounded-full">
                                {row.asset_class}
                              </span>
                            </td>
                            <td
                              className={`px-5 py-3 text-right font-mono font-semibold ${
                                row.delta_market_value >= 0 ? "text-emerald-400" : "text-red-400"
                              }`}
                            >
                              {row.delta_market_value >= 0 ? "+" : ""}
                              {formatCurrency(row.delta_market_value, true)}
                            </td>
                            <td
                              className={`px-5 py-3 text-right font-mono font-semibold ${
                                row.var_impact > 0 ? "text-red-400" : "text-emerald-400"
                              }`}
                            >
                              {row.var_impact > 0 ? "+" : ""}
                              {formatCurrency(row.var_impact, true)}
                            </td>
                            {result.is_fi_book && (
                              <>
                                <td
                                  className={`px-5 py-3 text-right font-mono font-semibold ${
                                    (row.dv01_impact ?? 0) > 0 ? "text-red-400" : (row.dv01_impact ?? 0) < 0 ? "text-emerald-400" : "text-slate-500"
                                  }`}
                                >
                                  {row.dv01_impact == null ? "—" :
                                    `${row.dv01_impact > 0 ? "+" : ""}${formatCurrency(row.dv01_impact, true)}`}
                                </td>
                                <td
                                  className={`px-5 py-3 text-right font-mono font-semibold ${
                                    (row.cs01_impact ?? 0) > 0 ? "text-red-400" : (row.cs01_impact ?? 0) < 0 ? "text-emerald-400" : "text-slate-500"
                                  }`}
                                >
                                  {row.cs01_impact == null ? "—" :
                                    `${row.cs01_impact > 0 ? "+" : ""}${formatCurrency(row.cs01_impact, true)}`}
                                </td>
                              </>
                            )}
                          </tr>
                        ))}
                      </tbody>
                      <tfoot className="border-t-2 border-[#1E3A5F] bg-white/[0.03]">
                        <tr>
                          <td colSpan={3} className="px-5 py-3 text-xs font-semibold text-slate-400 uppercase tracking-wide">
                            Total
                          </td>
                          <td
                            className={`px-5 py-3 text-right font-mono font-bold text-base ${
                              result.position_impacts.reduce((s, r) => s + r.var_impact, 0) > 0
                                ? "text-red-400"
                                : "text-emerald-400"
                            }`}
                          >
                            {result.position_impacts.reduce((s, r) => s + r.var_impact, 0) > 0 ? "+" : ""}
                            {formatCurrency(
                              result.position_impacts.reduce((s, r) => s + r.var_impact, 0),
                              true
                            )}
                          </td>
                          {result.is_fi_book && (
                            <>
                              <td className="px-5 py-3 text-right font-mono font-bold text-base text-white">
                                {(() => {
                                  const t = result.position_impacts.reduce((s, r) => s + (r.dv01_impact ?? 0), 0)
                                  return `${t >= 0 ? "+" : ""}${formatCurrency(t, true)}`
                                })()}
                              </td>
                              <td className="px-5 py-3 text-right font-mono font-bold text-base text-white">
                                {(() => {
                                  const t = result.position_impacts.reduce((s, r) => s + (r.cs01_impact ?? 0), 0)
                                  return `${t >= 0 ? "+" : ""}${formatCurrency(t, true)}`
                                })()}
                              </td>
                            </>
                          )}
                        </tr>
                      </tfoot>
                    </table>
                  </div>
                </div>
              )}
            </>
          )}
        </div>
      </div>
    </div>
  );
}
