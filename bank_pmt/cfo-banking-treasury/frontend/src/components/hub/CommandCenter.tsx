import { useEffect, useState } from "react"
import { cn } from "../../lib/utils"
import { KpiTile, SectionCard, AlertRail, TrendLines, PALETTE } from "./ui"
import { CommandGenie } from "./CommandGenie"

interface FedLastEvent {
  type?: string
  amount_m?: number
  direction?: string
  seconds_ago?: number
  events_today?: number
}

interface CommandData {
  updated_seconds_ago: number
  market_ticker: { k: string; v: string; dir: string }[]
  kpis: { key: string; label: string; value: string; sub?: string; status?: string; trend?: number[]; trend_dir?: string; delta?: string }[]
  fed_intraday: { labels: string[]; actual_b: (number | null)[]; projected_b: number[]; floor_b: number }
  fed_last_event?: FedLastEvent
  consolidated_cash: { total_b: number; breakdown: { label: string; value_b: number }[] }
  deposits: {
    total_b: number; insured_b: number; uninsured_b: number; insured_pct: number; uninsured_pct: number
    trend_labels: string[]; total_trend_b: number[]; uninsured_trend_pct: number[]
  }
  genie: { prompt: string; answer: string }
}
interface AlertsData { items: Parameters<typeof AlertRail>[0]["items"] }

/** Last settlement event received on the Fed master account (live event stream). */
function FedLastEventTile({ ev, fallbackSecondsAgo }: { ev?: FedLastEvent; fallbackSecondsAgo?: number }) {
  const [now, setNow] = useState(() => Date.now())
  useEffect(() => {
    const id = setInterval(() => setNow(Date.now()), 1000)
    return () => clearInterval(id)
  }, [])

  const secondsAgo = ev?.seconds_ago ?? fallbackSecondsAgo ?? 0.4
  const time = new Date(now - secondsAgo * 1000).toLocaleTimeString("en-US", {
    timeZone: "America/New_York", hour: "numeric", minute: "2-digit", second: "2-digit",
  })
  const amount = ev?.amount_m != null
    ? `${ev.direction === "out" ? "−" : "+"}$${ev.amount_m.toFixed(1)}M`
    : null

  return (
    <div className="flex items-center justify-between gap-3 flex-wrap rounded-lg border border-border bg-muted/40 px-3.5 py-2.5 mb-3">
      <div className="flex items-center gap-2.5">
        <span className="relative flex h-2 w-2 shrink-0">
          <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-status-green/60" />
          <span className="relative inline-flex rounded-full h-2 w-2 bg-status-green" />
        </span>
        <div>
          <div className="text-[11px] uppercase tracking-wide text-muted-foreground">Last event update</div>
          <div className="text-lg font-semibold text-foreground tabular-nums leading-tight">{time} ET</div>
        </div>
      </div>
      <div className="text-right">
        <div className="text-xs font-medium text-foreground">
          {ev?.type ?? "Fedwire settlement"}
          {amount && <span className="tabular-nums"> {amount}</span>}
        </div>
        <div className="text-[11px] text-muted-foreground">
          {secondsAgo}s stream latency
          {ev?.events_today != null ? ` · ${ev.events_today.toLocaleString()} events today` : " · FedNow / Fedwire feed"}
        </div>
      </div>
    </div>
  )
}

export function CommandCenter({
  command, alerts,
}: {
  command?: CommandData; alerts?: AlertsData
}) {
  if (!command) return null
  const c = command

  const fedData = c.fed_intraday.labels.map((l, i) => ({
    t: l, actual: c.fed_intraday.actual_b[i], projected: c.fed_intraday.projected_b[i],
  }))
  const depData = c.deposits.trend_labels.map((l, i) => ({
    t: l, total: c.deposits.total_trend_b[i], uninsured: c.deposits.uninsured_trend_pct[i],
  }))

  return (
    <div className="space-y-5">
      {/* LIVE strip + market ticker */}
      <div className="flex items-center gap-3 flex-wrap bg-card border border-border rounded-lg px-4 py-2.5">
        <span className="inline-flex items-center gap-2 text-xs font-semibold text-status-green">
          <span className="relative flex h-2 w-2">
            <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-status-green/60" />
            <span className="relative inline-flex rounded-full h-2 w-2 bg-status-green" />
          </span>
          LIVE
        </span>
        <span className="text-[11px] text-muted-foreground">market data · updated {c.updated_seconds_ago}s ago · one governed Unity Catalog</span>
        <div className="ticker-viewport flex-1 min-w-[200px] ml-auto text-xs">
          <div className="ticker-track">
            {[0, 1].map((copy) => (
              <div key={copy} aria-hidden={copy === 1} className="flex items-center gap-6 pr-6 shrink-0">
                {c.market_ticker.map((t) => (
                  <span key={t.k} className="inline-flex items-baseline gap-1.5 whitespace-nowrap">
                    <span className="text-muted-foreground">{t.k}</span>
                    <span className={cn("font-semibold tabular-nums",
                      t.dir === "up" ? "text-status-green" : t.dir === "down" ? "text-status-red" : "text-foreground")}>
                      {t.v}{t.dir === "up" ? " ▲" : t.dir === "down" ? " ▼" : ""}
                    </span>
                  </span>
                ))}
              </div>
            ))}
          </div>
        </div>
      </div>

      {/* KPI tiles */}
      <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-6 gap-3">
        {c.kpis.map((k) => (
          <KpiTile key={k.key} label={k.label} value={k.value} sub={k.sub} status={k.status}
            trendDir={k.trend_dir} delta={k.delta} />
        ))}
      </div>

      {/* Fed intraday + consolidated cash | AI alert rail */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        <div className="space-y-5">
          <SectionCard title="Fed Reserve balance — intraday"
            caption="Live master-account position vs. projection to EOD. Floor = daylight-overdraft threshold.">
            <FedLastEventTile ev={c.fed_last_event} fallbackSecondsAgo={c.updated_seconds_ago} />
            <TrendLines data={fedData} xKey="t" unit="B" height={180}
              refLine={{ y: c.fed_intraday.floor_b, label: `floor $${c.fed_intraday.floor_b}B` }}
              series={[
                { key: "actual", label: "Actual", color: PALETTE.blue },
                { key: "projected", label: "Projected", color: PALETTE.orange, dashed: true },
              ]} />
          </SectionCard>
          <SectionCard title="Consolidated cash position"
            caption={`$${c.consolidated_cash.total_b.toFixed(1)}B across Fed, operating, correspondent & sweep accounts`}>
            <div className="space-y-2">
              {c.consolidated_cash.breakdown.map((b) => {
                const pct = (b.value_b / c.consolidated_cash.total_b) * 100
                return (
                  <div key={b.label} className="flex items-center gap-3">
                    <span className="w-40 text-sm text-muted-foreground truncate">{b.label}</span>
                    <div className="flex-1 h-2.5 bg-muted rounded-full overflow-hidden">
                      <div className="h-full rounded-full" style={{ width: `${pct}%`, background: PALETTE.green }} />
                    </div>
                    <span className="w-14 text-sm text-foreground text-right font-medium tabular-nums">${b.value_b.toFixed(2)}B</span>
                  </div>
                )
              })}
            </div>
          </SectionCard>
        </div>

        <SectionCard title="AI alert rail — reasoned & routed"
          caption="Continuous monitoring across every governed table. Alerts are narrated and routed to the right persona — not pulled from a dashboard.">
          {alerts?.items && <AlertRail items={alerts.items} />}
        </SectionCard>
      </div>

      {/* Deposit base */}
      <SectionCard title="Deposit base — insured vs. uninsured"
          caption="Total balance trend and uninsured mix (the watch item for a super-regional).">
          <div className="flex gap-6 mb-3">
            <div>
              <div className="text-2xl font-semibold text-foreground tabular-nums">${c.deposits.total_b.toFixed(1)}B</div>
              <div className="text-xs text-muted-foreground">total deposits</div>
            </div>
            <div>
              <div className="text-2xl font-semibold text-status-green tabular-nums">{c.deposits.insured_pct}%</div>
              <div className="text-xs text-muted-foreground">insured</div>
            </div>
            <div>
              <div className="text-2xl font-semibold text-status-yellow tabular-nums">{c.deposits.uninsured_pct}%</div>
              <div className="text-xs text-muted-foreground">uninsured</div>
            </div>
          </div>
          <TrendLines data={depData} xKey="t" height={150}
            series={[{ key: "uninsured", label: "Uninsured %", color: PALETTE.orange }]} unit="%" />
      </SectionCard>

      {/* Live Genie One — embedded */}
      <CommandGenie />
    </div>
  )
}
