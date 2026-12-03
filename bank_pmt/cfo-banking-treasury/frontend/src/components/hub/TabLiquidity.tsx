import { CheckCircle2 } from "lucide-react"
import { KpiTile, SectionCard, SectionDivider, PersonaBar, TrendLines, UtilBar, PALETTE } from "./ui"
import { CommandGenie } from "./CommandGenie"
import { HqlaTag } from "../dashboard/panel-components"
import { TabFedNow } from "./TabFedNow"

interface LiquidityData {
  persona: string
  kpis: { label: string; value: string; sub?: string; status?: string }[]
  runoff_survival: { labels: string[]; base_pct: number[]; stress_pct: number[] }
  deposit_stability: { label: string; pct: number; color: string }[]
  stress_scenarios: { labels: string[]; baseline: number[]; adverse: number[]; severely_adverse: number[]; floor: number }
  hqla_composition: { level: string; label: string; value_b: number }[]
  funding_mix: { type: string; balance_b: number; rate_pct: number }[]
  regulatory_filing: { form: string; cadence: string; status: string; last_submitted: string; note: string }
  insight: string
}

const barColor: Record<string, string> = {
  green: PALETTE.green, yellow: PALETTE.orange, blue: PALETTE.blue, gold: "#EAB308", red: PALETTE.red,
}

export function TabLiquidity({ liquidity, fednow }: {
  liquidity?: LiquidityData
  fednow?: Parameters<typeof TabFedNow>[0]["fednow"]
}) {
  if (!liquidity) return null
  const q = liquidity
  const runoff = q.runoff_survival.labels.map((l, i) => ({ t: l, base: q.runoff_survival.base_pct[i], stress: q.runoff_survival.stress_pct[i] }))
  const stress = q.stress_scenarios.labels.map((l, i) => ({
    t: l, baseline: q.stress_scenarios.baseline[i], adverse: q.stress_scenarios.adverse[i], severe: q.stress_scenarios.severely_adverse[i],
  }))
  return (
    <div className="space-y-5">
      <PersonaBar persona={q.persona} note="cash, fed account, securities, deposits, borrowings, commitments" />

      <SectionDivider title="Structural liquidity & funding" note="LCR / NSFR, deposit stability, stress & HQLA" />

      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
        {q.kpis.map((k) => <KpiTile key={k.label} label={k.label} value={k.value} sub={k.sub} status={k.status} />)}
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        <SectionCard title="LCR under stress — 30-day survival"
          caption="Projected LCR path under baseline, adverse and severely-adverse scenarios. CFP trigger arms at 110%.">
          <TrendLines data={stress} xKey="t" unit="%" height={230}
            refLine={{ y: q.stress_scenarios.floor, label: `floor ${q.stress_scenarios.floor}%` }}
            series={[
              { key: "baseline", label: "Baseline", color: PALETTE.green },
              { key: "adverse", label: "Adverse", color: PALETTE.orange },
              { key: "severe", label: "Severely adverse", color: PALETTE.red },
            ]} />
        </SectionCard>
        <SectionCard title="Deposit runoff — velocity, not just magnitude"
          caption="Cumulative runoff over 30 days: base case vs. 2× velocity stress.">
          <TrendLines data={runoff} xKey="t" unit="%" height={230}
            series={[
              { key: "base", label: "Base case", color: PALETTE.green },
              { key: "stress", label: "Stress (2×)", color: PALETTE.red },
            ]} />
        </SectionCard>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        <SectionCard title="Deposit stability panel" caption="Insured vs. uninsured, core vs. non-core, concentration.">
          <div className="space-y-3">
            {q.deposit_stability.map((d) => (
              <div key={d.label} className="flex items-center gap-3">
                <span className="w-44 text-sm text-muted-foreground">{d.label}</span>
                <div className="flex-1"><UtilBar pct={d.pct} color={barColor[d.color]} /></div>
                <span className="w-10 text-sm text-foreground text-right font-medium tabular-nums">{d.pct}%</span>
              </div>
            ))}
          </div>
        </SectionCard>
        <SectionCard title="HQLA & funding mix" caption="High-quality liquid assets by level and the wholesale funding stack.">
          <div className="space-y-1.5 mb-4">
            {q.hqla_composition.map((h) => (
              <div key={h.level} className="flex justify-between items-center py-1.5 border-b border-border/60 last:border-0">
                <span className="text-sm text-muted-foreground">{h.label}<HqlaTag level={h.level as "l1" | "l2a" | "l2b"} /></span>
                <span className="text-sm font-medium tabular-nums">${h.value_b.toFixed(1)}B</span>
              </div>
            ))}
          </div>
          <table className="w-full text-sm">
            <thead>
              <tr className="text-[11px] uppercase tracking-wide text-muted-foreground border-b border-border">
                <th className="text-left font-semibold py-1.5">Funding source</th>
                <th className="text-right font-semibold py-1.5">Balance</th>
                <th className="text-right font-semibold py-1.5">Rate</th>
              </tr>
            </thead>
            <tbody>
              {q.funding_mix.map((f) => (
                <tr key={f.type} className="border-b border-border/60 last:border-0">
                  <td className="py-1.5 text-foreground">{f.type}</td>
                  <td className="py-1.5 text-right tabular-nums">${f.balance_b.toFixed(1)}B</td>
                  <td className="py-1.5 text-right tabular-nums text-muted-foreground">{f.rate_pct.toFixed(2)}%</td>
                </tr>
              ))}
            </tbody>
          </table>
        </SectionCard>
      </div>

      <SectionCard title={`Regulatory filing — ${q.regulatory_filing.form}`} caption={`${q.regulatory_filing.cadence} liquidity monitoring report`}>
        <div className="flex items-center gap-3 rounded-lg bg-status-green/10 border border-status-green/20 px-4 py-3">
          <CheckCircle2 className="w-6 h-6 text-status-green shrink-0" />
          <div>
            <div className="text-sm font-semibold text-foreground">{q.regulatory_filing.status} · {q.regulatory_filing.last_submitted}</div>
            <div className="text-xs text-muted-foreground mt-0.5">{q.regulatory_filing.note}</div>
          </div>
        </div>
      </SectionCard>

      {/* FedNow control tower — consolidated into this tab */}
      {fednow && (
        <>
          <SectionDivider title="FedNow Control Tower" note="real-time intraday position, settlement & buffer economics" />
          <TabFedNow fednow={fednow} />
        </>
      )}

      <CommandGenie
        title="Ask Liquidity & FedNow — Genie One"
        suggestions={[
          "What's the binding liquidity constraint right now?",
          "When did uninsured deposits cross the 40% ceiling?",
          "Who is driving the uninsured deposit increase?",
          "What were the largest wires today?",
        ]}
      />
    </div>
  )
}
