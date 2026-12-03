import { useState } from "react"
import { AreaChart, Area, BarChart, Bar, XAxis, YAxis, CartesianGrid, ComposedChart, Line, ResponsiveContainer, Tooltip, Legend } from "recharts"
import { PanelCard, PanelCardTitle, DataRow, SubsectionHeader, TotalRow, MaturityTag } from "./panel-components"
import { ChartTooltip } from "./ChartTooltip"
import type { Timeframe } from "../../lib/types/dashboard"

export interface TabBalanceSheetProps {
  timeframe?: Timeframe
  balanceSheet?: Record<string, any>
  onOpenGenie?: (scriptId: string) => void
}

const defaultDepositTrend = [
  { month: "Jan", deposits: 44.2 }, { month: "Feb", deposits: 44.5 }, { month: "Mar", deposits: 44.8 },
  { month: "Apr", deposits: 44.6 }, { month: "May", deposits: 44.3 }, { month: "Jun", deposits: 44.0 },
  { month: "Jul", deposits: 43.8 }, { month: "Aug", deposits: 43.5 }, { month: "Sep", deposits: 43.2 },
  { month: "Oct", deposits: 42.9 }, { month: "Nov", deposits: 42.7 }, { month: "Dec", deposits: 42.5 },
]

const defaultCompositionByLob: { segment: string; insured_b: number; uninsured_b: number }[] = [
  { segment: "Retail (Consumer + Small Business)", insured_b: 22.5, uninsured_b: 4.2 },
  { segment: "Institutional", insured_b: 1.8, uninsured_b: 5.4 },
  { segment: "Wealth", insured_b: 0.8, uninsured_b: 2.1 },
  { segment: "Brokered / Sweeps", insured_b: 3.8, uninsured_b: 1.9 },
]

const defaultCompositionByProduct: { product: string; balance_b: number }[] = [
  { product: "Non Interest Bearing (Checking / TM)", balance_b: 11.5 },
  { product: "Interest Bearing: MMDA & Savings", balance_b: 18.2 },
  { product: "CDs", balance_b: 11.5 },
  { product: "Brokered CDs / Sweeps", balance_b: 1.3 },
]

const defaultCompositionStacked = {
  segments: ["Retail", "Institutional", "Wealth", "Brokered / Sweeps"],
  insured: [22.5, 1.8, 0.8, 3.8],
  uninsured: [4.2, 5.4, 2.1, 1.9],
}

function channelFlowData(bs: TabBalanceSheetProps["balanceSheet"]) {
  const ch = bs?.channel_flow
  const labels = ch?.labels ?? ["Branch", "Mobile", "Online", "Wire", "ATM", "Treasury Mgmt"]
  const values = ch?.values_m ?? [-120, 45, -85, -260, -30, 65]
  return labels.map((channel: string, i: number) => ({ channel, flow: values[i] ?? 0 }))
}

function segmentFlowData(bs: TabBalanceSheetProps["balanceSheet"]) {
  const seg = bs?.segment_flow
  const labels = seg?.labels ?? ["Retail", "Small Biz", "Institutional", "Wealth", "Brokered"]
  const values = seg?.values_m ?? [35, -95, -280, -80, -55]
  return labels.map((segment: string, i: number) => ({ segment, flow: values[i] ?? 0 }))
}

function uninsuredTrendData(bs: TabBalanceSheetProps["balanceSheet"]) {
  const u = bs?.uninsured_trend
  const labels = u?.labels ?? ["Nov 10", "Nov 20", "Nov 30", "Dec 10", "Dec 20", "Dec 31", "Jan 10", "Jan 20", "Jan 31", "Feb 10"]
  const values = u?.values_pct ?? [28, 28.5, 29, 29.5, 30, 30.5, 31, 31.5, 32, 32]
  const limit = u?.policy_limit_pct ?? 35
  return labels.map((date: string, i: number) => ({ date, uninsured: values[i] ?? 30, limit }))
}

function getCompositionByLob(bs: TabBalanceSheetProps["balanceSheet"]) {
  return (bs?.composition_by_lob as typeof defaultCompositionByLob | undefined) ?? defaultCompositionByLob
}

function getCompositionByProduct(bs: TabBalanceSheetProps["balanceSheet"]) {
  return (bs?.composition_by_product as typeof defaultCompositionByProduct | undefined) ?? defaultCompositionByProduct
}

function getCompositionStacked(bs: TabBalanceSheetProps["balanceSheet"]) {
  const raw = bs?.composition_stacked as typeof defaultCompositionStacked | undefined
  return raw ?? defaultCompositionStacked
}

function getNetFlows(bs: TabBalanceSheetProps["balanceSheet"]) {
  return bs?.net_flows ?? {
    insured_7d_m: -120,
    uninsured_7d_m: -165,
    insured_pct_change: -0.4,
    uninsured_pct_change: -1.2,
    total_7d_m: -285,
  }
}

function fmt(v: number, prefix = "$", suffix = "") {
  const abs = Math.abs(v)
  const sign = v < 0 ? "-" : ""
  return `${sign}${prefix}${abs}${suffix}`
}

export function TabBalanceSheet({ timeframe: _timeframe = "2d", balanceSheet, onOpenGenie }: TabBalanceSheetProps) {
  const chData = channelFlowData(balanceSheet)
  const segData = segmentFlowData(balanceSheet)
  const uninsData = uninsuredTrendData(balanceSheet)
  const netFlows = getNetFlows(balanceSheet)
  const lobData = getCompositionByLob(balanceSheet)
  const productData = getCompositionByProduct(balanceSheet)
  const stacked = getCompositionStacked(balanceSheet)

  const [selectedSegment, setSelectedSegment] = useState<string>("All")

  const stackedChartData = stacked.segments.map((seg: string, i: number) => ({
    segment: seg,
    insured: stacked.insured[i] ?? 0,
    uninsured: stacked.uninsured[i] ?? 0,
  }))

  const filteredStackedData = selectedSegment === "All"
    ? stackedChartData
    : stackedChartData.filter((d) => d.segment === selectedSegment)

  const lobTotal = lobData.reduce(
    (acc, row) => ({
      insured: acc.insured + row.insured_b,
      uninsured: acc.uninsured + row.uninsured_b,
    }),
    { insured: 0, uninsured: 0 },
  )

  const productTotal = productData.reduce((acc, row) => acc + row.balance_b, 0)

  return (
    <div className="space-y-5">
      {/* Row 1 */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
        {/* Deposit Composition by Type */}
        <PanelCard>
          <PanelCardTitle
            icon="D"
            iconColor="green"
            onOpenGenie={onOpenGenie ? () => onOpenGenie("bs_deposit_composition_type") : undefined}
          >
            Deposit Composition by Type
          </PanelCardTitle>
          <DataRow label="Retail Checking & Savings (Core)" value="$18.2B" />
          <DataRow label="Money Market (Rate-Sensitive)" value="$8.5B" />
          <SubsectionHeader>CDs by Maturity Bucket</SubsectionHeader>
          <DataRow label={"CDs <30 days"}>
            <span className="text-sm font-medium text-foreground">$1.8B <MaturityTag>Near-Term</MaturityTag></span>
          </DataRow>
          <DataRow label="CDs 30-90 days" value="$3.2B" />
          <DataRow label="CDs 90d-1yr" value="$4.1B" />
          <DataRow label={"CDs >1yr"} value="$2.5B" />
          <DataRow label="Brokered Deposits" value="$4.2B" valueClass="text-status-yellow" />
          <TotalRow label="Total Deposits" value="$42.5B" />

          <SubsectionHeader>By Segment (LOB) — Insured vs Uninsured</SubsectionHeader>
          <div className="mt-2 overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-border">
                  <th className="text-left text-muted-foreground font-medium py-1.5 pr-2">Segment</th>
                  <th className="text-right text-muted-foreground font-medium py-1.5 px-2">Insured</th>
                  <th className="text-right text-muted-foreground font-medium py-1.5 px-2">Uninsured</th>
                  <th className="text-right text-muted-foreground font-medium py-1.5 pl-2">Total</th>
                </tr>
              </thead>
              <tbody>
                {lobData.map((row) => (
                  <tr key={row.segment} className="border-b border-border/40">
                    <td className="text-muted-foreground py-1.5 pr-2">{row.segment}</td>
                    <td className="text-right font-medium text-foreground py-1.5 px-2">${row.insured_b.toFixed(1)}B</td>
                    <td className="text-right font-medium text-status-yellow py-1.5 px-2">${row.uninsured_b.toFixed(1)}B</td>
                    <td className="text-right font-medium text-foreground py-1.5 pl-2">${(row.insured_b + row.uninsured_b).toFixed(1)}B</td>
                  </tr>
                ))}
                <tr className="border-t border-border">
                  <td className="font-semibold text-muted-foreground py-1.5 pr-2">Total</td>
                  <td className="text-right font-bold text-foreground py-1.5 px-2">${lobTotal.insured.toFixed(1)}B</td>
                  <td className="text-right font-bold text-status-yellow py-1.5 px-2">${lobTotal.uninsured.toFixed(1)}B</td>
                  <td className="text-right font-bold text-foreground py-1.5 pl-2">${(lobTotal.insured + lobTotal.uninsured).toFixed(1)}B</td>
                </tr>
              </tbody>
            </table>
          </div>

          <SubsectionHeader>By Product Type</SubsectionHeader>
          {productData.map((row) => (
            <DataRow key={row.product} label={row.product} value={`$${row.balance_b.toFixed(1)}B`} />
          ))}
          <TotalRow label="Total" value={`$${productTotal.toFixed(1)}B`} />
        </PanelCard>

        {/* Insurance & Concentration */}
        <PanelCard>
          <PanelCardTitle
            icon="I"
            iconColor="blue"
            onOpenGenie={onOpenGenie ? () => onOpenGenie("bs_insurance_concentration") : undefined}
          >
            Insurance & Concentration
          </PanelCardTitle>
          <SubsectionHeader>FDIC Insurance Status</SubsectionHeader>
          <DataRow label={"FDIC Insured (<$250K)"} value="$28.9B (68%)" valueClass="text-status-green" />
          <DataRow label={"Uninsured (>$250K)"} value="$13.6B (32%)" valueClass="text-status-yellow" />
          <SubsectionHeader>Concentration Metrics</SubsectionHeader>
          <DataRow label="Top 20 Depositors" value="35% of total" valueClass="text-status-yellow" />
          <DataRow label="Top 50 Accounts" value="$8.2B" />
        </PanelCard>

        {/* Deposit Trends & Cost */}
        <PanelCard>
          <PanelCardTitle
            icon="T"
            iconColor="purple"
            onOpenGenie={onOpenGenie ? () => onOpenGenie("bs_deposit_trends_cost") : undefined}
          >
            Deposit Trends & Cost
          </PanelCardTitle>
          <div className="h-[180px] mt-4">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={defaultDepositTrend}>
                <XAxis dataKey="month" tick={{ fill: "#64748b", fontSize: 11 }} axisLine={false} tickLine={false} />
                <YAxis domain={[41, 46]} tick={{ fill: "#64748b", fontSize: 11 }} axisLine={false} tickLine={false} tickFormatter={(v: number) => `$${v}B`} />
                <CartesianGrid strokeDasharray="3 3" stroke="hsl(220,13%,91%)" />
                <Tooltip content={<ChartTooltip formatter={(v) => `$${v}B`} />} />
                <Area dataKey="deposits" name="Deposits" stroke="hsl(25,95%,53%)" fill="hsl(25,95%,53%)" fillOpacity={0.1} strokeWidth={2} />
              </AreaChart>
            </ResponsiveContainer>
          </div>

          <SubsectionHeader>Net Flow Summary</SubsectionHeader>
          <DataRow label="7-Day Total" value={fmt(netFlows.total_7d_m, "$", "M")} valueClass="text-status-red" />
          <DataRow label="Insured 7d Flow">
            <span className="text-sm font-medium">
              <span className={netFlows.insured_7d_m < 0 ? "text-status-red" : "text-status-green"}>
                {fmt(netFlows.insured_7d_m, "$", "M")}
              </span>
              <span className={`ml-1.5 text-xs ${netFlows.insured_pct_change < 0 ? "text-status-red" : "text-status-green"}`}>
                ({netFlows.insured_pct_change > 0 ? "+" : ""}{netFlows.insured_pct_change}%)
              </span>
            </span>
          </DataRow>
          <DataRow label="Uninsured 7d Flow">
            <span className="text-sm font-medium">
              <span className={netFlows.uninsured_7d_m < 0 ? "text-status-red" : "text-status-green"}>
                {fmt(netFlows.uninsured_7d_m, "$", "M")}
              </span>
              <span className={`ml-1.5 text-xs ${netFlows.uninsured_pct_change < 0 ? "text-status-red" : "text-status-green"}`}>
                ({netFlows.uninsured_pct_change > 0 ? "+" : ""}{netFlows.uninsured_pct_change}%)
              </span>
            </span>
          </DataRow>
          <p className="text-[11px] text-status-red/80 mt-2 italic">
            Post-SVB focus: uninsured deposits are flight risk
          </p>

          <SubsectionHeader>Cost of Funds</SubsectionHeader>
          <DataRow label="Avg Cost of Funds" value="3.85%" />
        </PanelCard>
      </div>

      {/* Row 2 */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        <PanelCard>
          <PanelCardTitle
            icon="C"
            iconColor="gold"
            onOpenGenie={onOpenGenie ? () => onOpenGenie("bs_net_flows_channel") : undefined}
          >
            Net Flows by Channel (30-Day)
          </PanelCardTitle>
          <div className="h-[180px] mt-4">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={chData}>
                <XAxis dataKey="channel" tick={{ fill: "#64748b", fontSize: 11 }} axisLine={false} tickLine={false} />
                <YAxis tick={{ fill: "#64748b", fontSize: 11 }} axisLine={false} tickLine={false} tickFormatter={(v: number) => `$${v}M`} />
                <CartesianGrid strokeDasharray="3 3" stroke="hsl(220,13%,91%)" />
                <Tooltip content={<ChartTooltip formatter={(v) => `$${v}M`} />} />
                <Bar dataKey="flow" name="Net Flow" radius={[4, 4, 0, 0]} fill="#ef4444"
                  shape={(props: unknown) => {
                    const p = props as { x: number; y: number; width: number; height: number; payload: { flow: number } }
                    const color = p.payload.flow >= 0 ? "hsl(152,55%,41%)" : "hsl(0,84%,60%)"
                    return <rect x={p.x} y={p.y} width={p.width} height={p.height} fill={color} rx={4} />
                  }}
                />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </PanelCard>
        <PanelCard>
          <PanelCardTitle
            icon="S"
            iconColor="red"
            onOpenGenie={onOpenGenie ? () => onOpenGenie("bs_net_flows_segment") : undefined}
          >
            Net Flows by Segment (30-Day)
          </PanelCardTitle>
          <div className="h-[180px] mt-4">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={segData}>
                <XAxis dataKey="segment" tick={{ fill: "#64748b", fontSize: 11 }} axisLine={false} tickLine={false} />
                <YAxis tick={{ fill: "#64748b", fontSize: 11 }} axisLine={false} tickLine={false} tickFormatter={(v: number) => `$${v}M`} />
                <CartesianGrid strokeDasharray="3 3" stroke="hsl(220,13%,91%)" />
                <Tooltip content={<ChartTooltip formatter={(v) => `$${v}M`} />} />
                <Bar dataKey="flow" name="Net Flow" radius={[4, 4, 0, 0]} fill="#ef4444"
                  shape={(props: unknown) => {
                    const p = props as { x: number; y: number; width: number; height: number; payload: { flow: number } }
                    const color = p.payload.flow >= 0 ? "hsl(152,55%,41%)" : "hsl(0,84%,60%)"
                    return <rect x={p.x} y={p.y} width={p.width} height={p.height} fill={color} rx={4} />
                  }}
                />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </PanelCard>
      </div>

      {/* Row 3 */}
      <PanelCard>
        <PanelCardTitle
          icon="U"
          iconColor="red"
          onOpenGenie={onOpenGenie ? () => onOpenGenie("bs_uninsured_trend") : undefined}
        >
          Uninsured Deposit % - 90-Day Trend
        </PanelCardTitle>
        <div className="h-[180px] mt-4">
          <ResponsiveContainer width="100%" height="100%">
            <ComposedChart data={uninsData}>
              <XAxis dataKey="date" tick={{ fill: "#64748b", fontSize: 11 }} axisLine={false} tickLine={false} />
              <YAxis domain={[25, 40]} tick={{ fill: "#64748b", fontSize: 11 }} axisLine={false} tickLine={false} tickFormatter={(v: number) => `${v}%`} />
              <CartesianGrid strokeDasharray="3 3" stroke="hsl(220,13%,91%)" />
              <Tooltip content={<ChartTooltip formatter={(v) => `${v}%`} />} />
              <Legend verticalAlign="top" height={36} wrapperStyle={{ fontSize: 12, color: "#64748b" }} />
              <Area dataKey="uninsured" name="Uninsured %" stroke="hsl(25,95%,53%)" fill="hsl(25,95%,53%)" fillOpacity={0.08} strokeWidth={2} />
              <Line dataKey="limit" name="Policy Limit" stroke="hsl(0,84%,60%)" strokeWidth={2} strokeDasharray="5 5" dot={false} />
            </ComposedChart>
          </ResponsiveContainer>
        </div>
      </PanelCard>

      {/* Row 4 — NEW */}
      <PanelCard>
        <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between mb-4">
          <PanelCardTitle
            className="!mb-0 flex-1"
            icon="M"
            iconColor="green"
            onOpenGenie={onOpenGenie ? () => onOpenGenie("bs_deposit_mix_stacked") : undefined}
          >
            Deposit Mix by Segment (Insured vs Uninsured)
          </PanelCardTitle>
          <select
            value={selectedSegment}
            onChange={(e) => setSelectedSegment(e.target.value)}
            className="text-sm bg-muted border border-border rounded-md px-3 py-1.5 text-foreground focus:outline-none focus:ring-2 focus:ring-primary/40"
          >
            <option value="All">All Segments</option>
            {stacked.segments.map((seg: string) => (
              <option key={seg} value={seg}>{seg}</option>
            ))}
          </select>
        </div>
        <div className="h-[260px]">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={filteredStackedData}>
              <XAxis dataKey="segment" tick={{ fill: "#64748b", fontSize: 11 }} axisLine={false} tickLine={false} />
              <YAxis tick={{ fill: "#64748b", fontSize: 11 }} axisLine={false} tickLine={false} tickFormatter={(v: number) => `$${v}B`} />
              <CartesianGrid strokeDasharray="3 3" stroke="hsl(220,13%,91%)" />
              <Tooltip content={<ChartTooltip formatter={(v) => `$${v}B`} />} />
              <Legend verticalAlign="top" height={36} wrapperStyle={{ fontSize: 12, color: "#64748b" }} />
              <Bar dataKey="insured" name="Insured" stackId="composition" fill="hsl(152,55%,41%)" radius={[0, 0, 0, 0]} />
              <Bar dataKey="uninsured" name="Uninsured" stackId="composition" fill="hsl(25,95%,53%)" radius={[4, 4, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </PanelCard>
    </div>
  )
}
