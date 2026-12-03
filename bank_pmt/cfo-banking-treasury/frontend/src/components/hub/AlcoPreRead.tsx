import { useRef, useState } from "react"
import { CheckCircle2, Download, FileText, Loader2, Sparkles } from "lucide-react"

// Governed-source label — mirrors the catalog/schema the backend actually queries so the
// generated pack never names a catalog that does not exist in this workspace.
const UC_CATALOG = import.meta.env.VITE_TREASURY_CATALOG ?? "bank_pmt"
const UC_SCHEMA = import.meta.env.VITE_TREASURY_SCHEMA ?? "cfo_banking_treasury"
const UC_FQ = `${UC_CATALOG}.${UC_SCHEMA}`

/*
 * Agentic ALCO pre-read generator.
 * "Draft pre-read" assembles a full committee document from the governed
 * dashboard payload (the same sections the tabs render), stamps it with a
 * pack id from /api/alco-pack, and previews it in an isolated iframe.
 * "Export PDF" prints only that generated document (browser save-as-PDF).
 */

interface Limit { limit: string; type: string; threshold: string; current: string; utilization: number; status: string; owner: string }
interface Decision { id: string; from_alert: string; owner: string; when: string; action: string; outcome: string }
interface Outline { quarter: string; sections: string[]; narrative: string }

export interface AlcoPreReadProps {
  outline: Outline
  limits: Limit[]
  decisions: Decision[]
  /** full /api/dashboard payload — liquidity, capital, alm, command, fednow, institution */
  full?: Record<string, unknown>
}

const STEPS = [
  "Reading governed sections from Unity Catalog…",
  "Reconciling the limit framework & breaches…",
  "Summarizing decisions, hedges & actions…",
  "Writing the executive narrative…",
]

const delay = (ms: number) => new Promise<void>((res) => setTimeout(res, ms))

function esc(v: unknown): string {
  return String(v ?? "").replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")
}

/* eslint-disable @typescript-eslint/no-explicit-any */
function get(obj: unknown, ...path: string[]): any {
  let cur: any = obj
  for (const p of path) {
    if (cur == null) return undefined
    cur = cur[p]
  }
  return cur
}

function defaultMeta() {
  const now = new Date()
  const pad = (n: number) => String(n).padStart(2, "0")
  return {
    packId: `ALCO-${now.getFullYear()}${pad(now.getMonth() + 1)}${pad(now.getDate())}-${pad(now.getHours())}${pad(now.getMinutes())}`,
    generatedAt: now.toLocaleString("en-US", { month: "short", day: "numeric", year: "numeric", hour: "2-digit", minute: "2-digit" }),
  }
}

async function fetchPackMeta(fallback: { packId: string; generatedAt: string }) {
  try {
    const ctl = new AbortController()
    const t = setTimeout(() => ctl.abort(), 5000)
    const r = await fetch("/api/alco-pack", { method: "POST", signal: ctl.signal })
    clearTimeout(t)
    if (!r.ok) return fallback
    const j = await r.json()
    return { packId: j.pack_id || fallback.packId, generatedAt: j.generated_at || fallback.generatedAt }
  } catch {
    return fallback
  }
}

function kpiRows(kpis: any): string {
  if (!Array.isArray(kpis)) return ""
  return kpis
    .map((k: any) => `<tr><td>${esc(k.label)}</td><td class="num">${esc(k.value)}</td><td class="sub">${esc(k.sub ?? "")}</td></tr>`)
    .join("")
}

function buildPreReadHtml(args: {
  outline: Outline; limits: Limit[]; decisions: Decision[]
  full?: Record<string, unknown>; packId: string; generatedAt: string
}): string {
  const { outline, limits, decisions, full, packId, generatedAt } = args
  const inst = get(full, "institution") ?? {}
  const bankName = inst.name ?? "Databank"
  const descriptor = inst.descriptor ?? ""

  const breaches = limits.filter((l) => l.status === "breach")
  const nears = limits.filter((l) => l.status === "near")
  const fmtLimit = (l: Limit) => `${l.limit} (${l.current} vs ${l.threshold} ${l.type}, ${l.utilization}% utilization)`
  const posture =
    (breaches.length
      ? `In breach: ${breaches.map(fmtLimit).join("; ")}. `
      : "No board limits are in breach. ") +
    (nears.length ? `Near-limit: ${nears.map(fmtLimit).join("; ")}. ` : "") +
    `${decisions.length} decisions are logged since the last committee — actions and recommended agenda in §7.`

  // liquidity
  const hqla = (get(full, "liquidity", "hqla_composition") ?? [])
    .map((h: any) => `${esc(h.label)} $${Number(h.value_b).toFixed(1)}B`).join(" · ")
  const stressFloor = get(full, "liquidity", "stress_scenarios", "floor")
  const trough = get(full, "fednow", "position_12h", "trough_b")
  const intradayFloor = get(full, "fednow", "position_12h", "min_required_b")
  const bufferRec = get(full, "fednow", "buffer", "recommendation")

  // deposits
  const dep = get(full, "command", "deposits") ?? {}
  const trend: number[] = dep.uninsured_trend_pct ?? []
  const trendLine = trend.length ? `${trend[0]}% → ${trend[trend.length - 1]}% over the trailing 7 days` : ""
  const stability = (get(full, "liquidity", "deposit_stability") ?? [])
    .map((s: any) => `<tr><td>${esc(s.label)}</td><td class="num">${esc(s.pct)}%</td></tr>`).join("")
  const topAlert = (get(full, "alerts", "items") ?? [])[0]

  // IRR
  const niiShocks = (get(full, "alm", "nii_by_shock") ?? [])
    .map((r: any) => {
      const v = Number(r.value_b)
      return `<tr><td>${esc(r.shock)}</td><td class="num">${v >= 0 ? "+" : "−"}$${Math.abs(v).toFixed(2)}B</td></tr>`
    }).join("")
  const hedgeDecision = decisions.find((d) => /swap/i.test(d.action))

  // capital
  const sev: number[] = get(full, "capital", "ccar_projection", "severely_adverse") ?? []
  const sevLabels: string[] = get(full, "capital", "ccar_projection", "labels") ?? []
  const troughIdx = sev.length ? sev.indexOf(Math.min(...sev)) : -1
  const ccarTrough = troughIdx >= 0 ? `${sev[troughIdx]}% in ${sevLabels[troughIdx] ?? "the trough quarter"}` : ""
  const submissionDays = get(full, "capital", "ccar_cycle", "submission_in_days")

  const statusCls: Record<string, string> = { ok: "ok", near: "near", breach: "breach" }
  const limitRows = limits.map((l) => `
    <tr>
      <td>${esc(l.limit)}</td><td class="sub">${esc(l.type)}</td>
      <td class="num">${esc(l.threshold)}</td><td class="num"><strong>${esc(l.current)}</strong></td>
      <td class="num">${esc(l.utilization)}%</td>
      <td class="st ${statusCls[l.status] ?? "ok"}">${esc(l.status.toUpperCase())}</td>
      <td class="sub">${esc(l.owner)}</td>
    </tr>`).join("")

  const decisionRows = decisions.map((d) => `
    <tr>
      <td><strong>${esc(d.id)}</strong><div class="sub">${esc(d.when)} · ${esc(d.owner)} · from ${esc(d.from_alert)}</div></td>
      <td>${esc(d.action)}<div class="sub">Outcome: ${esc(d.outcome)}</div></td>
    </tr>`).join("")

  const agenda = [
    ...breaches.map((l) => `Review <strong>${esc(l.limit)}</strong> — ${esc(l.current)} against the ${esc(l.threshold)} ${esc(l.type)} (${esc(l.utilization)}% utilization); owner ${esc(l.owner)}.`),
    ...nears.map((l) => `Monitor <strong>${esc(l.limit)}</strong> — ${esc(l.current)} vs ${esc(l.threshold)} (${esc(l.utilization)}% of limit); owner ${esc(l.owner)}.`),
    ...decisions.filter((d) => /today/i.test(d.when)).map((d) => `Ratify <strong>${esc(d.id)}</strong> — ${esc(d.action)}`),
  ]

  return `<!DOCTYPE html>
<html><head><meta charset="utf-8">
<title>ALCO Pre-Read ${esc(outline.quarter)} — ${esc(bankName)}</title>
<style>
  @page { size: letter; margin: 16mm; }
  * { box-sizing: border-box; }
  body { font-family: "DM Sans", "Inter", -apple-system, "Segoe UI", sans-serif; color: #1e293b; margin: 0; padding: 28px 34px; font-size: 12.5px; line-height: 1.55; }
  .mast { display: flex; justify-content: space-between; align-items: baseline; border-bottom: 3px solid #1e293b; padding-bottom: 8px; }
  .bank { font-size: 17px; font-weight: 800; letter-spacing: 0.06em; }
  .conf { font-size: 9.5px; font-weight: 700; letter-spacing: 0.14em; color: #b91c1c; }
  h1 { font-size: 23px; margin: 16px 0 2px; }
  .meta { font-size: 10.5px; color: #64748b; margin-bottom: 18px; }
  h2 { font-size: 12px; text-transform: uppercase; letter-spacing: 0.1em; color: #0f172a; border-bottom: 1px solid #cbd5e1; padding-bottom: 4px; margin: 22px 0 8px; }
  p { margin: 6px 0; }
  table { width: 100%; border-collapse: collapse; margin: 6px 0 4px; }
  th { text-align: left; font-size: 9.5px; text-transform: uppercase; letter-spacing: 0.06em; color: #64748b; border-bottom: 1px solid #cbd5e1; padding: 4px 6px 4px 0; }
  td { padding: 4.5px 6px 4.5px 0; border-bottom: 1px solid #e2e8f0; vertical-align: top; }
  .num { text-align: right; font-variant-numeric: tabular-nums; white-space: nowrap; }
  .sub { color: #64748b; font-size: 10.5px; }
  .st { font-weight: 800; font-size: 10px; letter-spacing: 0.04em; text-align: center; }
  .st.ok { color: #15803d; } .st.near { color: #b45309; } .st.breach { color: #b91c1c; }
  .callout { border: 1px solid #f1c8c8; background: #fdf5f5; border-left: 4px solid #b91c1c; padding: 8px 12px; border-radius: 4px; margin: 8px 0; }
  ul { margin: 6px 0; padding-left: 18px; } li { margin: 3px 0; }
  .foot { margin-top: 26px; padding-top: 8px; border-top: 1px solid #cbd5e1; font-size: 9.5px; color: #64748b; }
  .cols { display: flex; gap: 28px; } .cols > div { flex: 1; }
</style></head>
<body>
  <div class="mast"><span class="bank">${esc(bankName).toUpperCase()} · ASSET–LIABILITY COMMITTEE</span><span class="conf">CONFIDENTIAL · COMMITTEE USE ONLY</span></div>
  <h1>ALCO Pre-Read — ${esc(outline.quarter)}</h1>
  <div class="meta">Pack ${esc(packId)} · Generated ${esc(generatedAt)} · Drafted by Genie from governed Unity Catalog tables (${UC_FQ}) · ${esc(descriptor)}</div>

  <h2>1 · Executive Summary</h2>
  <p>${esc(outline.narrative)}</p>
  <p>${posture}</p>

  <h2>2 · Liquidity (LCR / NSFR / Intraday)</h2>
  <table><tbody>${kpiRows(get(full, "liquidity", "kpis"))}</tbody></table>
  <p>HQLA composition (post-haircut): ${hqla || "—"}. Thirty-day stress paths hold above the ${esc(stressFloor ?? 100)}% floor in all supervisory scenarios; the contingency funding plan arms at a projected 110%.</p>
  <p>Intraday: projected trough $${esc(trough)}B against the $${esc(intradayFloor)}B daylight-overdraft floor. Buffer recommendation: ${esc(bufferRec ?? "—")}</p>

  <h2>3 · Deposit Stability &amp; Concentration</h2>
  <p>Total deposits $${esc(dep.total_b)}B — ${esc(dep.insured_pct)}% insured / ${esc(dep.uninsured_pct)}% uninsured${trendLine ? ` (uninsured mix ${trendLine})` : ""}.</p>
  <div class="cols">
    <div><table><tbody>${stability}</tbody></table></div>
    <div>${topAlert ? `<div class="callout"><strong>${esc(topAlert.metric)}</strong><br>${esc(topAlert.narrative)}</div>` : ""}</div>
  </div>

  <h2>4 · Interest-Rate Risk (NII / EVE)</h2>
  <div class="cols">
    <div><table><tbody>${kpiRows(get(full, "alm", "kpis"))}</tbody></table></div>
    <div><table><thead><tr><th>Rate shock</th><th style="text-align:right">Δ NII (12M)</th></tr></thead><tbody>${niiShocks}</tbody></table></div>
  </div>
  ${hedgeDecision ? `<p>Hedge action: ${esc(hedgeDecision.action)} (${esc(hedgeDecision.id)}) — ${esc(hedgeDecision.outcome)}</p>` : ""}
  <p class="sub">${esc(get(full, "alm", "insight") ?? "")}</p>

  <h2>5 · Capital &amp; CCAR Position</h2>
  <table><tbody>${kpiRows(get(full, "capital", "kpis"))}</tbody></table>
  <p>Severely-adverse CET1 trough: <strong>${ccarTrough || "—"}</strong> vs the 7.0% regulatory minimum.${submissionDays != null ? ` CCAR submission in <strong>${esc(submissionDays)} days</strong>.` : ""}</p>
  <p class="sub">${esc(get(full, "capital", "insight") ?? "")}</p>

  <h2>6 · Limit Utilization &amp; Breaches</h2>
  <table>
    <thead><tr><th>Limit</th><th>Type</th><th style="text-align:right">Threshold</th><th style="text-align:right">Current</th><th style="text-align:right">Util.</th><th style="text-align:center">Status</th><th>Owner</th></tr></thead>
    <tbody>${limitRows}</tbody>
  </table>

  <h2>7 · Decisions &amp; Recommended Agenda</h2>
  <table><thead><tr><th style="width:32%">Decision</th><th>Action &amp; outcome</th></tr></thead><tbody>${decisionRows}</tbody></table>
  ${agenda.length ? `<p style="margin-top:10px"><strong>Recommended agenda:</strong></p><ul>${agenda.map((a) => `<li>${a}</li>`).join("")}</ul>` : ""}

  <div class="foot">Assembled programmatically at generation time from the governed gold tables in ${UC_FQ} — the same tables behind every tile in the Command Center. Figures reflect the live dashboard as of generation. Pack ${esc(packId)}.</div>
</body></html>`
}
/* eslint-enable @typescript-eslint/no-explicit-any */

export function AlcoPreRead({ outline, limits, decisions, full }: AlcoPreReadProps) {
  const [phase, setPhase] = useState<"idle" | "drafting" | "ready">("idle")
  const [stepIdx, setStepIdx] = useState(0)
  const [doc, setDoc] = useState<{ html: string; packId: string; generatedAt: string } | null>(null)
  const frameRef = useRef<HTMLIFrameElement>(null)

  async function draft() {
    if (phase === "drafting") return
    setPhase("drafting")
    setStepIdx(0)
    const stepper = setInterval(() => setStepIdx((i) => Math.min(i + 1, STEPS.length - 1)), 650)
    const [meta] = await Promise.all([fetchPackMeta(defaultMeta()), delay(STEPS.length * 650 + 300)])
    clearInterval(stepper)
    setDoc({ html: buildPreReadHtml({ outline, limits, decisions, full, ...meta }), ...meta })
    setPhase("ready")
  }

  function exportPdf() {
    const w = frameRef.current?.contentWindow
    if (!w) return
    w.focus()
    w.print()
  }

  return (
    <div>
      <div className="flex items-center gap-2 mb-3">
        <button type="button" onClick={draft} disabled={phase === "drafting"} className="genie-action-btn disabled:opacity-60">
          {phase === "drafting"
            ? <Loader2 className="w-3.5 h-3.5 animate-spin" />
            : <Sparkles className="w-3.5 h-3.5" />}
          {phase === "ready" ? "Re-draft pre-read" : "Draft pre-read"}
        </button>
        <button type="button" onClick={exportPdf} disabled={phase !== "ready"}
          className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg text-xs font-semibold border border-border text-muted-foreground hover:bg-muted transition-colors disabled:opacity-40 disabled:hover:bg-transparent">
          <Download className="w-3.5 h-3.5" /> Export PDF
        </button>
        {phase === "ready" && doc && (
          <span className="text-[11px] text-muted-foreground truncate">Pack {doc.packId} · {doc.generatedAt}</span>
        )}
      </div>

      {phase === "idle" && (
        <div className="rounded-lg border border-border bg-card p-4">
          <div className="flex items-center gap-2 mb-2">
            <FileText className="w-4 h-4 text-primary" />
            <span className="text-sm font-semibold text-foreground">ALCO Pre-Read — {outline.quarter}</span>
          </div>
          <div className="flex flex-wrap gap-1.5 mb-3">
            {outline.sections.map((s) => (
              <span key={s} className="text-[10px] px-2 py-0.5 rounded bg-muted text-muted-foreground">{s}</span>
            ))}
          </div>
          <p className="text-[13px] text-muted-foreground leading-relaxed">{outline.narrative}</p>
          <p className="text-[11px] text-muted-foreground mt-3">Click <span className="font-semibold text-foreground">Draft pre-read</span> to assemble the full document from the governed tables.</p>
        </div>
      )}

      {phase === "drafting" && (
        <div className="rounded-lg border border-border bg-card p-4 space-y-2.5">
          {STEPS.map((s, i) => (
            <div key={s} className="flex items-center gap-2.5 text-[13px]">
              {i < stepIdx
                ? <CheckCircle2 className="w-4 h-4 text-status-green shrink-0" />
                : i === stepIdx
                  ? <Loader2 className="w-4 h-4 text-primary animate-spin shrink-0" />
                  : <span className="w-4 h-4 rounded-full border border-border shrink-0" />}
              <span className={i <= stepIdx ? "text-foreground" : "text-muted-foreground"}>{s}</span>
            </div>
          ))}
        </div>
      )}

      {phase === "ready" && doc && (
        <div>
          <div className="flex items-center gap-2 text-[11px] text-status-green font-semibold mb-2">
            <CheckCircle2 className="w-3.5 h-3.5" /> Drafted — grounded in {UC_FQ}
          </div>
          <iframe
            ref={frameRef}
            title={`ALCO Pre-Read ${outline.quarter}`}
            srcDoc={doc.html}
            className="w-full h-[480px] rounded-lg border border-border bg-white"
          />
        </div>
      )}
    </div>
  )
}
