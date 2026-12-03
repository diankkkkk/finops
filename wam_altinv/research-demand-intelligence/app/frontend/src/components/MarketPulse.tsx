import { useEffect, useMemo, useRef, useState } from 'react'
import type { CoveredRow } from '../types'
import { InfoButton } from './InfoButton'
import { Sparkline } from './Sparkline'

interface Props {
  covered: CoveredRow[]
}

type Fmt = 'index' | 'price' | 'pct' | 'level' | 'flow' | 'count'

interface TileSpec {
  key: string
  label: string
  base: number
  vol: number // step size of the random walk
  fmt: Fmt
  /** A net-flow tile can go negative; others mean-revert toward base. */
  signed?: boolean
}

const HISTORY = 32 // sparkline points retained per tile
const TICK_MS = 1200

const SPECS: TileSpec[] = [
  { key: 'spx', label: 'S&P 500', base: 5900, vol: 4.5, fmt: 'index' },
  { key: 'xli', label: 'Industrials / XLI', base: 140, vol: 0.16, fmt: 'price' },
  { key: 'ust10', label: '10Y Treasury', base: 4.3, vol: 0.012, fmt: 'pct' },
  { key: 'vix', label: 'VIX', base: 14, vol: 0.12, fmt: 'level' },
  { key: 'flow', label: 'Net Client Flow', base: 42, vol: 6, fmt: 'flow', signed: true },
  { key: 'rfq', label: 'RFQ Volume', base: 1840, vol: 9, fmt: 'count' },
]

// Synthetic execution prints scrolling under the tiles.
const TICKER_NAMES = [
  'HON', 'EMR', 'ROK', 'MMM', 'GE', 'ETN', 'PH', 'ITW', 'CAT', 'DE',
]

interface TileState {
  value: number
  prevAnchor: number // session open reference for the change %
  series: number[]
}

interface CovTileState {
  index: number
  up: number
  down: number
  series: number[]
}

function prefersReducedMotion(): boolean {
  return typeof window !== 'undefined' &&
    window.matchMedia?.('(prefers-reduced-motion: reduce)').matches
}

export function MarketPulse({ covered }: Props) {
  const reduced = prefersReducedMotion()

  const [tiles, setTiles] = useState<Record<string, TileState>>(() =>
    Object.fromEntries(
      SPECS.map((s) => [
        s.key,
        { value: s.base, prevAnchor: s.base, series: Array(HISTORY).fill(s.base) },
      ]),
    ),
  )

  // Coverage Index — synthetic aggregate of the covered names.
  const coverageBase = useMemo(() => Math.max(1, covered.length) * 100, [covered.length])
  const [cov, setCov] = useState<CovTileState>(() => ({
    index: coverageBase,
    up: 0,
    down: 0,
    series: Array(HISTORY).fill(coverageBase),
  }))

  // Per-name synthetic moves powering both the Coverage Index and the ticker.
  const moves = useRef<Record<string, number>>(
    Object.fromEntries(TICKER_NAMES.map((t) => [t, (Math.random() - 0.5) * 0.6])),
  )
  const prices = useRef<Record<string, number>>(
    Object.fromEntries([
      ['HON', 142.18], ['EMR', 98.2], ['ROK', 268.4], ['MMM', 102.6], ['GE', 168.3],
      ['ETN', 312.7], ['PH', 615.2], ['ITW', 251.1], ['CAT', 348.9], ['DE', 402.5],
    ]),
  )
  const [ticker, setTicker] = useState<{ sym: string; px: number; chg: number }[]>([])

  useEffect(() => {
    setCov((c) => ({ ...c, index: coverageBase, series: Array(HISTORY).fill(coverageBase) }))
  }, [coverageBase])

  useEffect(() => {
    if (reduced) {
      // Freeze: still seed one ticker render so the band reads correctly.
      setTicker(
        TICKER_NAMES.map((sym) => ({ sym, px: prices.current[sym], chg: moves.current[sym] })),
      )
      return
    }

    const id = window.setInterval(() => {
      // 1) KPI tiles — bounded random walk with light mean reversion.
      setTiles((prev) => {
        const next: Record<string, TileState> = {}
        for (const s of SPECS) {
          const t = prev[s.key]
          const drift = (Math.random() - 0.5) * 2 * s.vol
          const revert = s.signed ? 0 : (s.base - t.value) * 0.02
          let v = t.value + drift + revert
          if (s.fmt === 'count') v = Math.max(t.value, t.value + Math.abs(drift) * 0.5) // monotonic up-ish
          if (s.key === 'vix') v = Math.max(8, v)
          if (s.key === 'ust10') v = Math.max(2, v)
          const series = [...t.series.slice(1), v]
          next[s.key] = { value: v, prevAnchor: t.prevAnchor, series }
        }
        return next
      })

      // 2) Per-name moves -> Coverage Index + ticker.
      let up = 0
      let down = 0
      const prints: { sym: string; px: number; chg: number }[] = []
      for (const sym of TICKER_NAMES) {
        const step = (Math.random() - 0.5) * 0.18
        const m = Math.max(-3.5, Math.min(3.5, moves.current[sym] + step))
        moves.current[sym] = m
        prices.current[sym] = Math.max(1, prices.current[sym] * (1 + step / 100))
        if (m >= 0) up += 1
        else down += 1
        prints.push({ sym, px: prices.current[sym], chg: m })
      }
      setTicker(prints)
      setCov((c) => {
        const avg = prints.reduce((a, p) => a + p.chg, 0) / prints.length
        const index = Math.max(1, c.index * (1 + avg / 600))
        return { index, up, down, series: [...c.series.slice(1), index] }
      })
    }, TICK_MS)

    return () => window.clearInterval(id)
  }, [reduced])

  return (
    <section className="pulse">
      <div className="pulse-head">
        <span className="pulse-eyebrow">Market pulse</span>
        <span className="pulse-live">
          <span className="pulse-live-dot" /> Live
        </span>
        <InfoButton feature="streaming" />
      </div>

      <div className="pulse-grid">
        {SPECS.map((s) => {
          const t = tiles[s.key]
          const chgPct = ((t.value - t.prevAnchor) / (t.prevAnchor || 1)) * 100
          const up = s.signed ? t.value >= 0 : chgPct >= 0
          return (
            <div className="pulse-tile" key={s.key}>
              <div className="pulse-tile-top">
                <span className="pulse-label">{s.label}</span>
                <Sparkline data={t.series} color={up ? '#4fd18b' : '#ff5d73'} />
              </div>
              <div className="pulse-tile-bottom">
                <span className="pulse-value">{formatValue(t.value, s.fmt)}</span>
                <span className={`pulse-change ${up ? 'up' : 'down'}`}>
                  {up ? '▲' : '▼'} {formatChange(s, t.value, chgPct)}
                </span>
              </div>
            </div>
          )
        })}

        {/* Coverage Index — synthetic aggregate of the covered universe. */}
        <div className="pulse-tile">
          <div className="pulse-tile-top">
            <span className="pulse-label">Coverage Index</span>
            <Sparkline data={cov.series} color={cov.up >= cov.down ? '#4fd18b' : '#ff5d73'} />
          </div>
          <div className="pulse-tile-bottom">
            <span className="pulse-value">{cov.index.toFixed(0)}</span>
            <span className="pulse-change neutral">
              <span className="cov-up">{cov.up} up</span> · <span className="cov-down">{cov.down} down</span>
            </span>
          </div>
        </div>
      </div>

      <div className="ticker" aria-hidden={reduced}>
        <div className={`ticker-track ${reduced ? 'frozen' : ''}`}>
          {[...ticker, ...ticker].map((p, i) => (
            <span className="ticker-item" key={i}>
              <b>{p.sym}</b> {p.px.toFixed(2)}{' '}
              <span className={p.chg >= 0 ? 'up' : 'down'}>
                {p.chg >= 0 ? '▲' : '▼'}{Math.abs(p.chg).toFixed(1)}%
              </span>
              <span className="ticker-sep">·</span>
            </span>
          ))}
        </div>
      </div>
    </section>
  )
}

function formatValue(v: number, fmt: Fmt): string {
  switch (fmt) {
    case 'index':
      return v.toLocaleString('en-US', { maximumFractionDigits: 0 })
    case 'price':
      return v.toFixed(2)
    case 'pct':
      return `${v.toFixed(2)}%`
    case 'level':
      return v.toFixed(2)
    case 'flow':
      return `${v >= 0 ? '+' : '−'}$${Math.abs(v).toFixed(1)}mm`
    case 'count':
      return v.toLocaleString('en-US', { maximumFractionDigits: 0 })
  }
}

function formatChange(s: TileSpec, v: number, chgPct: number): string {
  if (s.fmt === 'count') return `${Math.round(v - s.base)} today`
  if (s.signed) return `${chgPct >= 0 ? '' : ''}today`
  if (s.fmt === 'pct') return `${Math.abs(v - s.base).toFixed(2)}pts`
  return `${Math.abs(chgPct).toFixed(2)}%`
}
