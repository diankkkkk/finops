import React from 'react'
import ReactECharts from 'echarts-for-react'
import { usd, bps } from '../lib/api.js'

// Design-system tokens for charts
const INK = '#111827', MUTED = '#9CA3AF', HAIR = '#E5E7EB', GRID = '#F3F4F6'
const BRAND = '#7C3AED', POS = '#16A34A', NEG = '#DC2626', WARN = '#D97706'
const RGT = { Run: '#9CA3AF', Grow: '#7C3AED', Transform: '#16A34A' }
const FONT = 'Inter, -apple-system, system-ui, sans-serif'

const base = { textStyle: { fontFamily: FONT }, grid: { top: 24, right: 16, bottom: 28, left: 48 },
  tooltip: { backgroundColor: '#fff', borderColor: HAIR, textStyle: { color: INK, fontSize: 12 } } }

const compact = (v) => usd(v, { compact: true })

// ---- Waterfall (bps or $) — additive bridge -------------------------------------------
export function Waterfall({ rows, valueKey = 'bps', labelKey = 'driver', height = 260, unit = 'bps' }) {
  if (!rows?.length) return null
  let cum = 0
  const cats = [], base_ = [], bars = [], colors = []
  rows.forEach((r) => {
    const v = Number(r[valueKey])
    const kind = r.kind
    cats.push(r[labelKey])
    if (kind === 'start' || kind === 'end') {
      base_.push(0); bars.push(v); colors.push('#6B7280'); cum = kind === 'start' ? v : cum
    } else {
      const b = v >= 0 ? cum : cum + v
      base_.push(b); bars.push(Math.abs(v)); colors.push(v >= 0 ? NEG : POS); cum += v
    }
  })
  const fmt = unit === 'bps' ? (x) => `${x.toFixed(1)} bps` : compact
  return (
    <ReactECharts style={{ height }} opts={{ renderer: 'svg' }} option={{
      ...base,
      xAxis: { type: 'category', data: cats, axisLabel: { color: MUTED, fontSize: 9, interval: 0, rotate: 22 }, axisLine: { lineStyle: { color: HAIR } } },
      yAxis: { type: 'value', axisLabel: { color: MUTED, fontSize: 10 }, splitLine: { lineStyle: { color: GRID } } },
      tooltip: { ...base.tooltip, formatter: (p) => { const i = p[1]?.dataIndex ?? 0; return `${cats[i]}<br/><b>${fmt(Number(rows[i][valueKey]))}</b>` } },
      series: [
        { type: 'bar', stack: 't', itemStyle: { color: 'transparent' }, data: base_, silent: true },
        { type: 'bar', stack: 't', data: bars.map((v, i) => ({ value: v, itemStyle: { color: colors[i], borderRadius: [2, 2, 0, 0] } })),
          label: { show: true, position: 'top', color: INK, fontSize: 9, formatter: (p) => fmt(Number(rows[p.dataIndex][valueKey])) } },
      ],
    }} />
  )
}

// ---- 100% stacked area over time (Run/Grow/Transform mix trend) -----------------------
export function StackedShareTrend({ periods, series, height = 260 }) {
  // series: [{name, data:[...]}] ; data aligned to periods
  return (
    <ReactECharts style={{ height }} opts={{ renderer: 'svg' }} option={{
      ...base, grid: { top: 30, right: 16, bottom: 28, left: 44 },
      legend: { top: 0, textStyle: { color: INK, fontSize: 11 }, itemWidth: 10, itemHeight: 10 },
      tooltip: { ...base.tooltip, trigger: 'axis', valueFormatter: (v) => `${Number(v).toFixed(1)}%` },
      xAxis: { type: 'category', data: periods, axisLabel: { color: MUTED, fontSize: 9, interval: Math.ceil(periods.length / 8) }, axisLine: { lineStyle: { color: HAIR } } },
      yAxis: { type: 'value', max: 100, axisLabel: { color: MUTED, fontSize: 10, formatter: '{value}%' }, splitLine: { lineStyle: { color: GRID } } },
      series: series.map((s) => ({ name: s.name, type: 'line', stack: 'total', areaStyle: { opacity: 0.85 },
        lineStyle: { width: 0 }, symbol: 'none', color: RGT[s.name] || BRAND, data: s.data })),
    }} />
  )
}

// ---- AI-value quadrant (bubble scatter) -----------------------------------------------
// x: keep-the-lights-on → revenue-generating; y: opex → capex; bubble size = spend, violet = AI.
// Both inputs are binary, so points would collapse into 4 corners — we grid-lay them within
// each quadrant cell so nothing overlaps, add a center cross + corner labels + a shaded
// "grow the business" quadrant.
export function AiQuadrant({ rows, height = 360 }) {
  if (!rows?.length) return null
  // bucket into the 4 quadrants
  const buckets = { '1,1': [], '1,0': [], '0,1': [], '0,0': [] }
  rows.forEach((r) => {
    const rev = (r.revenue_generating === true || r.revenue_generating === 'true') ? 1 : 0
    const capex = r.capex_opex === 'Capex' ? 1 : 0
    buckets[`${rev},${capex}`].push({
      name: r.initiative, ai: (r.ai_flag === true || r.ai_flag === 'true'),
      spend: Number(r.spend_usd), cls: r.spend_class,
    })
  })
  const maxSpend = Math.max(...rows.map((r) => Number(r.spend_usd)))
  // lay each bucket out in a small grid centered in its quadrant cell (cell spans 0..0.5 / 0.5..1)
  const pts = []
  Object.entries(buckets).forEach(([k, items]) => {
    const [rev, capex] = k.split(',').map(Number)
    const cx = rev ? 0.75 : 0.25, cy = capex ? 0.75 : 0.25
    const n = items.length
    const cols = Math.ceil(Math.sqrt(n))
    items.sort((a, b) => b.spend - a.spend)
    items.forEach((it, i) => {
      const col = i % cols, row = Math.floor(i / cols)
      const rows_ = Math.ceil(n / cols)
      const spanX = 0.34, spanY = 0.34
      const x = cx + (cols > 1 ? (col / (cols - 1) - 0.5) * spanX : 0)
      const y = cy + (rows_ > 1 ? (row / (rows_ - 1) - 0.5) * spanY : 0)
      pts.push({ value: [x, y, it.spend], name: it.name, ai: it.ai, spend: it.spend, cls: it.cls })
    })
  })
  const corner = (x, y, text, color) => ({
    type: 'text', left: x, top: y,
    style: { text, fill: color, fontSize: 10, fontWeight: 600, fontFamily: FONT },
  })
  return (
    <ReactECharts style={{ height }} opts={{ renderer: 'svg' }} option={{
      ...base, grid: { top: 34, right: 130, bottom: 44, left: 44 },
      graphic: [
        corner('58%', '6%', '▲ Grow the business', POS),
        corner('7%', '84%', 'Keep the lights on', MUTED),
      ],
      tooltip: { ...base.tooltip, formatter: (p) => `<b>${p.data.name}</b><br/>${p.data.cls} · ${p.data.ai ? 'AI initiative' : 'non-AI'}<br/><b>${compact(p.data.spend)}</b>/qtr` },
      xAxis: { type: 'value', min: 0, max: 1, name: 'Keep-the-lights-on  →  Revenue-generating', nameLocation: 'middle', nameGap: 26,
        nameTextStyle: { color: MUTED, fontSize: 10 }, axisLabel: { show: false }, splitLine: { show: false }, axisTick: { show: false }, axisLine: { show: false } },
      yAxis: { type: 'value', min: 0, max: 1, name: 'Opex  →  Capex', nameLocation: 'middle', nameGap: 20,
        nameTextStyle: { color: MUTED, fontSize: 10 }, axisLabel: { show: false }, splitLine: { show: false }, axisTick: { show: false }, axisLine: { show: false } },
      series: [{
        type: 'scatter', data: pts, z: 3,
        symbolSize: (val) => 14 + 42 * Math.sqrt(val[2] / maxSpend),
        itemStyle: { color: (p) => p.data.ai ? BRAND : MUTED, opacity: 0.72, borderColor: '#fff', borderWidth: 1.5 },
        labelLayout: { hideOverlap: true, moveOverlap: 'shiftY' },
        label: { show: true, formatter: (p) => p.data.name.replace(/ (platform|systems|& terminals|& storage \(prod\))/i, ''),
          color: INK, fontSize: 8.5, position: 'right', distance: 4 },
        // center cross + shaded grow-the-business quadrant
        markLine: { silent: true, symbol: 'none', lineStyle: { color: HAIR, type: 'solid', width: 1 },
          data: [{ xAxis: 0.5 }, { yAxis: 0.5 }] },
        markArea: { silent: true, itemStyle: { color: POS, opacity: 0.05 },
          data: [[{ coord: [0.5, 0.5] }, { coord: [1, 1] }]] },
      }],
    }} />
  )
}

// ---- Sankey money-flow ----------------------------------------------------------------
export function Sankey({ edges, height = 380 }) {
  if (!edges?.length) return null
  const nodeSet = new Set()
  edges.forEach((e) => { nodeSet.add(e.source); nodeSet.add(e.target) })
  const nodes = [...nodeSet].map((n) => ({ name: n, itemStyle: { color: RGT[n] || (n.length > 14 ? '#C4B5FD' : '#A78BFA') } }))
  const links = edges.map((e) => ({ source: e.source, target: e.target, value: Number(e.spend_usd) }))
  return (
    <ReactECharts style={{ height }} opts={{ renderer: 'svg' }} option={{
      textStyle: { fontFamily: FONT },
      tooltip: { trigger: 'item', backgroundColor: '#fff', borderColor: HAIR, textStyle: { color: INK, fontSize: 12 },
        formatter: (p) => p.dataType === 'edge' ? `${p.data.source} → ${p.data.target}<br/><b>${compact(p.data.value)}</b>` : `<b>${p.name}</b>` },
      series: [{ type: 'sankey', data: nodes, links, emphasis: { focus: 'adjacency' },
        nodeGap: 10, nodeWidth: 12, label: { color: INK, fontSize: 10, fontFamily: FONT },
        lineStyle: { color: 'gradient', opacity: 0.35, curveness: 0.5 },
        levels: [{ depth: 0, itemStyle: { color: BRAND } }] }],
    }} />
  )
}

// ---- Treemap (spend composition) ------------------------------------------------------
export function Treemap({ rows, height = 340 }) {
  if (!rows?.length) return null
  // group by capability -> spend_class children
  const byCap = {}
  rows.forEach((r) => {
    byCap[r.business_capability] = byCap[r.business_capability] || { name: r.business_capability, children: [] }
    byCap[r.business_capability].children.push({ name: r.spend_class, value: Number(r.forecast_usd),
      itemStyle: { color: RGT[r.spend_class] } })
  })
  const data = Object.values(byCap)
  return (
    <ReactECharts style={{ height }} opts={{ renderer: 'svg' }} option={{
      textStyle: { fontFamily: FONT },
      tooltip: { backgroundColor: '#fff', borderColor: HAIR, textStyle: { color: INK, fontSize: 12 }, formatter: (p) => `<b>${p.name}</b><br/>${compact(p.value)}/qtr` },
      series: [{ type: 'treemap', data, roam: false, nodeClick: false, breadcrumb: { show: false },
        label: { color: '#fff', fontSize: 11, fontFamily: FONT },
        upperLabel: { show: true, height: 20, color: INK, fontSize: 11 },
        levels: [{ itemStyle: { borderColor: '#fff', borderWidth: 2, gapWidth: 2 } },
                 { itemStyle: { borderColor: '#fff', borderWidth: 1, gapWidth: 1 } }] }],
    }} />
  )
}

// ---- Continuous history+forecast line with confidence band ----------------------------
export function ForecastBand({ periods, actual, forecast, lower, upper, plan, height = 280, splitAt,
                               unit = 'bps' }) {
  // format a value with the metric's unit ($B / $M / % / bps)
  const fmt = (v) => {
    if (v == null) return '—'
    const n = Number(v)
    if (unit === '$B') return `$${n.toFixed(1)}B`
    if (unit === '$M') return `$${n.toFixed(0)}M`
    if (unit === '%') return `${n.toFixed(1)}%`
    return `${n.toFixed(1)} bps`
  }
  const hasPlan = (plan || []).some((v) => v != null)
  // Custom tooltip: show only the real lines (Actual/Forecast/Plan) + a single "95% CI" range
  // row on forecast months. The lo/ci helper series that draw the shaded band are hidden.
  const tooltipFmt = (params) => {
    const period = params[0]?.axisValue ?? ''
    const byName = Object.fromEntries(params.map((p) => [p.seriesName, p.data]))
    const rows = []
    for (const name of ['Actual', 'Forecast', 'Plan']) {
      const v = byName[name]
      if (v == null) continue
      const color = name === 'Actual' ? INK : name === 'Forecast' ? BRAND : MUTED
      rows.push(`<div style="display:flex;align-items:center;gap:6px;justify-content:space-between;margin-top:2px">
        <span style="display:flex;align-items:center;gap:6px"><span style="width:8px;height:8px;border-radius:2px;background:${color};display:inline-block"></span>${name}</span>
        <b style="margin-left:16px">${fmt(v)}</b></div>`)
    }
    // CI = lo (stacked base) + ci (band height) → reconstruct lo..hi
    const lo = byName['lo'], ci = byName['ci']
    if (lo != null && ci != null) {
      rows.push(`<div style="display:flex;align-items:center;gap:6px;justify-content:space-between;margin-top:2px;color:#9CA3AF">
        <span>95% CI</span><span style="margin-left:16px">${fmt(lo)} – ${fmt(lo + ci)}</span></div>`)
    }
    return `<div style="font-size:11px"><div style="font-weight:600;margin-bottom:2px">${period}</div>${rows.join('')}</div>`
  }
  return (
    <ReactECharts style={{ height }} opts={{ renderer: 'svg' }} option={{
      ...base, grid: { top: 30, right: 16, bottom: 28, left: 48 },
      legend: { top: 0, data: hasPlan ? ['Actual', 'Forecast', 'Plan'] : ['Actual', 'Forecast'], textStyle: { color: INK, fontSize: 11 }, itemWidth: 14 },
      tooltip: { ...base.tooltip, trigger: 'axis', formatter: tooltipFmt },
      xAxis: { type: 'category', data: periods, boundaryGap: false, axisLabel: { color: MUTED, fontSize: 9, interval: Math.ceil(periods.length / 9) }, axisLine: { lineStyle: { color: HAIR } } },
      yAxis: { type: 'value', scale: true, axisLabel: { color: MUTED, fontSize: 10, formatter: (v) => fmt(v) }, splitLine: { lineStyle: { color: GRID } } },
      series: [
        // CI band via stacked area (lower transparent + (upper-lower) shaded)
        { name: 'lo', type: 'line', data: lower, lineStyle: { opacity: 0 }, stack: 'ci', symbol: 'none', silent: true },
        { name: 'ci', type: 'line', data: upper.map((u, i) => u == null ? null : u - lower[i]), lineStyle: { opacity: 0 },
          areaStyle: { color: BRAND, opacity: 0.12 }, stack: 'ci', symbol: 'none', silent: true },
        { name: 'Actual', type: 'line', data: actual, color: INK, symbol: 'none', lineStyle: { width: 2 },
          markLine: splitAt ? { silent: true, symbol: 'none', lineStyle: { color: MUTED, type: 'dashed' },
            data: [{ xAxis: splitAt, label: { formatter: 'today', color: MUTED, fontSize: 9 } }] } : undefined },
        { name: 'Forecast', type: 'line', data: forecast, color: BRAND, symbol: 'none', lineStyle: { width: 2, type: 'dashed' } },
        { name: 'Plan', type: 'line', data: plan, color: MUTED, symbol: 'none', lineStyle: { width: 1.5, type: 'dotted' } },
      ],
    }} />
  )
}
