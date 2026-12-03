import { useState, useMemo, useRef, useEffect, useLayoutEffect } from 'react'
import TradeDetail from './TradeDetail'
import DetailSkeleton from './DetailSkeleton'

const ROW_H = 39          // fixed blotter-row height (px) — keep in sync with CSS
const OVERSCAN = 8        // rows rendered above/below the viewport

export default function BlotterWithDetail({ blotter, loading, filters, onFilterChange, onAskGenie, totalCount, view = 'live', embedded = false }) {
  const [expandedId, setExpandedId] = useState(null)
  const [detailLoading, setDetailLoading] = useState(false)
  const [tradeDetail, setTradeDetail] = useState(null)

  // FREEZE-ON-EXPAND: while a row is expanded, hold the visible row set steady so
  // nothing shifts under the reader (the virtualizer + a tall detail panel make
  // live scroll-anchoring unreliable). New trades still arrive on the `blotter`
  // prop — we just don't inject them until the row collapses or the user clicks the
  // "N new" pill. `viewRows` is what the list renders; while frozen it holds the
  // pinned snapshot; the pill shows how many newer trades are waiting.
  const [viewRows, setViewRows] = useState(blotter)
  // FROZEN is derived from expandedId, NOT a post-paint ref. The ref approach lagged
  // the click by one poll: expand set a ref in an effect that ran AFTER paint, so the
  // next data tick slipped one setViewRows through and shoved the expanded row down
  // ~one row before the freeze took hold. Reading `!!expandedId` at render time makes
  // the freeze effective on the SAME commit as the expand, so nothing ever pushes.
  const frozen = !!expandedId
  useEffect(() => {
    if (!frozen) { setViewRows(blotter); return }
    // FROZEN: hold the row SET + ORDER steady (so nothing pushes the open row around),
    // but still refresh each held row's FIELDS in place from the live prop — so a row
    // whose status changed while expanded (e.g. its break was just remediated →
    // RECONCILED, break_count→0) updates live instead of showing a stale BREAK snapshot.
    // New trades not already shown stay held behind the "N new" pill.
    setViewRows(prev => {
      const live = new Map(blotter.map(t => [t.trade_id, t]))
      let changed = false
      const next = prev.map(row => {
        const fresh = live.get(row.trade_id)
        if (fresh && fresh !== row) { changed = true; return fresh }
        return row
      })
      return changed ? next : prev
    })
  }, [blotter, frozen])
  // trades in the live prop that aren't in the frozen view yet
  const newCount = useMemo(() => {
    if (!frozen) return 0
    const shown = new Set(viewRows.map(t => t.trade_id))
    let n = 0
    for (const t of blotter) if (!shown.has(t.trade_id)) n++
    return n
  }, [blotter, viewRows, frozen])
  const releaseNew = () => setViewRows(blotter)   // pill click: inject held rows
  // Virtualization: only render the rows in view (+overscan). Fixed row height →
  // spacer divs above/below hold the scroll size. Keeps expand/sort snappy even
  // at 1,000 rows without a windowing lib.
  const scrollRef = useRef(null)
  const [scrollTop, setScrollTop] = useState(0)
  const [viewH, setViewH] = useState(600)
  useEffect(() => {
    const el = scrollRef.current
    if (!el) return
    const onScroll = () => setScrollTop(el.scrollTop)
    const ro = new ResizeObserver(() => setViewH(el.clientHeight))
    el.addEventListener('scroll', onScroll, { passive: true })
    ro.observe(el)
    setViewH(el.clientHeight)
    return () => { el.removeEventListener('scroll', onScroll); ro.disconnect() }
  }, [])

  // Glow-in: track which trade_ids are newly present since the last data swap so
  // fresh trades flash in as the clock advances (instead of the list re-rendering
  // wholesale). We skip the very first load (everything would glow). Ids clear
  // after the animation window.
  //
  // STAGGER: a poll can bring a small batch (~8 trades at 10× accel). If they all
  // glowed at the same instant it would still read as a pulse. So we store fresh
  // ids as an ORDERED Map (id → arrival index) and give each row an incremental
  // animation-delay — the batch cascades in over the poll interval, so even a
  // burst looks like individual ticks landing one after another.
  const seenRef = useRef(null)
  const [freshIds, setFreshIds] = useState(() => new Map())
  useEffect(() => {
    // glow rows as they enter the VISIBLE set (viewRows), so held-back rows glow when
    // released, not while frozen behind the pill.
    const ids = new Set(viewRows.map(t => t.trade_id))
    if (seenRef.current === null) { seenRef.current = ids; return }   // first load: no glow
    const added = []
    for (const id of ids) if (!seenRef.current.has(id)) added.push(id)
    seenRef.current = ids
    if (added.length && added.length <= 400) {   // don't glow a full reload
      // newest arrivals cascade top-of-list first; index → delay in the row style
      const m = new Map()
      added.forEach((id, i) => m.set(id, i))
      setFreshIds(m)
      const t = setTimeout(() => setFreshIds(new Map()), 1800)
      return () => clearTimeout(t)
    }
  }, [viewRows])
  // Spread the batch's glow across most of the poll interval (cap the per-row step
  // so a big catch-up batch doesn't stretch too long).
  const STAGGER_STEP_MS = 90
  const STAGGER_MAX_MS = 900

  // Get distinct pods from data
  const distinctPods = useMemo(() => {
    const pods = new Set()
    viewRows.forEach(t => {
      if (t.source_pod) pods.add(t.source_pod)
    })
    return Array.from(pods).sort()
  }, [viewRows])

  // Client-side sort (dropdown). Default: newest first by trade_ts.
  const [sortKey, setSortKey] = useState('trade_ts')
  const [sortDir, setSortDir] = useState('desc')
  const fullySorted = useMemo(() => {
    const arr = [...viewRows]
    const dir = sortDir === 'asc' ? 1 : -1
    arr.sort((a, b) => {
      let av = a[sortKey], bv = b[sortKey]
      if (av == null) av = ''
      if (bv == null) bv = ''
      if (typeof av === 'string' && typeof bv === 'string') return av.localeCompare(bv) * dir
      return (av < bv ? -1 : av > bv ? 1 : 0) * dir
    })
    return arr
  }, [viewRows, sortKey, sortDir])

  // FROZEN order: pin the DISPLAY order captured at expand time. Re-sorting on every
  // field refresh would move the open row when a value it sorts on changes under it
  // (e.g. remediating a break under the "Most breaks" sort drops break_count to 0 and
  // would yank the open row across the list). While frozen we reorder the field-
  // refreshed rows by the trade_id order that was on screen at expand — positions
  // never move, fields stay live.
  const frozenOrderRef = useRef(null)
  useEffect(() => {
    if (frozen && frozenOrderRef.current === null) {
      frozenOrderRef.current = fullySorted.map(t => t.trade_id)
    } else if (!frozen) {
      frozenOrderRef.current = null
    }
  }, [frozen, fullySorted])
  const sorted = useMemo(() => {
    if (!frozen || !frozenOrderRef.current) return fullySorted
    const byId = new Map(viewRows.map(t => [t.trade_id, t]))
    const ordered = []
    for (const id of frozenOrderRef.current) {
      const row = byId.get(id)
      if (row) ordered.push(row)
    }
    return ordered
  }, [frozen, fullySorted, viewRows])

  const handleRowClick = async (tradeId) => {
    if (expandedId === tradeId) { setExpandedId(null); return }
    setExpandedId(tradeId)
    setDetailLoading(true)
    setTradeDetail(null)
    try {
      const res = await fetch(`/data/trade/${tradeId}`)
      if (!res.ok) throw new Error('Failed to load trade detail')
      setTradeDetail(await res.json())
    } catch (err) {
      console.error('Detail load error:', err)
      setTradeDetail(null)
    } finally {
      setDetailLoading(false)
    }
  }

  const statusMeta = (status) => {
    const s = (status || '').toUpperCase()
    if (s === 'RECONCILED' || s === 'PASS') return { cls: 'reconciled', text: 'Reconciled' }
    if (s === 'BREAK') return { cls: 'break', text: 'Break' }
    if (s === 'PENDING' || s === 'IN_FLIGHT') return { cls: 'pending', text: 'Pending' }
    return { cls: 'pending', text: s || 'N/A' }
  }

  const money = (value) => {
    if (value == null) return '—'
    const n = Number(value)
    if (isNaN(n)) return '—'
    const abs = Math.abs(n)
    if (abs >= 1e9) return (n / 1e9).toFixed(2) + 'B'
    if (abs >= 1e6) return (n / 1e6).toFixed(1) + 'M'
    if (abs >= 1e3) return (n / 1e3).toFixed(0) + 'K'
    return n.toFixed(0)
  }

  return (
    <div className="blotter-section">
      <div className="blotter-header">
        <div className="blotter-header-left">
          {!embedded && <span className="blotter-heading">Trade Blotter</span>}
          <div className="blotter-filters">
            <select value={filters.status}
              onChange={(e) => onFilterChange({ ...filters, status: e.target.value })}
              className="filter-input">
              <option value="ALL">All statuses</option>
              <option value="RECONCILED">Reconciled</option>
              <option value="BREAK">Break</option>
              <option value="PENDING">Pending</option>
            </select>
            <select value={filters.assetClass}
              onChange={(e) => onFilterChange({ ...filters, assetClass: e.target.value })}
              className="filter-input">
              <option value="ALL">All assets</option>
              <option value="EQUITY">Equity</option>
              <option value="FIXED_INCOME">Fixed income</option>
              <option value="FX">FX</option>
            </select>
            <select value={filters.pod || 'ALL'}
              onChange={(e) => onFilterChange({ ...filters, pod: e.target.value === 'ALL' ? '' : e.target.value })}
              className="filter-input">
              <option value="ALL">All pods</option>
              {distinctPods.map(pod => (
                <option key={pod} value={pod}>{pod}</option>
              ))}
            </select>
            <input type="text" placeholder="Search trade / ticker…"
              value={filters.search}
              onChange={(e) => onFilterChange({ ...filters, search: e.target.value })}
              className="filter-input" style={{ minWidth: '150px' }} />
            {/* Sort dropdown (client-side over the loaded rows) */}
            <select
              value={`${sortKey}:${sortDir}`}
              onChange={(e) => { const [k, d] = e.target.value.split(':'); setSortKey(k); setSortDir(d) }}
              className="filter-input" title="Sort">
              <option value="trade_ts:desc">Newest first</option>
              <option value="trade_ts:asc">Oldest first</option>
              <option value="notional:desc">Notional ↓ high</option>
              <option value="notional:asc">Notional ↑ low</option>
              <option value="break_count:desc">Most breaks</option>
              <option value="ticker:asc">Ticker A–Z</option>
              <option value="counterparty_id:asc">Counterparty A–Z</option>
              <option value="pod_code:asc">Pod A–Z</option>
            </select>
          </div>
        </div>
        <div className="blotter-count">
          {loading
            ? <>{totalCount ? `${totalCount.toLocaleString()} trades · ` : ''}<span className="blotter-count-loading">loading…</span></>
            : totalCount && totalCount > blotter.length
              ? <>{totalCount.toLocaleString()} trades · showing {blotter.length.toLocaleString()}</>
              : <>{blotter.length.toLocaleString()} trades</>}
        </div>
      </div>

      {/* column header row — same grid template as body rows so columns align */}
      <div className="blotter-colhead">
        <div className="blotter-grid">
          <div></div>
          <div>Trade ID</div>
          <div className="sortable" onClick={() => onFilterChange({ ...filters, podSort: !filters.podSort })}
               style={{ cursor: 'pointer' }}>
            Pod
          </div>
          <div>Side</div>
          <div>Instrument</div>
          <div className="num">Notional</div>
          <div>Ccy</div>
          <div>Cpty</div>
          <div className="ctr">Breaks</div>
          <div>Status</div>
        </div>
      </div>

      {/* wrapper anchors the overlay pill; the pill is a SIBLING of the scroll box
          (not a child) so it floats over the rows without scrolling away and without
          reserving any flow height that would push an expanded row down. */}
      <div className="blotter-table-wrap">
        {newCount > 0 && (
          <button className="blotter-new-pill" onClick={releaseNew}
            title="Show newly arrived trades">
            ↑ {newCount.toLocaleString()} new {newCount === 1 ? 'trade' : 'trades'}
          </button>
        )}
      <div className="blotter-table" ref={scrollRef}>
        {loading ? (
          // Animated skeleton rows (shimmer) while a filter/sort query is in
          // flight — matches the blotter grid so it reads as "rows loading in
          // place," never a blank panel that looks like an empty result.
          <div className="blotter-skeleton" aria-busy="true" aria-label="Loading trades">
            {Array.from({ length: 14 }).map((_, i) => (
              <div className="blotter-row sk-row" key={i}>
                <div className="blotter-grid">
                  <div className="blotter-caret sk-dim">▶</div>
                  <div className="cell"><span className="sk-bar skeleton-shimmer" style={{ width: '82%' }} /></div>
                  <div className="cell"><span className="sk-bar skeleton-shimmer" style={{ width: '60%' }} /></div>
                  <div className="cell"><span className="sk-bar skeleton-shimmer" style={{ width: '40%' }} /></div>
                  <div className="cell"><span className="sk-bar skeleton-shimmer" style={{ width: '55%' }} /></div>
                  <div className="cell num"><span className="sk-bar skeleton-shimmer" style={{ width: '70%' }} /></div>
                  <div className="cell"><span className="sk-bar skeleton-shimmer" style={{ width: '50%' }} /></div>
                  <div className="cell"><span className="sk-bar skeleton-shimmer" style={{ width: '48%' }} /></div>
                  <div className="cell ctr"><span className="sk-bar skeleton-shimmer" style={{ width: '30%' }} /></div>
                  <div><span className="sk-pill skeleton-shimmer" /></div>
                </div>
              </div>
            ))}
          </div>
        ) : sorted.length === 0 ? (
          <div className="intel-empty">No trades match the current filters.</div>
        ) : (() => {
          // windowed slice: rows in view + overscan; spacers hold total height
          const n = sorted.length
          const first = Math.max(0, Math.floor(scrollTop / ROW_H) - OVERSCAN)
          const visCount = Math.ceil(viewH / ROW_H) + OVERSCAN * 2
          const last = Math.min(n, first + visCount)
          const topPad = first * ROW_H
          const botPad = Math.max(0, (n - last) * ROW_H)
          const slice = sorted.slice(first, last)
          return (
            <>
              {topPad > 0 && <div style={{ height: topPad }} />}
              {slice.map((trade) => {
                const st = statusMeta(trade.overall_status)
                const isExpanded = expandedId === trade.trade_id
                const isBreak = st.cls === 'break'
                const bc = trade.break_count || 0
                const freshIdx = freshIds.get(trade.trade_id)
                const isFresh = freshIdx !== undefined
                // each row in the batch waits a little longer → cascade, not pulse
                const glowDelay = isFresh ? Math.min(freshIdx * STAGGER_STEP_MS, STAGGER_MAX_MS) : 0
                return (
                  <div key={trade.trade_id}>
                    <div
                      className={`blotter-row ${isExpanded ? 'expanded' : ''} ${isBreak ? 'is-break' : ''} ${isFresh ? 'is-fresh' : ''}`}
                      style={isFresh ? { animationDelay: `${glowDelay}ms` } : undefined}
                      onClick={() => handleRowClick(trade.trade_id)}>
                      <div className="blotter-grid">
                        <div className="blotter-caret">{isExpanded ? '▼' : '▶'}</div>
                        <div className="cell id" title={trade.trade_id}>{trade.trade_id}</div>
                        <div className="cell dim" title={trade.source_pod}>{trade.pod_code || '—'}</div>
                        <div className={`cell ${trade.side === 'SELL' ? 'side-sell' : 'side-buy'}`}>{trade.side}</div>
                        <div className="cell sym" title={trade.ticker}>{trade.ticker || '—'}</div>
                        <div className="cell num">{money(trade.notional)}</div>
                        <div className="cell dim">{trade.currency}</div>
                        <div className="cell dim">{trade.counterparty_id || '—'}</div>
                        <div className={`cell ctr ${bc > 0 ? 'breaks-n' : 'breaks-0'}`}>{bc || '—'}</div>
                        <div><span className={`status-pill ${st.cls}`}>{st.text}</span></div>
                      </div>
                    </div>

                    {isExpanded && (
                      <div className={`detail-section open ${isBreak ? 'is-break' : ''}`}>
                        {detailLoading ? (
                          <DetailSkeleton />
                        ) : tradeDetail ? (
                          <TradeDetail key={trade.trade_id} detail={tradeDetail} onAskGenie={onAskGenie} view={view} />
                        ) : (
                          <div style={{ color: 'var(--bad)', padding: '8px 2px' }}>Failed to load detail.</div>
                        )}
                      </div>
                    )}
                  </div>
                )
              })}
              {botPad > 0 && <div style={{ height: botPad }} />}
            </>
          )
        })()}
      </div>
      </div>
    </div>
  )
}
