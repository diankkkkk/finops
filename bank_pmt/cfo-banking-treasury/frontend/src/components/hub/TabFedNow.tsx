import { useState } from "react"
import { cn } from "../../lib/utils"
import { KpiTile, SectionCard, TrendLines, PALETTE } from "./ui"

interface FednowData {
  subtitle: string
  kpis: { label: string; value: string; sub?: string; status?: string }[]
  position_12h: { labels: string[]; position_b: number[]; outflow_b: number[]; min_required_b: number; trough_b: number }
  runoff_velocity: { labels: string[]; base_pct: number[]; stress_pct: number[] }
  buffer: { min_m: number; max_m: number; default_m: number; recommended_m: number; peak_outflow_m: number; opportunity_yield_pct: number; recommendation: string }
  payment_rails: { rail: string; volume_today: number; value_today_b: number; status: string }[]
}

const EARNING_ASSETS_M = 63000

export function TabFedNow({ fednow }: { fednow?: FednowData }) {
  const [buffer, setBuffer] = useState<number | null>(null)
  if (!fednow) return null
  const f = fednow
  const b = buffer ?? f.buffer.default_m

  // buffer economics
  const pShort = Math.max(0.1, 22 * Math.exp(-b / 380))
  const riskLabel = pShort > 8 ? "High" : pShort > 3 ? "Moderate" : "Low"
  const riskColor = pShort > 8 ? "text-status-red" : pShort > 3 ? "text-status-yellow" : "text-status-green"
  const cover = b / f.buffer.peak_outflow_m
  const idle = Math.max(0, b - f.buffer.min_m)
  const annualCost = idle * (f.buffer.opportunity_yield_pct / 100)
  const nimBps = (annualCost / EARNING_ASSETS_M) * 10000
  const fmt = (v: number) => (v >= 1000 ? `$${(v / 1000).toFixed(2)}B` : `$${v}M`)

  const pos = f.position_12h.labels.map((l, i) => ({ t: l, position: f.position_12h.position_b[i], outflow: f.position_12h.outflow_b[i] }))
  const runoff = f.runoff_velocity.labels.map((l, i) => ({ t: l, base: f.runoff_velocity.base_pct[i], stress: f.runoff_velocity.stress_pct[i] }))

  return (
    <div className="space-y-5">
      <p className="text-sm text-muted-foreground max-w-4xl leading-relaxed">{f.subtitle}</p>

      {/* Two tiles only — LCR/NSFR live at the top of the page; keep position + velocity next to the projection */}
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
        {f.kpis.map((k) => <KpiTile key={k.label} label={k.label} value={k.value} sub={k.sub} status={k.status} />)}
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        <SectionCard title="Live position vs. projected outflows — next 12h"
          caption="Streaming payment events → position → forecast. The old batch world would show yesterday's close.">
          <TrendLines data={pos} xKey="t" unit="B" height={230}
            refLine={{ y: f.position_12h.min_required_b, label: `min $${f.position_12h.min_required_b}B` }}
            series={[
              { key: "position", label: "Position (actual)", color: PALETTE.blue },
              { key: "outflow", label: "Projected outflows", color: PALETTE.orange, dashed: true },
            ]} />
          <div className="text-xs text-muted-foreground mt-2">Projected intraday trough <span className="font-semibold text-foreground">${f.position_12h.trough_b}B</span> — {(f.position_12h.trough_b - f.position_12h.min_required_b).toFixed(2)}B above the floor.</div>
        </SectionCard>
        <SectionCard title="Deposit runoff — 6h velocity" caption="Money can leave in seconds, any hour. Model velocity, not just magnitude.">
          <TrendLines data={runoff} xKey="t" unit="%" height={230}
            series={[
              { key: "base", label: "Base case", color: PALETTE.green },
              { key: "stress", label: "Stress (2× velocity)", color: PALETTE.red },
            ]} />
        </SectionCard>
      </div>

      <SectionCard title="Payment rails — today" caption="Live volume and value across settlement rails.">
        <table className="w-full text-sm">
          <thead>
            <tr className="text-[11px] uppercase tracking-wide text-muted-foreground border-b border-border">
              <th className="text-left font-semibold py-2">Rail</th>
              <th className="text-right font-semibold py-2">Volume</th>
              <th className="text-right font-semibold py-2">Value</th>
              <th className="text-right font-semibold py-2">Status</th>
            </tr>
          </thead>
          <tbody>
            {f.payment_rails.map((r) => (
              <tr key={r.rail} className="border-b border-border/60 last:border-0">
                <td className="py-2 text-foreground font-medium">{r.rail}</td>
                <td className="py-2 text-right tabular-nums text-muted-foreground">{r.volume_today.toLocaleString()}</td>
                <td className="py-2 text-right tabular-nums">${r.value_today_b.toFixed(2)}B</td>
                <td className={cn("py-2 text-right text-xs font-medium", r.status === "elevated" ? "text-status-yellow" : "text-status-green")}>{r.status}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </SectionCard>

      {/* Buffer sizing */}
      <SectionCard title="The buffer decision — a liquidity pool, sized live"
        caption="Cash/HQLA parked to cover unpredictable 24/7 outflows. Bigger buffer = lower settlement risk but more idle cash dragging NIM. Drag to see both sides move.">
        <div className="mb-4">
          <div className="flex items-baseline justify-between mb-2">
            <span className="text-sm text-muted-foreground">Liquidity buffer held</span>
            <span className="text-xl font-semibold text-foreground tabular-nums">{fmt(b)}</span>
          </div>
          <input type="range" min={f.buffer.min_m} max={f.buffer.max_m} step={20} value={b}
            onChange={(e) => setBuffer(Number(e.target.value))}
            className="w-full accent-primary" />
          <div className="flex justify-between text-[11px] text-muted-foreground mt-1">
            <span>{fmt(f.buffer.min_m)} (lean)</span>
            <span>Mosaic AI rec ≈ {fmt(f.buffer.recommended_m)}</span>
            <span>{fmt(f.buffer.max_m)} (defensive)</span>
          </div>
        </div>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-0 rounded-lg border border-border overflow-hidden">
          <div className="p-4 bg-status-red/5">
            <div className="text-[11px] uppercase tracking-wide text-muted-foreground mb-1">Intraday settlement / funding risk</div>
            <div className={cn("text-3xl font-semibold", riskColor)}>{riskLabel}</div>
            <div className="text-xs text-muted-foreground mt-1">P(shortfall in 24h) ≈ {pShort.toFixed(1)}% · covers {cover.toFixed(1)}× peak weekend outflow</div>
          </div>
          <div className="p-4 bg-status-yellow/5 border-t md:border-t-0 md:border-l border-border">
            <div className="text-[11px] uppercase tracking-wide text-muted-foreground mb-1">Cost — NIM drag from idle cash</div>
            <div className="text-3xl font-semibold text-status-yellow">−{nimBps.toFixed(1)} bps</div>
            <div className="text-xs text-muted-foreground mt-1">≈ ${annualCost.toFixed(1)}M/yr non-earning · at {f.buffer.opportunity_yield_pct.toFixed(2)}% opportunity yield</div>
          </div>
        </div>
        <div className="mt-3 text-[13px] text-muted-foreground leading-relaxed rounded-lg bg-muted/40 border-l-2 border-primary px-3 py-2.5">
          <span className="font-semibold text-foreground">Mosaic AI:</span> {f.buffer.recommendation}
        </div>
      </SectionCard>
    </div>
  )
}
