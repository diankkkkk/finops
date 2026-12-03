import { KpiTile, SectionCard, PersonaBar, VBars, TrendLines, PALETTE } from "./ui"
import { CommandGenie } from "./CommandGenie"

interface AlmData {
  persona: string
  kpis: { label: string; value: string; sub?: string; status?: string }[]
  nii_by_shock: { shock: string; value_b: number }[]
  repricing_gap: { band: string; value_b: number }[]
  loan_portfolio: { type: string; balance_b: number; pct_float: number; yield_pct: number; rw_pct: number }[]
  loan_repricing: { band: string; value_b: number }[]
  nim_trend: { labels: string[]; nim_pct: number[]; beta: number[] }
  insight: string
}

export function TabALM({ alm }: { alm?: AlmData }) {
  if (!alm) return null
  const nimData = alm.nim_trend.labels.map((l, i) => ({
    t: l, nim: alm.nim_trend.nim_pct[i], beta: alm.nim_trend.beta[i],
  }))
  return (
    <div className="space-y-5">
      <PersonaBar persona={alm.persona} note="positions, loans, deposits, borrowings, hedges, market data" />

      <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-5 gap-3">
        {alm.kpis.map((k) => <KpiTile key={k.label} label={k.label} value={k.value} sub={k.sub} status={k.status} />)}
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        <SectionCard title="ΔNII by rate shock — 12M horizon"
          caption="Net interest income re-shocked ±100/200/300bp on the curve, hedges included. Asset-sensitive: higher rates help.">
          <VBars data={alm.nii_by_shock} xKey="shock" yKey="value_b" unit="B" diverging zeroLine height={230} />
        </SectionCard>
        <SectionCard title="Repricing gap by tenor band"
          caption="Rate-sensitive assets − liabilities. Positive (near tenors) = asset-sensitive.">
          <VBars data={alm.repricing_gap} xKey="band" yKey="value_b" unit="B" diverging zeroLine height={230} />
        </SectionCard>
      </div>

      <SectionCard title="Loan portfolio — asset-side detail"
        caption="Mix, floating share, yield and risk weight. CRE concentration is the RWA hot button feeding Capital.">
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          <table className="w-full text-sm">
            <thead>
              <tr className="text-[11px] uppercase tracking-wide text-muted-foreground border-b border-border">
                <th className="text-left font-semibold py-2">Loan type</th>
                <th className="text-right font-semibold py-2">Balance</th>
                <th className="text-right font-semibold py-2">% float</th>
                <th className="text-right font-semibold py-2">Yield</th>
                <th className="text-right font-semibold py-2">RW</th>
              </tr>
            </thead>
            <tbody>
              {alm.loan_portfolio.map((r) => (
                <tr key={r.type} className="border-b border-border/60 last:border-0">
                  <td className="py-2 text-foreground font-medium">{r.type}</td>
                  <td className="py-2 text-right tabular-nums">${r.balance_b.toFixed(1)}B</td>
                  <td className="py-2 text-right tabular-nums text-muted-foreground">{r.pct_float}%</td>
                  <td className="py-2 text-right tabular-nums text-muted-foreground">{r.yield_pct.toFixed(1)}%</td>
                  <td className="py-2 text-right tabular-nums text-muted-foreground">{r.rw_pct}%</td>
                </tr>
              ))}
            </tbody>
          </table>
          <div>
            <div className="text-xs text-muted-foreground mb-1">Balance repricing in band ($B)</div>
            <VBars data={alm.loan_repricing} xKey="band" yKey="value_b" unit="B" color={PALETTE.blue} height={200} />
          </div>
        </div>
      </SectionCard>

      <SectionCard title="NIM & deposit beta — trend"
        caption="Where margin is headed. Beta rising as customers rotate into higher-cost deposits.">
        <TrendLines data={nimData} xKey="t"
          series={[
            { key: "nim", label: "NIM %", color: PALETTE.green },
            { key: "beta", label: "Deposit beta", color: PALETTE.purple },
          ]} height={210} />
      </SectionCard>

      <CommandGenie
        title="Ask ALM — Genie One"
        suggestions={[
          "What defends NIM if the Fed starts cutting?",
          "How does NII change across rate shocks?",
          "What hedges do we have on and what is their DV01?",
          "Which loan types have the most floating-rate exposure?",
        ]}
      />
    </div>
  )
}
