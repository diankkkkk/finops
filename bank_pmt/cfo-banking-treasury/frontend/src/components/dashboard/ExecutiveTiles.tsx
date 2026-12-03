import { useState } from "react"
import {
  LineChart,
  Line,
  Area,
  AreaChart,
  XAxis,
  YAxis,
  ResponsiveContainer,
  Tooltip,
} from "recharts"
import {
  TrendingUp,
  TrendingDown,
  AlertTriangle,
  ChevronDown,
  ChevronUp,
  MessageSquare,
  Bell,
  CheckCircle2,
  Eye,
  AlertCircle,
  X,
} from "lucide-react"
import type {
  DashboardData,
  InsightItem,
  InsightSeverity,
  InsightStatus,
} from "../../lib/types/dashboard"
import { MarketRatesTile } from "./MarketRatesTile"

interface ExecutiveTilesProps {
  data?: DashboardData
  rawMetrics?: Record<string, any>
  /** Opens Genie-style drawer; pass script id (see treasury_genie_scripts) */
  onOpenGenie?: (scriptId: string) => void
  timeframeLabel?: string
}

/* ------------------------------------------------------------------ */
/*  Shared helpers                                                     */
/* ------------------------------------------------------------------ */

function MetricCard({
  borderColor,
  children,
  title,
  asOf,
  onAskAI,
}: {
  borderColor: string
  children: React.ReactNode
  title: string
  asOf?: string
  onAskAI?: () => void
}) {
  return (
    <div
      className="bg-card rounded-lg border border-border overflow-hidden"
      style={{ borderTop: `3px solid ${borderColor}` }}
    >
      <div className="p-5">
        <div className="flex items-start justify-between gap-2 mb-1.5">
          <div className="text-xs font-medium text-muted-foreground uppercase tracking-wider">
            {title}
          </div>
          <div className="flex items-center gap-1.5 shrink-0">
            {asOf && (
              <span className="text-[10px] text-muted-foreground/70 whitespace-nowrap">
                As of {asOf}
              </span>
            )}
            {onAskAI && (
              <button
                onClick={onAskAI}
                title={`Ask assistant — ${title}`}
                className="p-1 rounded hover:bg-primary/10 text-muted-foreground hover:text-primary transition-colors"
              >
                <MessageSquare className="w-3.5 h-3.5" />
              </button>
            )}
          </div>
        </div>
        {children}
      </div>
    </div>
  )
}

function ChangeIndicator({ text, positive }: { text: string; positive: boolean }) {
  return (
    <div
      className={`flex items-center gap-1 text-xs mt-2 ${
        positive ? "text-status-green" : "text-status-red"
      }`}
    >
      {positive ? (
        <TrendingUp className="w-3.5 h-3.5" />
      ) : (
        <TrendingDown className="w-3.5 h-3.5" />
      )}
      <span>{text}</span>
    </div>
  )
}

function MiniTooltip({
  active,
  payload,
  label,
  unit,
}: {
  active?: boolean
  payload?: Array<{ value: number; name: string; color: string }>
  label?: string
  unit?: string
}) {
  if (!active || !payload?.length) return null
  return (
    <div className="bg-foreground text-card text-xs rounded-md px-2.5 py-1.5 shadow-lg">
      <p className="font-medium mb-0.5">{label}</p>
      {payload.map((entry, i) => (
        <p key={i} style={{ color: entry.color }}>
          {entry.name}: {unit}
          {typeof entry.value === "number" ? entry.value.toFixed(2) : entry.value}
        </p>
      ))}
    </div>
  )
}

function Sparkline({
  labels,
  values,
  color,
  height = 32,
}: {
  labels: string[]
  values: number[]
  color: string
  height?: number
}) {
  if (!labels?.length || !values?.length) return null
  const chartData = labels.map((l, i) => ({ label: l, value: values[i] ?? 0 }))
  return (
    <div style={{ height }}>
      <ResponsiveContainer width="100%" height="100%">
        <AreaChart data={chartData} margin={{ top: 2, bottom: 0, left: 0, right: 0 }}>
          <Area
            dataKey="value"
            stroke={color}
            fill={color}
            fillOpacity={0.08}
            strokeWidth={1.5}
            dot={false}
          />
        </AreaChart>
      </ResponsiveContainer>
    </div>
  )
}

function statusBadgeClass(cls?: string): string {
  switch (cls) {
    case "green":
      return "bg-status-green/10 text-status-green"
    case "yellow":
      return "bg-status-yellow/10 text-status-yellow"
    case "red":
      return "bg-status-red/10 text-status-red"
    default:
      return "bg-muted text-muted-foreground"
  }
}

/* ------------------------------------------------------------------ */
/*  Fed Reserve Balance                                                */
/* ------------------------------------------------------------------ */

function FedReserveTile({
  raw,
  fallback,
  onAskAI,
}: {
  raw?: Record<string, any>
  fallback: DashboardData["fedReserve"]
  onAskAI?: () => void
}) {
  const [showTransactions, setShowTransactions] = useState(false)

  const balance = raw?.current_balance_b ?? fallback.currentBalance
  const changeText =
    raw?.change_text ?? `+$${fallback.changeFromOpen.toFixed(0)}M from open`
  const changeUp = raw?.change_up ?? fallback.changeFromOpen > 0

  const chartLabels: string[] =
    raw?.chart_labels ?? fallback.trend.map((d) => d.time)
  const chartActual: number[] =
    raw?.chart_actual ?? fallback.trend.map((d) => d.actual)
  const chartForecast: number[] =
    raw?.chart_forecast ?? fallback.trend.map((d) => d.forecast)

  const chartData = chartLabels.map((time, i) => ({
    time,
    actual: chartActual[i] ?? null,
    forecast: chartForecast[i] ?? null,
  }))

  const allVals = [...chartActual, ...chartForecast].filter(
    (v): v is number => v != null && isFinite(v)
  )
  const yMin = allVals.length ? Math.min(...allVals) : 0
  const yMax = allVals.length ? Math.max(...allVals) : 1
  const pad = (yMax - yMin) * 0.15 || 0.1

  const transactions: any[] = raw?.transactions ?? []

  return (
    <MetricCard
      borderColor="hsl(152,55%,41%)"
      title="Fed Reserve Balance"
      asOf={raw?.as_of}
      onAskAI={onAskAI}
    >
      <div className="flex items-baseline gap-1.5">
        <span className="text-3xl font-bold text-foreground">
          ${balance?.toFixed(2) ?? "—"}
        </span>
        <span className="text-lg text-muted-foreground font-medium">B</span>
      </div>

      <ChangeIndicator text={changeText} positive={changeUp} />

      {/* Intraday trend: actual vs forecast */}
      {chartData.length > 0 && (
        <div className="h-24 mt-3">
          <ResponsiveContainer width="100%" height="100%">
            <LineChart data={chartData} margin={{ bottom: 2, left: 4, right: 4 }}>
              <YAxis
                domain={[yMin - pad, yMax + pad]}
                tick={{ fill: "#94a3b8", fontSize: 9 }}
                axisLine={false}
                tickLine={false}
                width={34}
                tickFormatter={(v: number) => `$${v.toFixed(1)}B`}
              />
              <XAxis
                dataKey="time"
                tick={{ fill: "#94a3b8", fontSize: 9 }}
                axisLine={false}
                tickLine={false}
              />
              <Tooltip content={<MiniTooltip unit="$" />} />
              <Line
                dataKey="actual"
                name="Actual"
                stroke="hsl(152,55%,41%)"
                strokeWidth={2}
                dot={false}
                connectNulls
              />
              <Line
                dataKey="forecast"
                name="Forecast"
                stroke="hsl(217,91%,60%)"
                strokeWidth={1.5}
                strokeDasharray="4 4"
                dot={false}
                connectNulls
              />
            </LineChart>
          </ResponsiveContainer>
        </div>
      )}

      {/* 7-day lookback sparkline */}
      {raw?.lookback_7d_b && (
        <div className="mt-2">
          <span className="text-[10px] text-muted-foreground uppercase tracking-wider">
            7-Day Lookback
          </span>
          <Sparkline
            labels={raw.lookback_7d_labels ?? []}
            values={raw.lookback_7d_b}
            color="hsl(152,55%,41%)"
          />
        </div>
      )}

      {/* Projected EOD / Daylight OD Cap / Status */}
      <div className="mt-3 pt-3 border-t border-border space-y-1.5">
        {raw?.trend_to_eod && (
          <div className="flex justify-between text-sm">
            <span className="text-muted-foreground">Trend to EOD</span>
            <span className="font-medium text-foreground">{raw.trend_to_eod}</span>
          </div>
        )}
        {raw?.projected_eod_b != null && (
          <div className="flex justify-between text-sm">
            <span className="text-muted-foreground">Projected EOD</span>
            <span className="font-medium text-foreground">
              ${raw.projected_eod_b.toFixed(2)}B
            </span>
          </div>
        )}
        {raw?.daylight_od_cap_m != null && (
          <div className="flex justify-between text-sm">
            <span className="text-muted-foreground">Daylight OD Cap</span>
            <span className="font-medium text-foreground">
              ${raw.daylight_od_cap_m}M
            </span>
          </div>
        )}
        {raw?.status && (
          <div className="flex justify-between items-center text-sm">
            <span className="text-muted-foreground">Status</span>
            <span
              className={`text-xs font-semibold px-2 py-0.5 rounded-full ${statusBadgeClass(raw.status_class)}`}
            >
              {raw.status}
            </span>
          </div>
        )}
      </div>

      {/* Transactions link + modal */}
      {transactions.length > 0 && (
        <>
          <button
            onClick={() => setShowTransactions(true)}
            className="flex items-center gap-1 text-xs text-primary font-medium mt-3 hover:underline"
          >
            <Eye className="w-3.5 h-3.5" />
            View pending &amp; settled transactions ({transactions.length})
          </button>

          {showTransactions && (
            <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 backdrop-blur-sm">
              <div className="bg-card border border-border rounded-xl shadow-2xl w-full max-w-2xl max-h-[80vh] flex flex-col m-4">
                <div className="flex items-center justify-between px-5 py-4 border-b border-border">
                  <h3 className="text-sm font-semibold text-foreground">
                    Fed Reserve Transactions
                  </h3>
                  <button
                    onClick={() => setShowTransactions(false)}
                    className="p-1 rounded hover:bg-muted transition-colors"
                  >
                    <X className="w-4 h-4 text-muted-foreground" />
                  </button>
                </div>
                <div className="overflow-auto flex-1 p-4">
                  <table className="w-full text-sm">
                    <thead>
                      <tr className="border-b border-border text-left">
                        <th className="pb-2 text-xs font-medium text-muted-foreground uppercase">
                          ID
                        </th>
                        <th className="pb-2 text-xs font-medium text-muted-foreground uppercase">
                          Type
                        </th>
                        <th className="pb-2 text-xs font-medium text-muted-foreground uppercase">
                          Status
                        </th>
                        <th className="pb-2 text-xs font-medium text-muted-foreground uppercase text-right">
                          Amount ($M)
                        </th>
                        <th className="pb-2 text-xs font-medium text-muted-foreground uppercase">
                          Counterparty
                        </th>
                        <th className="pb-2 text-xs font-medium text-muted-foreground uppercase">
                          Value Date
                        </th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-border/60">
                      {transactions.map((tx: any) => (
                        <tr key={tx.id} className="hover:bg-muted/30">
                          <td className="py-2 text-foreground font-mono text-xs">
                            {tx.id}
                          </td>
                          <td className="py-2 text-foreground">{tx.type}</td>
                          <td className="py-2">
                            <span
                              className={`text-xs font-medium px-1.5 py-0.5 rounded ${
                                tx.status === "settled"
                                  ? "bg-status-green/10 text-status-green"
                                  : tx.status === "pending"
                                    ? "bg-status-yellow/10 text-status-yellow"
                                    : "bg-muted text-muted-foreground"
                              }`}
                            >
                              {tx.status}
                            </span>
                          </td>
                          <td className="py-2 text-right font-medium text-foreground">
                            {tx.amount_m}
                          </td>
                          <td className="py-2 text-foreground">{tx.counterparty}</td>
                          <td className="py-2 text-muted-foreground">{tx.value_date}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            </div>
          )}
        </>
      )}
    </MetricCard>
  )
}

/* ------------------------------------------------------------------ */
/*  Consolidated Cash                                                  */
/* ------------------------------------------------------------------ */

function ConsolidatedCashTile({
  raw,
  fallback,
  onAskAI,
}: {
  raw?: Record<string, any>
  fallback: DashboardData["consolidatedCash"]
  onAskAI?: () => void
}) {
  const total = raw?.total_b ?? fallback.total
  const changeText =
    raw?.change_text ?? `+${fallback.changePercent.toFixed(1)}% DoD`
  const changeUp = raw?.change_up ?? fallback.changePercent > 0

  const breakdown = raw
    ? [
        { label: "Fed Reserve", value: raw.fed_b },
        { label: "Operating", value: raw.operating_b },
        { label: "Correspondent", value: raw.correspondent_b },
        { label: "Sweep", value: raw.sweep_b },
      ].filter((b) => b.value != null)
    : fallback.breakdown

  const pct = raw?.cash_limit_pct ?? 0
  const limitColor =
    pct > 90 ? "bg-status-red" : pct > 80 ? "bg-status-yellow" : "bg-status-green"
  const limitTextColor =
    pct > 90 ? "text-status-red" : pct > 80 ? "text-status-yellow" : "text-status-green"

  return (
    <MetricCard
      borderColor="hsl(152,55%,41%)"
      title="Consolidated Cash"
      asOf={raw?.as_of}
      onAskAI={onAskAI}
    >
      <div className="flex items-baseline gap-1.5">
        <span className="text-3xl font-bold text-foreground">
          ${total?.toFixed(2) ?? "—"}
        </span>
        <span className="text-lg text-muted-foreground font-medium">B</span>
      </div>

      <ChangeIndicator text={changeText} positive={changeUp} />

      {/* Breakdown */}
      <div className="mt-4 space-y-1.5">
        {breakdown.map((item) => (
          <div key={item.label} className="flex justify-between text-sm">
            <span className="text-muted-foreground">{item.label}</span>
            <span className="font-medium text-foreground">
              ${item.value.toFixed(2)}B
            </span>
          </div>
        ))}
      </div>

      {/* Cash Limit utilisation bar */}
      {raw?.cash_limit_b != null && (
        <div className="mt-4 pt-3 border-t border-border">
          <div className="flex justify-between items-center text-xs mb-1.5">
            <span className="text-muted-foreground">Cash Limit Utilization</span>
            <span className={`font-semibold ${limitTextColor}`}>
              {pct.toFixed(1)}%
            </span>
          </div>
          <div className="h-2.5 bg-muted rounded-full overflow-hidden">
            <div
              className={`h-full rounded-full transition-all ${limitColor}`}
              style={{ width: `${Math.min(pct, 100)}%` }}
            />
          </div>
          <div className="flex justify-between text-[10px] text-muted-foreground mt-1">
            <span>$0</span>
            <span>${raw.cash_limit_b.toFixed(1)}B limit</span>
          </div>
          {raw.cash_limit_status && (
            <div className="flex justify-end mt-1">
              <span
                className={`text-[10px] font-medium px-1.5 py-0.5 rounded ${statusBadgeClass(
                  pct > 90 ? "red" : pct > 80 ? "yellow" : "green"
                )}`}
              >
                {raw.cash_limit_status}
              </span>
            </div>
          )}
        </div>
      )}

      {/* 7-day lookback sparkline */}
      {raw?.lookback_7d_b && (
        <div className="mt-3">
          <span className="text-[10px] text-muted-foreground uppercase tracking-wider">
            7-Day Lookback
          </span>
          <Sparkline
            labels={raw.lookback_7d_labels ?? []}
            values={raw.lookback_7d_b}
            color="hsl(152,55%,41%)"
          />
        </div>
      )}

      {raw?.trend_to_eod && (
        <div className="flex justify-between text-sm mt-2">
          <span className="text-muted-foreground">Trend to EOD</span>
          <span className="font-medium text-foreground">{raw.trend_to_eod}</span>
        </div>
      )}
    </MetricCard>
  )
}

/* ------------------------------------------------------------------ */
/*  Core Deposits                                                      */
/* ------------------------------------------------------------------ */

function CoreDepositsTile({
  raw,
  fallback,
  onAskAI,
}: {
  raw?: Record<string, any>
  fallback: DashboardData["coreDeposits"]
  onAskAI?: () => void
}) {
  const total = raw?.total_b ?? fallback.total
  const changeText =
    raw?.change_text ?? `${fallback.changePercent}% WoW`
  const changeUp = raw?.change_up ?? fallback.changePercent > 0

  const chartLabels: string[] =
    raw?.chart_labels ?? fallback.trend.map((d) => d.week)
  const chartValues: number[] =
    raw?.chart_values ?? fallback.trend.map((d) => d.value)
  const chartData = chartLabels.map((label, i) => ({
    label,
    value: chartValues[i] ?? 0,
  }))

  const yVals = chartValues.filter((v): v is number => v != null && isFinite(v))
  const yMin = yVals.length ? Math.min(...yVals) : 0
  const yMax = yVals.length ? Math.max(...yVals) : 1
  const pad = (yMax - yMin) * 0.15 || 0.5

  return (
    <MetricCard
      borderColor="hsl(25,95%,53%)"
      title="Core Deposits"
      asOf={raw?.as_of}
      onAskAI={onAskAI}
    >
      <div className="flex items-baseline gap-1.5">
        <span className="text-3xl font-bold text-foreground">
          ${total?.toFixed(1) ?? "—"}
        </span>
        <span className="text-lg text-muted-foreground font-medium">B</span>
      </div>

      <ChangeIndicator text={changeText} positive={changeUp} />

      {/* Insured vs Uninsured breakdown */}
      {(raw?.insured_b != null || raw?.uninsured_b != null) && (
        <div className="mt-3 flex gap-3">
          <div className="flex-1 bg-status-green/5 border border-status-green/20 rounded-lg px-3 py-2">
            <div className="text-[10px] uppercase tracking-wider text-status-green font-medium">
              Insured
            </div>
            <div className="text-base font-bold text-foreground mt-0.5">
              ${raw?.insured_b?.toFixed(1) ?? "—"}B
            </div>
            <div className="text-xs text-muted-foreground">
              {raw?.insured_pct?.toFixed(1) ?? "—"}%
            </div>
          </div>
          <div className="flex-1 bg-status-yellow/5 border border-status-yellow/20 rounded-lg px-3 py-2">
            <div className="text-[10px] uppercase tracking-wider text-status-yellow font-medium">
              Uninsured
            </div>
            <div className="text-base font-bold text-foreground mt-0.5">
              ${raw?.uninsured_b?.toFixed(1) ?? "—"}B
            </div>
            <div className="text-xs text-muted-foreground">
              {raw?.uninsured_pct?.toFixed(1) ?? "—"}%
            </div>
          </div>
        </div>
      )}

      {/* Intraday trend chart */}
      {chartData.length > 0 && (
        <div className="h-20 mt-3">
          <ResponsiveContainer width="100%" height="100%">
            <AreaChart data={chartData} margin={{ bottom: 2, left: 4, right: 4 }}>
              <XAxis
                dataKey="label"
                tick={{ fill: "#94a3b8", fontSize: 9 }}
                axisLine={false}
                tickLine={false}
              />
              <YAxis
                domain={[yMin - pad, yMax + pad]}
                tick={{ fill: "#94a3b8", fontSize: 9 }}
                axisLine={false}
                tickLine={false}
                width={34}
                tickFormatter={(v: number) => `$${v.toFixed(0)}B`}
              />
              <Tooltip content={<MiniTooltip unit="$" />} />
              <Area
                dataKey="value"
                name="Deposits"
                stroke="hsl(25,95%,53%)"
                fill="hsl(25,95%,53%)"
                fillOpacity={0.1}
                strokeWidth={2}
              />
            </AreaChart>
          </ResponsiveContainer>
        </div>
      )}

      {/* 7-day lookback sparkline */}
      {raw?.lookback_7d_b && (
        <div className="mt-2">
          <span className="text-[10px] text-muted-foreground uppercase tracking-wider">
            7-Day Lookback
          </span>
          <Sparkline
            labels={raw.lookback_7d_labels ?? []}
            values={raw.lookback_7d_b}
            color="hsl(25,95%,53%)"
          />
        </div>
      )}

      {/* Cost of funds */}
      {raw?.cost_of_funds_pct != null && (
        <div className="mt-2 pt-2 border-t border-border flex justify-between text-sm">
          <span className="text-muted-foreground">Cost of Funds</span>
          <span className="font-medium text-foreground">
            {raw.cost_of_funds_pct.toFixed(2)}%
          </span>
        </div>
      )}
    </MetricCard>
  )
}

/* ------------------------------------------------------------------ */
/*  Regulatory Headroom                                                */
/* ------------------------------------------------------------------ */

function RegulatoryTile({
  raw,
  fallback,
  onAskAI,
}: {
  raw?: Record<string, any>
  fallback: DashboardData["regulatory"]
  onAskAI?: () => void
}) {
  const lcrPct = raw?.lcr_pct ?? (parseFloat(fallback.metrics[0]?.value) || 0)
  const nsfrPct = raw?.nsfr_pct ?? (parseFloat(fallback.metrics[1]?.value) || 0)
  const ilstDays = raw?.ilst_days ?? fallback.metrics[2]?.value ?? "—"

  const boardLimit = raw?.limit_board_pct ?? 105
  const alcoLimit = raw?.limit_alco_pct ?? 110
  const treasuryLimit = raw?.limit_treasury_pct ?? 115

  const scaleMin = 100
  const scaleMax = 120
  const clampPos = (v: number) =>
    Math.max(0, Math.min(100, ((v - scaleMin) / (scaleMax - scaleMin)) * 100))

  const boardPos = clampPos(boardLimit)
  const alcoPos = clampPos(alcoLimit)
  const treasuryPos = clampPos(treasuryLimit)
  const currentPos = clampPos(lcrPct)

  const lcrZoneColor =
    lcrPct < boardLimit
      ? "text-status-red"
      : lcrPct < alcoLimit
        ? "text-status-yellow"
        : lcrPct >= treasuryLimit
          ? "text-status-green"
          : "text-status-yellow"

  const projectionData = (raw?.projection_7d_labels ?? []).map(
    (label: string, i: number) => ({
      label,
      lcr: raw?.lcr_7d_projection_pct?.[i] ?? null,
      nsfr: raw?.nsfr_7d_projection_pct?.[i] ?? null,
    })
  )

  const lcrSurplus = raw?.lcr_surplus_b ?? fallback.lcrSurplus
  const totalHqla = raw?.total_hqla_b ?? fallback.totalHQLA

  return (
    <MetricCard
      borderColor="hsl(25,95%,53%)"
      title="Regulatory Headroom"
      asOf={raw?.as_of}
      onAskAI={onAskAI}
    >
      {/* LCR / NSFR / ILST headline metrics */}
      <div className="flex items-center gap-4 mt-1">
        <div className="text-center flex-1">
          <div className="text-xs font-medium text-muted-foreground uppercase">LCR</div>
          <div className={`text-xl font-bold mt-0.5 ${lcrZoneColor}`}>{lcrPct}%</div>
        </div>
        <div className="text-center flex-1">
          <div className="text-xs font-medium text-muted-foreground uppercase">NSFR</div>
          <div className="text-xl font-bold text-foreground mt-0.5">{nsfrPct}%</div>
        </div>
        <div className="text-center flex-1">
          <div className="text-xs font-medium text-muted-foreground uppercase">ILST</div>
          <div className="text-xl font-bold text-foreground mt-0.5">
            {typeof ilstDays === "number" ? `${ilstDays}d` : ilstDays}
          </div>
        </div>
      </div>

      {/* Cascading limits gauge */}
      <div className="mt-4 pt-3 border-t border-border">
        <div className="text-[10px] text-muted-foreground uppercase tracking-wider mb-2">
          LCR Cascading Limits
        </div>
        <div className="relative h-6 bg-muted rounded-full overflow-hidden">
          {/* Red zone: 100% → Board */}
          <div
            className="absolute inset-y-0 left-0 bg-status-red/15 rounded-l-full"
            style={{ width: `${boardPos}%` }}
          />
          {/* Yellow zone: Board → ALCO */}
          <div
            className="absolute inset-y-0 bg-status-yellow/15"
            style={{ left: `${boardPos}%`, width: `${alcoPos - boardPos}%` }}
          />
          {/* Gold zone: ALCO → Treasury */}
          <div
            className="absolute inset-y-0 bg-status-yellow/8"
            style={{ left: `${alcoPos}%`, width: `${treasuryPos - alcoPos}%` }}
          />
          {/* Green zone: Treasury → end */}
          <div
            className="absolute inset-y-0 bg-status-green/15 rounded-r-full"
            style={{ left: `${treasuryPos}%`, right: "0" }}
          />
          {/* Current value marker */}
          <div
            className="absolute inset-y-0 w-1 bg-foreground rounded-full z-10"
            style={{ left: `${currentPos}%` }}
          />
        </div>
        <div className="relative h-5 mt-0.5 text-[9px]">
          <span
            className="absolute text-status-red font-medium"
            style={{ left: `${boardPos}%`, transform: "translateX(-50%)" }}
          >
            Board {boardLimit}%
          </span>
          <span
            className="absolute text-status-yellow font-medium"
            style={{ left: `${alcoPos}%`, transform: "translateX(-50%)" }}
          >
            ALCO {alcoLimit}%
          </span>
          <span
            className="absolute text-status-green font-medium"
            style={{ left: `${treasuryPos}%`, transform: "translateX(-50%)" }}
          >
            Treas {treasuryLimit}%
          </span>
        </div>
      </div>

      {/* 7-day projection chart */}
      {projectionData.length > 0 && (
        <div className="mt-3">
          <div className="text-[10px] text-muted-foreground uppercase tracking-wider mb-1">
            7-Day Projection
          </div>
          <div className="h-16">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart
                data={projectionData}
                margin={{ top: 2, bottom: 0, left: 0, right: 4 }}
              >
                <XAxis
                  dataKey="label"
                  tick={{ fill: "#94a3b8", fontSize: 8 }}
                  axisLine={false}
                  tickLine={false}
                />
                <Tooltip content={<MiniTooltip unit="" />} />
                <Line
                  dataKey="lcr"
                  name="LCR"
                  stroke="hsl(25,95%,53%)"
                  strokeWidth={1.5}
                  dot={false}
                  connectNulls
                />
                <Line
                  dataKey="nsfr"
                  name="NSFR"
                  stroke="hsl(217,91%,60%)"
                  strokeWidth={1.5}
                  strokeDasharray="3 3"
                  dot={false}
                  connectNulls
                />
              </LineChart>
            </ResponsiveContainer>
          </div>
          <div className="flex items-center gap-4 mt-1 text-[10px] text-muted-foreground">
            <span className="flex items-center gap-1">
              <span className="w-3 h-0.5 bg-[hsl(25,95%,53%)] inline-block rounded" />
              LCR
            </span>
            <span className="flex items-center gap-1">
              <span className="w-3 h-0.5 bg-[hsl(217,91%,60%)] inline-block rounded border-dashed" />
              NSFR
            </span>
          </div>
        </div>
      )}

      {/* Summary metrics */}
      <div className="mt-3 pt-3 border-t border-border space-y-1.5">
        {lcrSurplus != null && (
          <div className="flex justify-between text-sm">
            <span className="text-muted-foreground">LCR Surplus</span>
            <span className="font-medium text-status-green">
              +${lcrSurplus.toFixed(1)}B
            </span>
          </div>
        )}
        {totalHqla != null && (
          <div className="flex justify-between text-sm">
            <span className="text-muted-foreground">Total HQLA</span>
            <span className="font-medium text-foreground">${totalHqla.toFixed(1)}B</span>
          </div>
        )}
        {raw?.net_cash_outflow_b != null && (
          <div className="flex justify-between text-sm">
            <span className="text-muted-foreground">Net Cash Outflow</span>
            <span className="font-medium text-foreground">
              ${raw.net_cash_outflow_b.toFixed(1)}B
            </span>
          </div>
        )}
      </div>

    </MetricCard>
  )
}

/* ------------------------------------------------------------------ */
/*  Active Alerts                                                      */
/* ------------------------------------------------------------------ */

const severityStyles: Record<string, { dot: string; text: string; badge: string }> = {
  critical: {
    dot: "bg-status-red",
    text: "text-status-red",
    badge: "bg-status-red/10 text-status-red border-status-red/20",
  },
  warning: {
    dot: "bg-status-yellow",
    text: "text-status-yellow",
    badge: "bg-status-yellow/10 text-status-yellow border-status-yellow/20",
  },
  info: {
    dot: "bg-status-blue",
    text: "text-status-blue",
    badge: "bg-status-blue/10 text-status-blue border-status-blue/20",
  },
}

function alertRowSeverity(cls?: string): string {
  if (cls === "red" || cls === "critical") return "critical"
  if (cls === "yellow" || cls === "warning") return "warning"
  return "info"
}

function AlertsTile({
  raw,
  fallback,
  onAskAI,
}: {
  raw?: Record<string, any>
  fallback: DashboardData["alerts"]
  onAskAI?: () => void
}) {
  const [expanded, setExpanded] = useState(false)

  const criticalCount = raw?.critical ?? fallback.criticalCount
  const warningCount = raw?.warning ?? fallback.warningCount
  const infoCount = raw?.info ?? fallback.infoCount
  const total = criticalCount + warningCount + infoCount

  const criticalLabel = raw?.critical_label ?? "Address today"
  const warningLabel = raw?.warning_label ?? "Next 7 days"

  const rows: Array<{ label: string; value: string; class?: string }> =
    raw?.rows ??
    fallback.alerts.map((a) => ({ label: a.label, value: a.value, class: a.severity }))

  const displayRows = expanded ? rows : rows.slice(0, 4)

  return (
    <MetricCard
      borderColor="hsl(0,84%,60%)"
      title="Active Alerts"
      asOf={raw?.as_of}
      onAskAI={onAskAI}
    >
      <div className="flex items-baseline gap-1.5">
        <span className="text-3xl font-bold text-foreground">{total}</span>
      </div>

      {/* Count breakdown */}
      <div className="flex items-center gap-3 text-xs mt-2 flex-wrap">
        <span className="flex items-center gap-1">
          <span className="w-2 h-2 rounded-full bg-status-red" />
          <span className="text-status-red font-medium">
            {criticalCount} Critical
          </span>
        </span>
        <span className="flex items-center gap-1">
          <span className="w-2 h-2 rounded-full bg-status-yellow" />
          <span className="text-status-yellow font-medium">
            {warningCount} Warning
          </span>
        </span>
        <span className="flex items-center gap-1">
          <span className="w-2 h-2 rounded-full bg-status-blue" />
          <span className="text-status-blue font-medium">{infoCount} Info</span>
        </span>
      </div>

      {/* Legend */}
      <div className="mt-2 space-y-0.5 text-[10px] text-muted-foreground/70">
        <div>
          <span className="font-semibold text-status-red">CRITICAL</span> ={" "}
          {criticalLabel} (limit blown)
        </div>
        <div>
          <span className="font-semibold text-status-yellow">WARNING</span> ={" "}
          {warningLabel} (projected breach)
        </div>
      </div>

      {/* Alert rows */}
      <div className="mt-3 space-y-0">
        {displayRows.map((alert, i) => {
          const sev = alertRowSeverity(alert.class)
          const style = severityStyles[sev] ?? severityStyles.info
          return (
            <div
              key={i}
              className="flex items-start gap-2.5 py-2.5 border-b border-border/60 last:border-b-0"
            >
              <div className={`w-2 h-2 rounded-full mt-1.5 shrink-0 ${style.dot}`} />
              <div className="flex-1 min-w-0">
                <div className="flex items-center justify-between gap-2">
                  <span className="text-sm text-foreground truncate">{alert.label}</span>
                  <span className={`text-xs font-semibold shrink-0 ${style.text}`}>
                    {alert.value}
                  </span>
                </div>
              </div>
            </div>
          )
        })}
      </div>

      {rows.length > 4 && (
        <button
          onClick={() => setExpanded(!expanded)}
          className="flex items-center gap-1 text-xs text-primary font-medium mt-3 hover:underline"
        >
          {expanded ? (
            <>
              Show less <ChevronUp className="w-3 h-3" />
            </>
          ) : (
            <>
              View all {rows.length} alerts <ChevronDown className="w-3 h-3" />
            </>
          )}
        </button>
      )}
    </MetricCard>
  )
}

/* ------------------------------------------------------------------ */
/*  Insights & Alerts (unchanged)                                      */
/* ------------------------------------------------------------------ */

const severityConfig: Record<
  InsightSeverity,
  { border: string; bg: string; badgeBg: string; badgeText: string; dotColor: string }
> = {
  green: {
    border: "border-l-status-green",
    bg: "hover:bg-status-green/5",
    badgeBg: "bg-status-green/10",
    badgeText: "text-status-green",
    dotColor: "bg-status-green",
  },
  blue: {
    border: "border-l-status-blue",
    bg: "hover:bg-status-blue/5",
    badgeBg: "bg-status-blue/10",
    badgeText: "text-status-blue",
    dotColor: "bg-status-blue",
  },
  yellow: {
    border: "border-l-status-yellow",
    bg: "hover:bg-status-yellow/5",
    badgeBg: "bg-status-yellow/10",
    badgeText: "text-status-yellow",
    dotColor: "bg-status-yellow",
  },
  red: {
    border: "border-l-status-red",
    bg: "hover:bg-status-red/5",
    badgeBg: "bg-status-red/10",
    badgeText: "text-status-red",
    dotColor: "bg-status-red",
  },
}

const statusConfig: Record<InsightStatus, { icon: React.ElementType; color: string }> = {
  Acknowledged: { icon: CheckCircle2, color: "text-status-green" },
  "Under Review": { icon: Eye, color: "text-status-blue" },
  "Action Required": { icon: AlertCircle, color: "text-status-yellow" },
  Escalated: { icon: AlertTriangle, color: "text-status-red" },
}

function InsightsSection({
  data,
  onOpenGenie,
}: {
  data: DashboardData["insights"]
  onOpenGenie?: (scriptId: string) => void
}) {
  const [expandedIdx, setExpandedIdx] = useState<number | null>(null)
  const [showAll, setShowAll] = useState(false)
  const displayed = showAll ? data.items : data.items.slice(0, 5)

  return (
    <div className="bg-card rounded-lg border border-border overflow-hidden">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between px-5 py-4 border-b border-border gap-2">
        <div className="flex items-center gap-3 min-w-0">
          <div className="flex items-center gap-2 min-w-0">
            <Bell className="w-4 h-4 text-primary shrink-0" />
            <h3 className="text-sm font-semibold text-foreground truncate">Insights &amp; Alerts</h3>
          </div>
          <span className="bg-primary/10 text-primary text-xs font-bold px-2 py-0.5 rounded-full shrink-0">
            {data.items.length}
          </span>
        </div>
        <div className="flex items-center gap-2 sm:gap-3 flex-wrap">
          {data.countByStatus.escalated > 0 && (
            <span className="flex items-center gap-1 text-xs font-medium text-status-red">
              <span className="w-1.5 h-1.5 rounded-full bg-status-red" />
              {data.countByStatus.escalated} Escalated
            </span>
          )}
          {data.countByStatus.actionRequired > 0 && (
            <span className="flex items-center gap-1 text-xs font-medium text-status-yellow">
              <span className="w-1.5 h-1.5 rounded-full bg-status-yellow" />
              {data.countByStatus.actionRequired} Action Required
            </span>
          )}
          {data.countByStatus.underReview > 0 && (
            <span className="flex items-center gap-1 text-xs font-medium text-status-blue">
              <span className="w-1.5 h-1.5 rounded-full bg-status-blue" />
              {data.countByStatus.underReview} Review
            </span>
          )}
          {onOpenGenie && (
            <button
              type="button"
              onClick={() => onOpenGenie("insights_alerts")}
              title="Ask assistant about insights"
              className="p-1.5 rounded-lg hover:bg-primary/10 text-muted-foreground hover:text-primary transition-colors shrink-0 sm:ml-1"
            >
              <MessageSquare className="w-3.5 h-3.5" />
            </button>
          )}
        </div>
      </div>
      <div className="divide-y divide-border">
        {displayed.map((insight: InsightItem, idx: number) => {
          const sev = severityConfig[insight.severity]
          const isExpanded = expandedIdx === idx
          const StatusIcon = statusConfig[insight.status].icon
          return (
            <div key={insight.id}>
              <button
                onClick={() => setExpandedIdx(isExpanded ? null : idx)}
                className={`w-full text-left flex items-center gap-3 md:gap-4 px-4 md:px-5 py-3 border-l-[3px] transition-colors ${sev.border} ${sev.bg} ${isExpanded ? "bg-muted/50" : ""}`}
              >
                <span
                  className={`text-[11px] font-bold px-2 py-0.5 rounded ${sev.badgeBg} ${sev.badgeText} whitespace-nowrap`}
                >
                  {insight.badge}
                </span>
                <p className="text-sm text-foreground flex-1 truncate">{insight.text}</p>
                <div className="flex items-center gap-3 shrink-0">
                  <span className="hidden md:flex items-center gap-1.5 text-xs text-muted-foreground">
                    <StatusIcon
                      className={`w-3.5 h-3.5 ${statusConfig[insight.status].color}`}
                    />
                    {insight.status}
                  </span>
                  <ChevronDown
                    className={`w-4 h-4 text-muted-foreground transition-transform ${isExpanded ? "rotate-180" : ""}`}
                  />
                </div>
              </button>
              {isExpanded && (
                <div
                  className={`px-4 md:px-5 py-3.5 border-l-[3px] bg-muted/30 ${sev.border}`}
                >
                  <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
                    <div>
                      <span className="text-[11px] uppercase tracking-wider text-muted-foreground font-medium">
                        Portfolio
                      </span>
                      <p className="text-sm font-medium text-foreground mt-0.5">
                        {insight.portfolio}
                      </p>
                    </div>
                    <div>
                      <span className="text-[11px] uppercase tracking-wider text-muted-foreground font-medium">
                        Status
                      </span>
                      <div className="flex items-center gap-1.5 mt-0.5">
                        <StatusIcon
                          className={`w-3.5 h-3.5 ${statusConfig[insight.status].color}`}
                        />
                        <p
                          className={`text-sm font-medium ${statusConfig[insight.status].color}`}
                        >
                          {insight.status}
                        </p>
                      </div>
                    </div>
                    <div>
                      <span className="text-[11px] uppercase tracking-wider text-muted-foreground font-medium">
                        Notify / Review
                      </span>
                      <div className="flex flex-wrap gap-1.5 mt-1">
                        {insight.assignees.map((group) => (
                          <span
                            key={group}
                            className="text-[11px] font-medium bg-card border border-border text-foreground px-2 py-0.5 rounded-full"
                          >
                            {group}
                          </span>
                        ))}
                      </div>
                    </div>
                  </div>
                </div>
              )}
            </div>
          )
        })}
      </div>
      {data.items.length > 5 && (
        <div className="px-5 py-3 border-t border-border">
          <button
            onClick={() => {
              setShowAll(!showAll)
              setExpandedIdx(null)
            }}
            className="flex items-center gap-1.5 text-xs text-primary font-medium hover:underline"
          >
            {showAll ? (
              <>
                Show less <ChevronUp className="w-3.5 h-3.5" />
              </>
            ) : (
              <>
                View all {data.items.length} alerts{" "}
                <ChevronDown className="w-3.5 h-3.5" />
              </>
            )}
          </button>
        </div>
      )}
    </div>
  )
}

/* ------------------------------------------------------------------ */
/*  Main export                                                        */
/* ------------------------------------------------------------------ */

export function ExecutiveTiles({
  data,
  rawMetrics,
  onOpenGenie,
  timeframeLabel,
}: ExecutiveTilesProps) {
  if (!data) return null

  const fed = rawMetrics?.fed
  const cash = rawMetrics?.cash
  const regulatory = rawMetrics?.regulatory
  const deposits = rawMetrics?.deposits
  const alertsTile = rawMetrics?.alerts_tile

  return (
    <section aria-label="Executive Metrics" className="space-y-5">
      <InsightsSection data={data.insights} onOpenGenie={onOpenGenie} />

      <div className="flex flex-col sm:flex-row sm:items-center gap-3">
        <div className="flex items-baseline gap-2">
          <h2 className="text-base font-semibold text-foreground">
            Treasury Overview
          </h2>
          {timeframeLabel && (
            <span className="text-xs font-medium text-muted-foreground uppercase tracking-wider">
              {timeframeLabel}
            </span>
          )}
        </div>
        {onOpenGenie && (
          <button
            type="button"
            onClick={() => onOpenGenie("treasury_overview")}
            title="Ask assistant — treasury overview"
            className="sm:ml-auto flex items-center gap-1.5 text-xs font-medium text-primary bg-primary/10 hover:bg-primary/20 px-3 py-1.5 rounded-lg transition-colors w-fit"
          >
            <MessageSquare className="w-3.5 h-3.5" />
            Ask AI
          </button>
        )}
      </div>

      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        <FedReserveTile
          raw={fed}
          fallback={data.fedReserve}
          onAskAI={onOpenGenie ? () => onOpenGenie("fed_reserve") : undefined}
        />
        <ConsolidatedCashTile
          raw={cash}
          fallback={data.consolidatedCash}
          onAskAI={onOpenGenie ? () => onOpenGenie("consolidated_cash") : undefined}
        />
        <CoreDepositsTile
          raw={deposits}
          fallback={data.coreDeposits}
          onAskAI={onOpenGenie ? () => onOpenGenie("core_deposits") : undefined}
        />
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        <RegulatoryTile
          raw={regulatory}
          fallback={data.regulatory}
          onAskAI={onOpenGenie ? () => onOpenGenie("regulatory_headroom") : undefined}
        />
        <AlertsTile
          raw={alertsTile}
          fallback={data.alerts}
          onAskAI={onOpenGenie ? () => onOpenGenie("active_alerts") : undefined}
        />
      </div>

      {/* Market Context - Live from Databricks Marketplace */}
      <MarketRatesTile onOpenGenie={onOpenGenie} />
    </section>
  )
}
