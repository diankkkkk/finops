import type { Dashboard, FilterState, TaxRow } from "./types"
import { fmtK, fmtM, pct, compactInt } from "./format"

export const EMPTY_FILTERS: FilterState = {
  region: "All", legal_entity: "All", lob: "All", workspace: "All", provider: "All",
}
export function anyActive(f: FilterState): boolean {
  return Object.values(f).some((v) => v !== "All")
}

const FRONTIER_SHORTS = ["Anthropic", "OpenAI", "Google"]

function providerShare(ent: TaxRow, p: string, providers: Dashboard["providers"]): number {
  const fr = providers.frontier.find((x) => x.short === p)
  if (fr) return (ent.frontier / 100) * fr.share
  if (p === "Open-weight") return ((100 - ent.frontier) / 100) * (providers.nonfrontier[0]?.share ?? 0)
  if (p === "Fine-tuned") return ((100 - ent.frontier) / 100) * (providers.nonfrontier[1]?.share ?? 0)
  return 0
}

// LOB options available given the selected legal entity (cascade).
export function lobOptionsFor(base: Dashboard, legal: string): string[] {
  if (legal === "All") return base.filters.options.lob
  const dims = base.filters.entity_dims
  return base.filters.options.lob.filter((name) => (dims[name]?.legal ?? "") === legal)
}

/** Recompute the whole dashboard for the active filters — client-side, no refetch. */
export function computeView(base: Dashboard, f: FilterState): Dashboard {
  if (!anyActive(f)) return base
  const dims = base.filters.entity_dims
  const providers = base.providers
  const providerActive = f.provider !== "All"
  const baseTax = providers.tax

  const rows = baseTax.map((ent) => {
    const d = dims[ent.name] || { legal: "", region: {}, workspace: {} }
    const regionW = f.region === "All" ? 1 : d.region[f.region] ?? 0
    const workW = f.workspace === "All" ? 1 : d.workspace[f.workspace] ?? 0
    const provW = f.provider === "All" ? 1 : providerShare(ent, f.provider, providers)
    const legalMatch = f.legal_entity === "All" || d.legal === f.legal_entity
    const lobMatch = f.lob === "All" || ent.name === f.lob
    const keep = legalMatch && lobMatch
    const m = regionW * workW * provW
    let frFrac = ent.frontier / 100
    if (providerActive) frFrac = FRONTIER_SHORTS.includes(f.provider) ? 1 : 0
    return { ent, m, keep, eSpend: keep ? ent.spend * m : 0, eBudget: keep ? ent.budget * m : 0, frFrac }
  })
  const kept = rows.filter((r) => r.keep)
  const byName = new Map(rows.map((r) => [r.ent.name, r]))

  const groupSpend = kept.reduce((s, r) => s + r.eSpend, 0)
  const groupBudget = kept.reduce((s, r) => s + r.eBudget, 0)
  const frontier$ = kept.reduce((s, r) => s + r.eSpend * r.frFrac, 0)
  const frontierPct = groupSpend > 0 ? (frontier$ / groupSpend) * 100 : 0
  const openPct = 100 - frontierPct
  const ccTotal = kept.filter((r) => r.ent.kind === "cc").reduce((s, r) => s + r.eSpend, 0)
  const variance = groupBudget > 0 ? ((groupSpend - groupBudget) / groupBudget) * 100 : 0
  const atRisk = kept.filter((r) => r.eBudget > 0 && r.eSpend / r.eBudget >= 1.0).length

  const last = base.opex.totals.length - 1
  const totalBase = baseTax.reduce((s, e) => s + e.spend, 0)
  const spendMult = totalBase > 0 ? groupSpend / totalBase : 0
  const regionScale = f.region === "All" ? 1 : baseTax.reduce((s, e) => s + e.spend * (dims[e.name]?.region[f.region] ?? 0), 0) / totalBase
  const workScale = f.workspace === "All" ? 1 : baseTax.reduce((s, e) => s + e.spend * (dims[e.name]?.workspace[f.workspace] ?? 0), 0) / totalBase
  const groupScale = regionScale * workScale

  // ---- opex stacks (compute first so KPI/capstat ratios tie to the chart) ----
  // The AI Platform line scales with the filtered AI spend; the non-AI opex
  // categories are group-level, so they scale by the region/workspace slice only.
  const stacks = base.opex.stacks.map((s) => ({
    ...s, values: s.values.map((v) => +(v * (s.hot ? spendMult : groupScale)).toFixed(3)),
  }))
  const totals = base.opex.months.map((_, i) => stacks.reduce((sm, s) => sm + s.values[i], 0))
  const aiStack = stacks.find((s) => s.hot)!
  const aiPctSeries = base.opex.months.map((_, i) => (totals[i] > 0 ? +(aiStack.values[i] / totals[i] * 100).toFixed(3) : 0))
  const revenueScaled = base.opex.revenue.map((v) => +(v * groupScale).toFixed(2))

  // AI as % of Opex == last-month AI stack / last-month opex-stack total (identical
  // to the "% of Total Opex" chart). AI as % of Revenue == AI spend / group revenue.
  const aiPctOpex = aiPctSeries[last]
  const denomRev = revenueScaled[last]
  const aiPctRev = denomRev > 0 ? (groupSpend / 1000 / denomRev) * 100 : 0

  // ---- KPIs (base 6 order) ----
  const kpis = base.kpis.map((k) => ({ ...k }))
  kpis[0] = { ...kpis[0], v: fmtK(groupSpend), dir: variance > 0 ? "down" : "up",
    d: `${variance > 0 ? "▲" : "▼"} ${Math.abs(variance).toFixed(1)}% vs ${fmtK(groupBudget)} budget` }
  kpis[1] = { ...kpis[1], v: pct(aiPctOpex, 2), d: "share of opex (filtered)" }
  kpis[2] = { ...kpis[2], v: pct(aiPctRev, 2), d: "share of revenue (filtered)" }
  kpis[3] = { ...kpis[3], v: `${Math.round(frontierPct)} / ${Math.round(openPct)}`, d: frontierPct >= 60 ? "frontier-heavy" : "balanced" }
  kpis[5] = { ...kpis[5], v: String(atRisk), d: `of ${kept.length} tracked` }

  // ---- providers.tax (filtered entities) ----
  const tax = kept.map((r) => ({ ...r.ent, spend: Math.round(r.eSpend), budget: Math.round(r.eBudget), frontier: Math.round(r.frFrac * 100) }))

  // ---- opex (stacks/totals/series computed above) ----
  const opex = {
    ...base.opex,
    stacks,
    budget: { ...base.opex.budget, values: base.opex.budget.values.map((v) => +(v * groupScale).toFixed(2)) },
    totals,
    revenue: revenueScaled,
    ai_pct_opex: aiPctSeries,
    ai_trend: base.opex.ai_trend.map((v) => Math.round(v * spendMult)),
    stats: base.opex.stats.map((st, i) =>
      i === 0 ? { ...st, n: pct(aiPctOpex, 2), sub: "for the current filter" }
        : i === 1 ? { ...st, n: pct(aiPctRev, 2), sub: "for the current filter" } : st),
  }

  // ---- control ----
  const controlRows = kept
    .filter((r) => r.eBudget > 0)
    .map((r) => {
      const util = (r.eSpend / r.eBudget) * 100
      return { name: r.ent.name, kind: r.ent.kind, spend: Math.round(r.eSpend), budget: Math.round(r.eBudget),
        util: +util.toFixed(1), owner: (base.control.rows.find((c) => c.name === r.ent.name) || {}).owner,
        owner_title: (base.control.rows.find((c) => c.name === r.ent.name) || {}).owner_title,
        status: util >= 108 ? "critical" : util >= 90 ? "warning" : "good" }
    })
    .sort((a, b) => b.util - a.util)
  const control = {
    stats: [
      base.control.stats[0],
      base.control.stats[1],
      { ...base.control.stats[2], n: String(atRisk), sub: `of ${controlRows.length} tracked budgets` },
    ],
    rows: controlRows,
  }

  // ---- reallocation ----
  const lobRows = baseTax.filter((e) => e.kind === "lob")
  const scaledCc = base.realloc.rows.map((cc) => {
    const m = byName.get(cc.cc)
    const mult = m && m.keep ? m.m : 0
    return { ...cc, spend: Math.round(cc.spend * mult), amounts: cc.amounts.map((a) => Math.round(a * mult)) }
  })
  const lobNet = lobRows.map((lob, li) => {
    const m = byName.get(lob.name)
    const direct = m && m.keep ? Math.round(m.eSpend) : 0
    const allocated = scaledCc.reduce((s, cc) => s + cc.amounts[li], 0)
    return { name: lob.name, short: lob.short, direct, allocated, net: direct + allocated }
  }).filter((n) => (f.lob === "All" ? true : n.name === f.lob) && (n.net > 0 || f.lob !== "All"))
  const toPc = scaledCc.reduce((s, cc) => s + (cc.amounts[4] ?? 0), 0)
  const realloc = { ...base.realloc, rows: scaledCc, lob_net: lobNet, cc_total: ccTotal,
    cc_pct: groupSpend > 0 ? Math.round(ccTotal / groupSpend * 100) : 0,
    total_to_pc: ccTotal > 0 ? Math.round(toPc / ccTotal * 100) : 0 }

  // ---- value lens ----
  const points = base.value.points
    .filter((p) => {
      const m = byName.get(p.name)
      return m && m.keep
    })
    .map((p) => {
      const m = byName.get(p.name)!
      const net = m.eSpend + scaledCc.reduce((s, cc) => {
        const idx = lobRows.findIndex((l) => l.name === p.name)
        return s + (idx >= 0 ? cc.amounts[idx] : 0)
      }, 0)
      const runShare = base.value.points.find((x) => x.name === p.name) ? (p.run / (p.run + p.change)) : 0.6
      const run = net * runShare
      const change = net - run
      return { ...p, net: Math.round(net), run: Math.round(run), change: Math.round(change),
        x: p.opex > 0 ? +(run / 1000 / p.opex * 100).toFixed(3) : 0,
        y: p.revenue > 0 ? +(change / 1000 / p.revenue * 100).toFixed(3) : 0 }
    })
  // recompute the run/change value cells from the filtered points so the 2x2
  // totals tie to the scatter bubbles (and to the filtered opex/revenue denominators).
  const runTot = points.reduce((s, p) => s + p.run, 0)
  const chgTot = points.reduce((s, p) => s + p.change, 0)
  const vOpex = totals[last]
  const vRev = revenueScaled[last]
  const cells = base.value.cells.map((c) => ({ ...c }))
  if (cells[0]) { cells[0].n = fmtK(runTot); cells[0].sub = `${groupSpend > 0 ? Math.round(runTot / groupSpend * 100) : 0}% of group AI spend. Keeping today's products, channels and controls running.` }
  if (cells[1]) { cells[1].n = pct(vOpex > 0 ? runTot / 1000 / vOpex * 100 : 0, 2); cells[1].sub = `Measured against ${fmtM(vOpex)}/mo group opex — the right denominator for an operating cost.` }
  if (cells[2]) { cells[2].n = fmtK(chgTot); cells[2].sub = `${groupSpend > 0 ? Math.round(chgTot / groupSpend * 100) : 0}% of group AI spend. New products, new channels, migration and build work.` }
  if (cells[3]) { cells[3].n = pct(vRev > 0 ? chgTot / 1000 / vRev * 100 : 0, 2); cells[3].sub = `Measured against ${fmtM(vRev)}/mo group revenue — the right denominator for an investment.` }
  const value = { ...base.value, points, cells }

  // ---- workforce (headcount / people cost scale with the region+workspace slice;
  // provider filter doesn't apply to headcount, so it stays group-level for that) ----
  const wfRows = base.workforce.rows
    .filter((r) => { const m = byName.get(r.name); return m && m.keep })
    .map((r) => {
      const d = dims[r.name] || { legal: "", region: {}, workspace: {} }
      const regionW = f.region === "All" ? 1 : d.region[f.region] ?? 0
      const workW = f.workspace === "All" ? 1 : d.workspace[f.workspace] ?? 0
      const mult = regionW * workW
      const hc_budget = Math.round(r.hc_budget * mult)
      const hc_actual = Math.round(r.hc_actual * mult)
      const people = r.people_cost_k * mult
      const es = byName.get(r.name)!.eSpend
      return { ...r, hc_budget, hc_actual, delta_fte: hc_budget - hc_actual,
        people_cost_k: Math.round(people), ai_spend_k: Math.round(es),
        ai_pct_people: people > 0 ? +(es / people * 100).toFixed(1) : 0 }
    })
  const wfCost = wfRows.reduce((s, r) => s + r.people_cost_k, 0)
  const wfAvoid = wfRows.reduce((s, r) => s + (r.hc_actual > 0 ? r.delta_fte * (r.people_cost_k / r.hc_actual) : 0), 0)
  const wfActual = wfRows.reduce((s, r) => s + r.hc_actual, 0)
  const wfBudget = wfRows.reduce((s, r) => s + r.hc_budget, 0)
  const wfGap = wfBudget - wfActual
  const aiPctWf = wfCost > 0 ? (groupSpend / wfCost) * 100 : 0
  const hcScale = base.workforce.hc_actual_total > 0 ? wfActual / base.workforce.hc_actual_total : 1
  const workforce = {
    ...base.workforce,
    rows: wfRows,
    workforce_mo_k: Math.round(wfCost), avoided_mo_k: Math.round(wfAvoid), fte_gap: wfGap,
    hc_actual_total: wfActual, hc_budget_total: wfBudget, ai_pct_workforce: +aiPctWf.toFixed(2),
    ai_trend: base.workforce.ai_trend.map((v) => Math.round(v * spendMult)),
    hc_trend: base.workforce.hc_trend.map((v) => Math.round(v * hcScale)),
    stats: [
      { k: "Workforce cost", n: fmtK(wfCost), sub: "fully-loaded people cost, per month (filtered)" },
      { k: "Headcount vs. plan", n: `▼ ${wfGap} FTE`, good: true, sub: `${compactInt(wfActual)} of ${compactInt(wfBudget)} budgeted FTE` },
      { k: "People cost avoided", n: `${fmtK(wfAvoid)}/mo`, good: true, sub: `≈ ${fmtK(wfAvoid * 12)}/yr as AI absorbs volume` },
      { k: "AI spend as % of workforce", n: pct(aiPctWf, 1), sub: `${fmtK(groupSpend)}/mo AI vs ${fmtK(wfCost)}/mo people` },
    ],
  }
  if (kpis[6]) kpis[6] = { ...kpis[6], v: pct(aiPctWf, 1), d: `▲ AI · ▼ ${wfGap} FTE vs plan` }

  return {
    ...base,
    meta: { ...base.meta, group_spend: Math.round(groupSpend), group_budget: Math.round(groupBudget),
      frontier_pct: +frontierPct.toFixed(1), open_pct: +openPct.toFixed(1), variance: +variance.toFixed(1),
      at_risk: atRisk, cc_total: Math.round(ccTotal) },
    kpis, opex, control, realloc, value, workforce,
    providers: { ...providers, tax },
    activeProvider: providerActive ? f.provider : null,
  }
}
