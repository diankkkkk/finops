import { SectionCard, PersonaBar, StatusPill, UtilBar, PALETTE } from "./ui"
import { CommandGenie } from "./CommandGenie"
import { AlcoPreRead } from "./AlcoPreRead"

interface AlcoData {
  persona: string
  cadence: string
  limits: { limit: string; type: string; threshold: string; current: string; utilization: number; status: string; owner: string }[]
  decision_log: { id: string; from_alert: string; owner: string; when: string; action: string; outcome: string }[]
  pre_read: { quarter: string; sections: string[]; narrative: string }
  insight: string
}

const statusMap: Record<string, { label: string; s: string; color: string }> = {
  ok: { label: "OK", s: "green", color: PALETTE.green },
  near: { label: "NEAR", s: "yellow", color: PALETTE.orange },
  breach: { label: "BREACH", s: "red", color: PALETTE.red },
}

export function TabALCO({ alco, full }: { alco?: AlcoData; full?: Record<string, unknown> }) {
  if (!alco) return null
  const a = alco
  return (
    <div className="space-y-5">
      <PersonaBar persona={a.persona} note={a.cadence} />

      <SectionCard title="Limit utilization — RAG status per ALCO limit"
        caption="Current ÷ threshold, with owner. In production every number traces to source via Unity Catalog lineage.">
        <table className="w-full text-sm">
          <thead>
            <tr className="text-[11px] uppercase tracking-wide text-muted-foreground border-b border-border">
              <th className="text-left font-semibold py-2">Limit</th>
              <th className="text-left font-semibold py-2">Type</th>
              <th className="text-right font-semibold py-2">Threshold</th>
              <th className="text-right font-semibold py-2">Current</th>
              <th className="text-left font-semibold py-2 pl-4 w-40">Utilization</th>
              <th className="text-center font-semibold py-2">Status</th>
              <th className="text-left font-semibold py-2">Owner</th>
            </tr>
          </thead>
          <tbody>
            {a.limits.map((l) => {
              const sm = statusMap[l.status] ?? statusMap.ok
              return (
                <tr key={l.limit} className="border-b border-border/60 last:border-0">
                  <td className="py-2.5 text-foreground font-medium">{l.limit}</td>
                  <td className="py-2.5 text-muted-foreground text-xs">{l.type}</td>
                  <td className="py-2.5 text-right tabular-nums text-muted-foreground">{l.threshold}</td>
                  <td className="py-2.5 text-right tabular-nums text-foreground font-medium">{l.current}</td>
                  <td className="py-2.5 pl-4">
                    <div className="flex items-center gap-2">
                      <UtilBar pct={l.utilization} color={sm.color} />
                      <span className="text-[11px] text-muted-foreground tabular-nums w-8">{l.utilization}%</span>
                    </div>
                  </td>
                  <td className="py-2.5 text-center"><StatusPill status={sm.s}>{sm.label}</StatusPill></td>
                  <td className="py-2.5 text-muted-foreground text-xs">{l.owner}</td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </SectionCard>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        <SectionCard title="Decision log — the audit trail examiners want"
          caption="Every alert → recommendation → action → outcome, logged. The command center as system of record.">
          <div className="space-y-3">
            {a.decision_log.map((d) => (
              <div key={d.id} className="rounded-lg border border-border bg-muted/30 p-3">
                <div className="flex items-center justify-between gap-2 mb-1">
                  <span className="text-xs font-bold text-foreground">{d.id}</span>
                  <span className="text-[11px] text-muted-foreground">from {d.from_alert} · {d.owner} · {d.when}</span>
                </div>
                <div className="text-sm text-foreground"><span className="font-semibold">Action:</span> {d.action}</div>
                <div className="text-xs text-muted-foreground mt-1"><span className="font-semibold">Outcome:</span> {d.outcome}</div>
              </div>
            ))}
          </div>
        </SectionCard>

        <SectionCard title="Agentic ALCO pre-read"
          caption="Reads the gold summary tables and drafts the board pre-read — every number grounded and traceable.">
          <AlcoPreRead outline={a.pre_read} limits={a.limits} decisions={a.decision_log} full={full} />
        </SectionCard>
      </div>

      <CommandGenie
        title="Ask ALCO — Genie One"
        suggestions={[
          "Summarize this quarter for the board.",
          "Which ALCO limits are near or breaching their threshold?",
          "What actions have we taken on the uninsured breach?",
          "Which of our top-20 depositors are overpriced relative to market?",
        ]}
      />
    </div>
  )
}
