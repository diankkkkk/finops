/*
 * Shared UI + chart primitives for the CFO Treasury Command Center tabs.
 * Light theme, Recharts. Each tab composes these.
 */
import { cn } from "../../lib/utils"
import { MessageSquare } from "lucide-react"
import {
  ResponsiveContainer, LineChart, Line, BarChart, Bar, AreaChart, Area,
  XAxis, YAxis, CartesianGrid, Tooltip, ReferenceLine, Cell,
} from "recharts"

export const PALETTE = {
  green: "#2FA369",
  blue: "#3B82F6",
  orange: "#F59E0B",
  red: "#EF4444",
  purple: "#7C3AED",
  slate: "#64748B",
  grid: "#E5E7EB",
  axis: "#94A3B8",
}

export type Status = "green" | "yellow" | "red" | "blue"

const STATUS: Record<string, { text: string; bg: string; dot: string }> = {
  green: { text: "text-status-green", bg: "bg-status-green/10", dot: PALETTE.green },
  yellow: { text: "text-status-yellow", bg: "bg-status-yellow/10", dot: PALETTE.orange },
  red: { text: "text-status-red", bg: "bg-status-red/10", dot: PALETTE.red },
  blue: { text: "text-status-blue", bg: "bg-status-blue/10", dot: PALETTE.blue },
}

// ---- pills / headers ------------------------------------------------------
export function StatusPill({ status, children }: { status: string; children: React.ReactNode }) {
  const s = STATUS[status] ?? STATUS.blue
  return (
    <span className={cn("inline-flex items-center gap-1.5 px-2 py-0.5 rounded text-[11px] font-semibold", s.bg, s.text)}>
      {children}
    </span>
  )
}

export function SectionDivider({ title, note }: { title: string; note?: string }) {
  return (
    <div className="flex items-center gap-3 pt-3">
      <h2 className="text-[13px] font-bold uppercase tracking-wider text-foreground whitespace-nowrap">{title}</h2>
      {note && <span className="text-xs text-muted-foreground truncate hidden md:inline">{note}</span>}
      <div className="h-px flex-1 bg-border min-w-8" />
    </div>
  )
}

export function PersonaBar({ persona, note }: { persona: string; note?: string }) {
  return (
    <div className="mb-4 text-xs text-muted-foreground">
      Persona: <span className="font-semibold text-foreground">{persona}</span>
      {note && <span className="ml-2 text-muted-foreground">· {note}</span>}
    </div>
  )
}

export function SectionCard({
  title, caption, onOpenGenie, children, className,
}: {
  title: string; caption?: string; onOpenGenie?: () => void
  children: React.ReactNode; className?: string
}) {
  return (
    <div className={cn("bg-card rounded-lg p-5 border border-border", className)}>
      <div className="flex items-start justify-between gap-2 mb-1">
        <h3 className="text-sm font-semibold text-foreground">{title}</h3>
        {onOpenGenie && (
          <button type="button" onClick={onOpenGenie} title="Ask the assistant about this panel"
            className="p-1 rounded-md hover:bg-primary/10 text-muted-foreground hover:text-primary transition-colors shrink-0">
            <MessageSquare className="w-3.5 h-3.5" />
          </button>
        )}
      </div>
      {caption && <p className="text-xs text-muted-foreground mb-3 leading-relaxed">{caption}</p>}
      {children}
    </div>
  )
}

// ---- KPI tile with optional sparkline ------------------------------------
export function KpiTile({
  label, value, sub, status = "green", trend, trendDir, delta,
}: {
  label: string; value: string; sub?: string; status?: string
  trend?: number[]; trendDir?: string; delta?: string
}) {
  const s = STATUS[status] ?? STATUS.green
  const sparkColor = status === "red" ? PALETTE.red : status === "yellow" ? PALETTE.orange : PALETTE.green
  return (
    <div className="bg-card rounded-lg p-4 border border-border">
      <div className="flex items-center justify-between gap-2">
        <span className="text-xs text-muted-foreground truncate">{label}</span>
        <span className="w-1.5 h-1.5 rounded-full shrink-0" style={{ background: s.dot }} />
      </div>
      <div className="text-[26px] font-semibold text-foreground leading-tight mt-1 tabular-nums">{value}</div>
      {trend && trend.length > 1 && (
        <div className="h-8 -mx-1 mt-1">
          <ResponsiveContainer width="100%" height="100%">
            <LineChart data={trend.map((v, i) => ({ i, v }))} margin={{ top: 2, bottom: 2, left: 0, right: 0 }}>
              <Line type="monotone" dataKey="v" stroke={sparkColor} strokeWidth={1.75} dot={false} />
            </LineChart>
          </ResponsiveContainer>
        </div>
      )}
      {sub && <div className="text-[11px] text-muted-foreground mt-1 leading-snug">{sub}</div>}
      {delta && (
        <div className={cn("text-[11px] font-semibold mt-0.5", s.text)}>
          {trendDir === "up" ? "▲" : trendDir === "down" ? "▼" : "•"} {delta}
        </div>
      )}
    </div>
  )
}

// ---- AI alert rail --------------------------------------------------------
interface AlertItem {
  id: string; severity: string; cls: string; metric: string
  narrative: string; action: string; persona: string
}
export function AlertRail({ items }: { items: AlertItem[] }) {
  const barColor: Record<string, string> = { critical: PALETTE.red, high: PALETTE.orange, medium: "#EAB308", low: PALETTE.slate }
  const sev: Record<string, string> = {
    critical: "bg-status-red/15 text-status-red", high: "bg-orange-100 text-orange-700",
    medium: "bg-amber-100 text-amber-700", low: "bg-slate-100 text-slate-600",
  }
  return (
    <div className="flex flex-col gap-2.5">
      {items.map((a) => (
        <div key={a.id} className="grid grid-cols-[3px_1fr_auto] gap-3 bg-muted/40 border border-border rounded-lg p-3 items-start">
          <div className="rounded-full self-stretch" style={{ background: barColor[a.severity] ?? PALETTE.slate }} />
          <div className="min-w-0">
            <div className="flex items-center gap-2 flex-wrap mb-1">
              <span className={cn("text-[10px] font-bold uppercase tracking-wide px-1.5 py-0.5 rounded", sev[a.severity] ?? sev.low)}>{a.severity}</span>
              <span className="text-[11px] uppercase tracking-wide text-muted-foreground">{a.cls}</span>
              <span className="text-[13px] font-semibold text-foreground">{a.metric}</span>
            </div>
            <div className="text-xs text-muted-foreground leading-relaxed">{a.narrative}</div>
            <div className="text-xs text-primary font-medium mt-1.5">→ {a.action}</div>
          </div>
          <div className="text-[11px] text-muted-foreground text-right whitespace-nowrap">{a.persona}</div>
        </div>
      ))}
    </div>
  )
}

// ---- chart tooltip --------------------------------------------------------
const tipStyle = {
  background: "#fff", border: `1px solid ${PALETTE.grid}`, borderRadius: 8,
  fontSize: 12, padding: "6px 10px",
}

// ---- vertical bars (supports diverging pos/neg colouring) ----------------
export function VBars({
  data, xKey, yKey, unit = "", height = 240, diverging = false, color = PALETTE.blue, zeroLine = false,
}: {
  data: Record<string, unknown>[]; xKey: string; yKey: string; unit?: string
  height?: number; diverging?: boolean; color?: string; zeroLine?: boolean
}) {
  return (
    <ResponsiveContainer width="100%" height={height}>
      <BarChart data={data} margin={{ top: 8, right: 8, bottom: 4, left: -8 }}>
        <CartesianGrid strokeDasharray="3 3" stroke={PALETTE.grid} vertical={false} />
        <XAxis dataKey={xKey} tick={{ fontSize: 11, fill: PALETTE.axis }} axisLine={false} tickLine={false} />
        <YAxis tick={{ fontSize: 11, fill: PALETTE.axis }} axisLine={false} tickLine={false}
          tickFormatter={(v) => `${v}${unit}`} width={48} />
        <Tooltip contentStyle={tipStyle} formatter={(v: number) => [`${v}${unit}`, yKey]} />
        {zeroLine && <ReferenceLine y={0} stroke={PALETTE.axis} />}
        <Bar dataKey={yKey} radius={[3, 3, 0, 0]}>
          {data.map((d, i) => (
            <Cell key={i} fill={diverging ? ((d[yKey] as number) >= 0 ? PALETTE.green : PALETTE.red) : color} />
          ))}
        </Bar>
      </BarChart>
    </ResponsiveContainer>
  )
}

// ---- horizontal bars ------------------------------------------------------
export function HBars({
  data, catKey, valKey, unit = "", height = 240, color = PALETTE.blue,
}: {
  data: Record<string, unknown>[]; catKey: string; valKey: string; unit?: string; height?: number; color?: string
}) {
  return (
    <ResponsiveContainer width="100%" height={height}>
      <BarChart data={data} layout="vertical" margin={{ top: 4, right: 40, bottom: 4, left: 8 }}>
        <CartesianGrid strokeDasharray="3 3" stroke={PALETTE.grid} horizontal={false} />
        <XAxis type="number" tick={{ fontSize: 11, fill: PALETTE.axis }} axisLine={false} tickLine={false} tickFormatter={(v) => `${v}${unit}`} />
        <YAxis type="category" dataKey={catKey} tick={{ fontSize: 11, fill: PALETTE.slate }} axisLine={false} tickLine={false} width={110} />
        <Tooltip contentStyle={tipStyle} formatter={(v: number) => [`${v}${unit}`, valKey]} />
        <Bar dataKey={valKey} radius={[0, 3, 3, 0]} fill={color} />
      </BarChart>
    </ResponsiveContainer>
  )
}

// ---- multi-line trend -----------------------------------------------------
export function TrendLines({
  data, xKey, series, unit = "", height = 240, refLine,
}: {
  data: Record<string, unknown>[]; xKey: string
  series: { key: string; label: string; color: string; dashed?: boolean }[]
  unit?: string; height?: number; refLine?: { y: number; label: string }
}) {
  return (
    <ResponsiveContainer width="100%" height={height}>
      <LineChart data={data} margin={{ top: 8, right: 12, bottom: 4, left: -8 }}>
        <CartesianGrid strokeDasharray="3 3" stroke={PALETTE.grid} vertical={false} />
        <XAxis dataKey={xKey} tick={{ fontSize: 11, fill: PALETTE.axis }} axisLine={false} tickLine={false} />
        <YAxis tick={{ fontSize: 11, fill: PALETTE.axis }} axisLine={false} tickLine={false} tickFormatter={(v) => `${v}${unit}`} width={48} domain={["auto", "auto"]} />
        <Tooltip contentStyle={tipStyle} formatter={(v: number, n: string) => [`${v}${unit}`, n]} />
        {refLine && <ReferenceLine y={refLine.y} stroke={PALETTE.red} strokeDasharray="5 4"
          label={{ value: refLine.label, position: "insideTopRight", fontSize: 10, fill: PALETTE.red }} />}
        {series.map((s) => (
          <Line key={s.key} type="monotone" dataKey={s.key} name={s.label} stroke={s.color}
            strokeWidth={2} strokeDasharray={s.dashed ? "5 4" : undefined} dot={false} />
        ))}
      </LineChart>
    </ResponsiveContainer>
  )
}

// ---- stacked area ---------------------------------------------------------
export function StackedArea({
  data, xKey, series, unit = "", height = 240,
}: {
  data: Record<string, unknown>[]; xKey: string
  series: { key: string; label: string; color: string }[]; unit?: string; height?: number
}) {
  return (
    <ResponsiveContainer width="100%" height={height}>
      <AreaChart data={data} margin={{ top: 8, right: 12, bottom: 4, left: -8 }}>
        <CartesianGrid strokeDasharray="3 3" stroke={PALETTE.grid} vertical={false} />
        <XAxis dataKey={xKey} tick={{ fontSize: 11, fill: PALETTE.axis }} axisLine={false} tickLine={false} />
        <YAxis tick={{ fontSize: 11, fill: PALETTE.axis }} axisLine={false} tickLine={false} tickFormatter={(v) => `${v}${unit}`} width={48} />
        <Tooltip contentStyle={tipStyle} />
        {series.map((s) => (
          <Area key={s.key} type="monotone" dataKey={s.key} name={s.label} stackId="1"
            stroke={s.color} fill={s.color} fillOpacity={0.18} strokeWidth={2} />
        ))}
      </AreaChart>
    </ResponsiveContainer>
  )
}

// ---- horizontal progress/utilization bar ---------------------------------
export function UtilBar({ pct, color = PALETTE.blue }: { pct: number; color?: string }) {
  return (
    <div className="w-full h-2 bg-muted rounded-full overflow-hidden">
      <div className="h-full rounded-full" style={{ width: `${Math.min(100, pct)}%`, background: color }} />
    </div>
  )
}
