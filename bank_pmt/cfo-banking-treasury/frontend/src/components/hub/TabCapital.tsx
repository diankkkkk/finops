import { cn } from "../../lib/utils"
import { AlertTriangle } from "lucide-react"
import { KpiTile, SectionCard, PersonaBar, HBars, TrendLines, PALETTE } from "./ui"
import { CommandGenie } from "./CommandGenie"

interface CapitalData {
  persona: string
  kpis: { label: string; value: string; sub?: string; status?: string }[]
  rwa_by_type: { type: string; value_b: number }[]
  ccar_cycle: { name: string; status: string; submission_in_days: number; note: string }
  ccar_projection: { labels: string[]; baseline: number[]; adverse: number[]; severely_adverse: number[]; minimum: number }
  scenario_attribution: { driver: string; bps: number; is_total?: boolean }[]
  capital_actions: { cet1_capital_b: number; rwa_b: number; rows: { action: string; detail: string; cet1_after: string; delta: string }[] }
  insight: string
}

export function TabCapital({ capital }: { capital?: CapitalData }) {
  if (!capital) return null
  const c = capital
  const proj = c.ccar_projection.labels.map((l, i) => ({
    t: l, baseline: c.ccar_projection.baseline[i], adverse: c.ccar_projection.adverse[i], severe: c.ccar_projection.severely_adverse[i],
  }))
  const maxAbs = Math.max(...c.scenario_attribution.map((a) => Math.abs(a.bps)))

  return (
    <div className="space-y-5">
      <PersonaBar persona={c.persona} note="positions, loans, securities, capital components, limits" />

      <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-5 gap-3">
        {c.kpis.map((k) => <KpiTile key={k.label} label={k.label} value={k.value} sub={k.sub} status={k.status} />)}
      </div>

      {/* CCAR cycle banner */}
      <div className="flex items-center gap-3 rounded-lg bg-status-blue/10 border border-status-blue/20 px-4 py-3">
        <AlertTriangle className="w-5 h-5 text-status-blue shrink-0" />
        <div className="flex-1">
          <div className="text-sm font-semibold text-foreground">
            {c.ccar_cycle.name} — {c.ccar_cycle.status === "active" ? "cycle active" : "monitoring"} · submission in {c.ccar_cycle.submission_in_days} days
          </div>
          <div className="text-xs text-muted-foreground mt-0.5">{c.ccar_cycle.note}</div>
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        <SectionCard title="9-quarter CET1 projection — supervisory scenarios"
          caption="Nine-quarter capital path under baseline, adverse and severely-adverse. Watch the trend toward the minimum.">
          <TrendLines data={proj} xKey="t" unit="%" height={240}
            refLine={{ y: c.ccar_projection.minimum, label: `min ${c.ccar_projection.minimum}%` }}
            series={[
              { key: "baseline", label: "Baseline", color: PALETTE.green },
              { key: "adverse", label: "Adverse", color: PALETTE.orange },
              { key: "severe", label: "Severely adverse", color: PALETTE.red },
            ]} />
        </SectionCard>
        <SectionCard title="RWA by risk type" caption="Σ(exposure × risk weight). CRE and C&I drive credit RWA.">
          <HBars data={c.rwa_by_type} catKey="type" valKey="value_b" unit="B" height={240} color={PALETTE.blue} />
        </SectionCard>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        <SectionCard title="Scenario attribution — severely-adverse CET1 trough"
          caption="What drives CET1 from today's level to the trough (bps).">
          <div className="space-y-2.5">
            {c.scenario_attribution.map((a) => {
              const pos = a.bps >= 0
              const w = (Math.abs(a.bps) / maxAbs) * 50
              return (
                <div key={a.driver} className={cn("flex items-center gap-2", a.is_total && "pt-2 mt-1 border-t border-border")}>
                  <span className={cn("w-52 text-sm truncate", a.is_total ? "font-semibold text-foreground" : "text-muted-foreground")}>{a.driver}</span>
                  <div className="flex-1 flex items-center">
                    <div className="w-1/2 flex justify-end">
                      {!pos && <div className="h-3 rounded-l" style={{ width: `${w}%`, background: PALETTE.red }} />}
                    </div>
                    <div className="w-px h-4 bg-border" />
                    <div className="w-1/2">
                      {pos && <div className="h-3 rounded-r" style={{ width: `${w}%`, background: PALETTE.green }} />}
                    </div>
                  </div>
                  <span className={cn("w-14 text-right text-sm font-semibold tabular-nums", pos ? "text-status-green" : "text-status-red")}>
                    {pos ? "+" : ""}{a.bps}bp
                  </span>
                </div>
              )
            })}
          </div>
        </SectionCard>
        <SectionCard title="Capital actions — ΔCET1" caption={`CET1 capital $${c.capital_actions.cet1_capital_b}B ÷ RWA $${c.capital_actions.rwa_b}B`}>
          <table className="w-full text-sm">
            <thead>
              <tr className="text-[11px] uppercase tracking-wide text-muted-foreground border-b border-border">
                <th className="text-left font-semibold py-2">Action</th>
                <th className="text-left font-semibold py-2">Impact</th>
                <th className="text-right font-semibold py-2">CET1 after</th>
                <th className="text-right font-semibold py-2">Δ</th>
              </tr>
            </thead>
            <tbody>
              {c.capital_actions.rows.map((r) => (
                <tr key={r.action} className="border-b border-border/60 last:border-0">
                  <td className="py-2 text-foreground font-medium">{r.action}</td>
                  <td className="py-2 text-muted-foreground text-xs">{r.detail}</td>
                  <td className="py-2 text-right tabular-nums">{r.cet1_after}</td>
                  <td className="py-2 text-right tabular-nums text-status-red font-medium">{r.delta}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </SectionCard>
      </div>

      <CommandGenie
        title="Ask Capital — Genie One"
        suggestions={[
          "Are we CCAR-safe under severely-adverse?",
          "How does CET1 trend under the severely-adverse CCAR scenario?",
          "Where does RWA concentrate by risk type?",
          "What are our capital ratios today?",
        ]}
      />
    </div>
  )
}
