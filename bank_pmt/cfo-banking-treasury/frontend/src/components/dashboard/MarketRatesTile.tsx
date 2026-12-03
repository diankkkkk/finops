import { useState, useEffect } from "react"
import {
  LineChart,
  Line,
  XAxis,
  YAxis,
  ResponsiveContainer,
  Tooltip,
  CartesianGrid,
  AreaChart,
  Area,
} from "recharts"
import {
  TrendingUp,
  TrendingDown,
  Minus,
  Database,
  RefreshCw,
  ExternalLink,
  MessageSquare,
} from "lucide-react"

/* ------------------------------------------------------------------ */
/*  Types                                                              */
/* ------------------------------------------------------------------ */

interface YieldCurvePoint {
  maturity: string
  yield: number
}

interface KeyRate {
  maturity: string
  rate: number | null
  change: number | null
  change_bps: number | null
}

interface RateTrendPoint {
  date: string
  "1M"?: number | null
  "2Y"?: number | null
  "10Y"?: number | null
  "30Y"?: number | null
}

export interface MarketContextData {
  source: string
  as_of_date: string
  yield_curve: YieldCurvePoint[]
  key_rates: KeyRate[]
  spread_2y_10y: number | null
  curve_shape: string
  rate_trends: RateTrendPoint[]
}

/* ------------------------------------------------------------------ */
/*  Sub-components                                                     */
/* ------------------------------------------------------------------ */

function CurveShapeBadge({ shape }: { shape: string }) {
  const cls =
    shape === "Normal"
      ? "bg-emerald-500/10 text-emerald-600 border-emerald-500/20"
      : shape === "Inverted"
        ? "bg-red-500/10 text-red-600 border-red-500/20"
        : "bg-amber-500/10 text-amber-600 border-amber-500/20"
  return (
    <span
      className={`text-[11px] font-semibold px-2 py-0.5 rounded-full border ${cls}`}
    >
      {shape}
    </span>
  )
}

function RateCard({ rate }: { rate: KeyRate }) {
  const bps = rate.change_bps
  const isUp = bps != null && bps > 0
  const isDown = bps != null && bps < 0
  const color = isUp
    ? "text-red-500"
    : isDown
      ? "text-emerald-500"
      : "text-muted-foreground"
  return (
    <div className="flex flex-col items-center p-2.5 rounded-lg bg-muted/40 border border-border/50 min-w-[70px]">
      <span className="text-[10px] font-semibold text-muted-foreground uppercase tracking-wider mb-1">
        {rate.maturity}
      </span>
      <span className="text-lg font-bold text-foreground tabular-nums">
        {rate.rate != null ? `${rate.rate.toFixed(2)}%` : "--"}
      </span>
      {bps != null && (
        <span className={`flex items-center gap-0.5 text-[11px] font-medium mt-0.5 ${color}`}>
          {isUp ? (
            <TrendingUp className="w-3 h-3" />
          ) : isDown ? (
            <TrendingDown className="w-3 h-3" />
          ) : (
            <Minus className="w-3 h-3" />
          )}
          {bps > 0 ? "+" : ""}
          {bps}bp
        </span>
      )}
    </div>
  )
}

function YieldCurveTooltip({
  active,
  payload,
  label,
}: {
  active?: boolean
  payload?: Array<{ value: number; name: string; color: string }>
  label?: string
}) {
  if (!active || !payload?.length) return null
  return (
    <div className="bg-foreground text-card text-xs rounded-md px-2.5 py-1.5 shadow-lg">
      <p className="font-medium mb-0.5">{label}</p>
      {payload.map((entry, i) => (
        <p key={i} style={{ color: entry.color }}>
          {entry.name}: {typeof entry.value === "number" ? entry.value.toFixed(2) : entry.value}%
        </p>
      ))}
    </div>
  )
}

const TREND_COLORS: Record<string, string> = {
  "1M": "#6366f1",
  "2Y": "#f59e0b",
  "10Y": "#3b82f6",
  "30Y": "#10b981",
}

/* ------------------------------------------------------------------ */
/*  Main Component                                                     */
/* ------------------------------------------------------------------ */

export function MarketRatesTile({ onOpenGenie }: { onOpenGenie?: (scriptId: string) => void }) {
  const [data, setData] = useState<MarketContextData | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  const fetchData = async () => {
    setLoading(true)
    setError(null)
    try {
      const res = await fetch("/api/market-context")
      if (!res.ok) throw new Error("Failed to fetch market data")
      const json: MarketContextData = await res.json()
      setData(json)
    } catch (e: any) {
      setError(e.message)
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    fetchData()
  }, [])

  if (loading) {
    return (
      <div className="bg-card rounded-lg border border-border overflow-hidden" style={{ borderTop: "3px solid #6366f1" }}>
        <div className="p-5">
          <div className="flex items-center gap-2 mb-4">
            <div className="h-4 w-32 bg-muted animate-pulse rounded" />
            <div className="h-4 w-20 bg-muted animate-pulse rounded" />
          </div>
          <div className="h-48 bg-muted animate-pulse rounded" />
        </div>
      </div>
    )
  }

  if (error || !data) {
    return (
      <div className="bg-card rounded-lg border border-border overflow-hidden" style={{ borderTop: "3px solid #6366f1" }}>
        <div className="p-5 text-center text-muted-foreground text-sm">
          <Database className="w-8 h-8 mx-auto mb-2 opacity-40" />
          <p>Market data unavailable</p>
          <button onClick={fetchData} className="text-primary text-xs mt-1 hover:underline">Retry</button>
        </div>
      </div>
    )
  }

  const yieldData = data.yield_curve
  const allYields = yieldData.map((d) => d.yield).filter((v) => v != null)
  const yMin = Math.min(...allYields) - 0.15
  const yMax = Math.max(...allYields) + 0.15

  // Format trend dates to short format
  const trendData = data.rate_trends.map((d) => {
    const parts = d.date.split("-")
    return { ...d, date: `${parts[1]}/${parts[2]}` }
  })

  return (
    <div
      className="bg-card rounded-lg border border-border overflow-hidden"
      style={{ borderTop: "3px solid #6366f1" }}
    >
      <div className="p-5">
        {/* Header with Marketplace branding */}
        <div className="flex flex-col sm:flex-row sm:items-start sm:justify-between gap-2 mb-4">
          <div>
            <div className="flex items-center gap-2 mb-1">
              <span className="text-xs font-medium text-muted-foreground uppercase tracking-wider">
                Market Rates
              </span>
              <CurveShapeBadge shape={data.curve_shape} />
            </div>
            <div className="flex items-center gap-2 mt-1.5">
              <span className="inline-flex items-center gap-1.5 text-[10px] font-semibold bg-indigo-500/10 text-indigo-600 border border-indigo-500/20 px-2 py-0.5 rounded-full">
                <Database className="w-3 h-3" />
                LIVE via Databricks Marketplace
              </span>
              <span className="text-[10px] text-muted-foreground/70 whitespace-nowrap">
                As of {data.as_of_date}
              </span>
            </div>
          </div>

          <div className="flex items-center gap-1 self-start">
            {onOpenGenie && (
              <button
                type="button"
                onClick={() => onOpenGenie("market_context")}
                title="Ask assistant — market rates"
                className="p-1.5 rounded hover:bg-primary/10 text-muted-foreground hover:text-primary transition-colors"
              >
                <MessageSquare className="w-3.5 h-3.5" />
              </button>
            )}
            <button
              type="button"
              onClick={fetchData}
              title="Refresh market data"
              className="p-1.5 rounded hover:bg-muted text-muted-foreground hover:text-foreground transition-colors"
            >
              <RefreshCw className="w-3.5 h-3.5" />
            </button>
          </div>
        </div>

        {/* Source attribution banner */}
        <div className="flex items-center gap-2 text-[10px] text-muted-foreground/80 bg-muted/30 border border-border/50 rounded-md px-3 py-1.5 mb-4">
          <ExternalLink className="w-3 h-3 shrink-0" />
          <span>
            Federal Reserve H.15 Selected Interest Rates | Real-time feed via{" "}
            <span className="font-semibold text-indigo-500">Databricks Marketplace</span>
            {" "}&middot; Updated weekly by the Federal Reserve
          </span>
        </div>

        {/* Key rates summary */}
        <div className="flex gap-2 mb-4 overflow-x-auto pb-1">
          {data.key_rates.map((rate) => (
            <RateCard key={rate.maturity} rate={rate} />
          ))}
          {data.spread_2y_10y != null && (
            <div className="flex flex-col items-center p-2.5 rounded-lg bg-muted/40 border border-border/50 min-w-[90px]">
              <span className="text-[10px] font-semibold text-muted-foreground uppercase tracking-wider mb-1">
                2Y-10Y Spread
              </span>
              <span
                className={`text-lg font-bold tabular-nums ${
                  data.spread_2y_10y < 0 ? "text-red-500" : "text-emerald-500"
                }`}
              >
                {data.spread_2y_10y > 0 ? "+" : ""}
                {(data.spread_2y_10y * 100).toFixed(0)}bp
              </span>
              <span className="text-[10px] text-muted-foreground mt-0.5">
                {data.spread_2y_10y < 0 ? "Inverted" : "Steepening"}
              </span>
            </div>
          )}
        </div>

        {/* Charts: Yield curve + Rate trends side by side */}
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
          {/* Yield Curve */}
          <div>
            <div className="text-[11px] font-semibold text-muted-foreground uppercase tracking-wider mb-2">
              Treasury Yield Curve
            </div>
            <div className="h-44">
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart
                  data={yieldData}
                  margin={{ top: 5, right: 10, bottom: 5, left: 10 }}
                >
                  <CartesianGrid
                    strokeDasharray="3 3"
                    stroke="hsl(var(--border))"
                    opacity={0.4}
                  />
                  <XAxis
                    dataKey="maturity"
                    tick={{ fill: "#94a3b8", fontSize: 10 }}
                    axisLine={false}
                    tickLine={false}
                  />
                  <YAxis
                    domain={[yMin, yMax]}
                    tick={{ fill: "#94a3b8", fontSize: 10 }}
                    axisLine={false}
                    tickLine={false}
                    width={38}
                    tickFormatter={(v: number) => `${v.toFixed(1)}%`}
                  />
                  <Tooltip content={<YieldCurveTooltip />} />
                  <Area
                    dataKey="yield"
                    name="Yield"
                    stroke="#6366f1"
                    fill="#6366f1"
                    fillOpacity={0.08}
                    strokeWidth={2.5}
                    dot={{ r: 3, fill: "#6366f1", stroke: "#fff", strokeWidth: 1.5 }}
                    activeDot={{ r: 5, fill: "#6366f1", stroke: "#fff", strokeWidth: 2 }}
                  />
                </AreaChart>
              </ResponsiveContainer>
            </div>
          </div>

          {/* Rate Trends (30-day) */}
          <div>
            <div className="text-[11px] font-semibold text-muted-foreground uppercase tracking-wider mb-2">
              30-Day Rate Trends
            </div>
            <div className="h-44">
              <ResponsiveContainer width="100%" height="100%">
                <LineChart
                  data={trendData}
                  margin={{ top: 5, right: 10, bottom: 5, left: 10 }}
                >
                  <CartesianGrid
                    strokeDasharray="3 3"
                    stroke="hsl(var(--border))"
                    opacity={0.4}
                  />
                  <XAxis
                    dataKey="date"
                    tick={{ fill: "#94a3b8", fontSize: 9 }}
                    axisLine={false}
                    tickLine={false}
                    interval={Math.max(0, Math.floor(trendData.length / 5) - 1)}
                  />
                  <YAxis
                    tick={{ fill: "#94a3b8", fontSize: 10 }}
                    axisLine={false}
                    tickLine={false}
                    width={38}
                    tickFormatter={(v: number) => `${v.toFixed(1)}%`}
                  />
                  <Tooltip content={<YieldCurveTooltip />} />
                  {Object.entries(TREND_COLORS).map(([key, color]) => (
                    <Line
                      key={key}
                      dataKey={key}
                      name={key}
                      stroke={color}
                      strokeWidth={1.8}
                      dot={false}
                      connectNulls
                    />
                  ))}
                </LineChart>
              </ResponsiveContainer>
            </div>
            {/* Legend */}
            <div className="flex items-center justify-center gap-4 mt-1">
              {Object.entries(TREND_COLORS).map(([key, color]) => (
                <div key={key} className="flex items-center gap-1">
                  <div
                    className="w-2.5 h-0.5 rounded-full"
                    style={{ backgroundColor: color }}
                  />
                  <span className="text-[10px] text-muted-foreground">{key}</span>
                </div>
              ))}
            </div>
          </div>
        </div>
      </div>
    </div>
  )
}
