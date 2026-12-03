import { useState, useEffect, useRef, useCallback } from 'react'
import TradeDetail from './TradeDetail'
import DetailSkeleton from './DetailSkeleton'

/**
 * Trade Map — every trade is a color-coded square on a Canvas 2D map:
 *   blue  = RECONCILED (settled)   slate = PENDING (in flight)   red = BREAK
 *
 * "Group by" doesn't filter — it re-lays-out. Squares fly from their current spot
 * into free-floating clusters: one compact block of squares per group, arranged
 * across open canvas space with a floating text label above each (NO bordered
 * boxes — the clusters just breathe in the space). "None" flies them back into one
 * big packed grid. Square SIZE never changes on group — only their positions do, so
 * it reads as "the same dots, rearranged." A status filter dims the excluded squares
 * in place (no reflow). Canvas (not SVG/DOM) so 30k+ squares animate at 60fps.
 *
 * MOTION MODEL — force-style, not pure tween. Each square is weakly ATTRACTED to
 * its grid/treemap target (so the overall layout still forms), but a SEPARATION
 * force keeps squares from overlapping: any two that would sit on top of each other
 * push apart, so incoming/reconciling squares have to WIGGLE past their neighbors,
 * nudging them aside, instead of sliding over them. Separation is resolved against a
 * spatial hash (grid buckets) so it stays O(n), not O(n²) — feasible at 30k. The
 * collision pass only runs while the map is unsettled (a layout change arms a
 * `settle` countdown; a parked EOD map costs nothing), keeping it at 60fps.
 */

// Canvas can't use CSS vars directly, so resolve theme colors off the document at
// paint time (and on theme change). Keys map to the same tokens the CSS uses, so
// the map follows Light/Dark exactly like the rest of the app.
const STATUS = {
  // `token` = color for TEXT uses (hover trade-id) — must stay legible on the dark
  // tooltip, so settled uses the accent there. `swatch` = the legend/canvas fill,
  // which for settled is the near-black square color. Falls back to token.
  RECONCILED: { key: 'RECONCILED', label: 'Settled',   token: '--accent',  swatch: '--canvas-settled', color: '#6db3f2' },
  PENDING:    { key: 'PENDING',    label: 'In flight', token: '--pending', color: '#7f8ea3' },
  BREAK:      { key: 'BREAK',      label: 'Break',     token: '--bad',     color: '#ff5d6c' },
}
const statusOf = (st) => STATUS[st] || STATUS.PENDING

// Read the current theme's canvas colors from CSS custom properties. Called at
// mount and whenever the theme flips, so canvas fills track Light/Dark.
function readCanvasColors() {
  const cs = getComputedStyle(document.documentElement)
  const g = (v, fb) => (cs.getPropertyValue(v).trim() || fb)
  return {
    RECONCILED: g('--canvas-settled', '#0c1420'),   // settled squares (near-black in dark)
    PENDING:    g('--pending', '#7f8ea3'),
    BREAK:      g('--bad', '#ff5d6c'),
    tipBg:      g('--canvas-tip-bg', 'rgba(10,16,26,1)'),
    tipTxt:     g('--canvas-tip-txt', 'rgba(190,210,235,.95)'),
  }
}

const GROUPS = [
  { key: 'none', label: 'None (all trades)' },
  { key: 'st',   label: 'Status' },
  { key: 'pod',  label: 'Pod' },
  { key: 'cp',   label: 'Executing broker' },
  { key: 'clr',  label: 'Clearing broker' },
  { key: 'ccy',  label: 'Currency' },
  { key: 'ac',   label: 'Asset class' },
]
const GROUP_LABEL = { st: 'Status', pod: 'Pod', cp: 'Executing broker', clr: 'Clearing broker', ccy: 'Currency', ac: 'Asset class' }

// Largest square side `s` that packs `n` squares into a w×h box (fills the box).
// floor(w/s)*floor(h/s) is monotonically decreasing in s, so binary-search the
// biggest s whose capacity still covers n. This makes the squares as LARGE as
// possible while every trade still fits — no wasted space at the bottom.
function fitCell(w, h, n) {
  if (n <= 0 || w <= 0 || h <= 0) return Math.max(2, Math.min(w, h))
  let lo = 1, hi = Math.max(2, Math.min(w, h))
  for (let i = 0; i < 44; i++) {
    const m = (lo + hi) / 2
    if (Math.floor(w / m) * Math.floor(h / m) >= n) lo = m
    else hi = m
  }
  return lo
}

// Squarified treemap (Bruls et al.) → one near-square rect per group, sized in
// proportion to its trade count, tiling the WHOLE box. We DON'T draw these rects
// (the user asked for no bordered sub-boxes) — they're just the packing REGIONS
// into which each cluster's squares are grid-packed. Because the rects tile the
// full area and each holds ~its own count of squares, the canvas fills evenly no
// matter how unequal the groups are (status: 2-3 lopsided groups, pod: 56 even).
function squarify(items, x, y, w, h) {
  const out = []
  const total = items.reduce((s, it) => s + it.value, 0) || 1
  const scaled = items.map(it => ({ ...it, _a: (it.value / total) * (w * h) }))
  let rx = x, ry = y, rw = w, rh = h
  const worst = (row, len) => {
    const s = row.reduce((a, r) => a + r._a, 0)
    const mx = Math.max(...row.map(r => r._a)), mn = Math.min(...row.map(r => r._a))
    return Math.max((len * len * mx) / (s * s), (s * s) / (len * len * mn))
  }
  const layoutRow = (row) => {
    const horizontal = rw >= rh
    const s = row.reduce((a, r) => a + r._a, 0)
    if (horizontal) {
      const rowW = s / rh
      let cy = ry
      for (const r of row) { const ch = r._a / rowW; out.push({ ...r, x: rx, y: cy, w: rowW, h: ch }); cy += ch }
      rx += rowW; rw -= rowW
    } else {
      const rowH = s / rw
      let cx = rx
      for (const r of row) { const cw = r._a / rowH; out.push({ ...r, x: cx, y: ry, w: cw, h: rowH }); cx += cw }
      ry += rowH; rh -= rowH
    }
  }
  let i = 0, row = []
  while (i < scaled.length) {
    const len = Math.min(rw, rh)
    if (row.length === 0) { row.push(scaled[i++]); continue }
    if (worst([...row, scaled[i]], len) <= worst(row, len)) row.push(scaled[i++])
    else { layoutRow(row); row = [] }
  }
  if (row.length) layoutRow(row)
  return out
}

// Within-group sort: orders the squares INSIDE each cluster (and the whole grid
// when ungrouped). Row-major packing means the sort key reads top-left → bottom-
// right, so e.g. "Breaks first" pulls every red square to the top of its block.
const STATUS_RANK = { BREAK: 0, PENDING: 1, RECONCILED: 2 }
const SORTS = {
  none: { label: 'Default (arrival)', cmp: null },
  status: { label: 'Breaks first', cmp: (a, b) => (STATUS_RANK[a.st] ?? 3) - (STATUS_RANK[b.st] ?? 3) },
  nt_desc: { label: 'Notional ↓ high', cmp: (a, b) => (b.nt || 0) - (a.nt || 0) },
  nt_asc: { label: 'Notional ↑ low', cmp: (a, b) => (a.nt || 0) - (b.nt || 0) },
  tk: { label: 'Ticker A–Z', cmp: (a, b) => String(a.tk || '').localeCompare(String(b.tk || '')) },
  cp: { label: 'Counterparty A–Z', cmp: (a, b) => String(a.cp || '').localeCompare(String(b.cp || '')) },
}

export default function TradeMap({ loading: extLoading, resync = 0, view = 'live', theme = 'dark', onAskGenie }) {
  const [trades, setTrades] = useState(null)
  const [fetching, setFetching] = useState(true)
  const [groupBy, setGroupBy] = useState('none')
  const [sortBy, setSortBy] = useState('none')            // within-group ordering
  const [statusFilter, setStatusFilter] = useState('ALL')  // ALL | RECONCILED | PENDING | BREAK
  const [hover, setHover] = useState(null)
  // Click-a-square → the same trade-detail bundle as the blotter, shown as a
  // dismissible overlay over the map (X to return to the map).
  const [detail, setDetail] = useState(null)          // fetched bundle
  const [detailId, setDetailId] = useState(null)      // trade id being shown
  const [detailLoading, setDetailLoading] = useState(false)

  const canvasRef = useRef(null)
  const wrapRef = useRef(null)
  const spritesRef = useRef([])       // per-trade animated state {x,y,tx,ty,size,...}
  const groupRectsRef = useRef([])    // {label, x, y, w, h} for group headers
  const rafRef = useRef(null)
  const dprRef = useRef(1)
  const gridRef = useRef(new Map())   // reused spatial hash for collision separation
  const settleRef = useRef(0)         // frames of collision to run after a layout change
  // Theme-resolved canvas colors; refreshed on mount + whenever `theme` flips.
  const colorsRef = useRef(readCanvasColors())
  useEffect(() => { colorsRef.current = readCanvasColors() }, [theme])

  // Fetch the whole-book map. In streaming/EOD the server returns everything that
  // has reconciled so far (no as_of slice), so we refetch on `resync` — a slow 15s
  // key from the parent — to stay current WITHOUT re-fetching + re-animating every
  // fast tick (that per-second churn was the "flash"). Also refetch when the
  // Live/EOD view switches (the global interceptor appends ?view=).
  useEffect(() => {
    let alive = true
    fetch('/data/trade-map')
      .then(r => r.ok ? r.json() : Promise.reject(new Error('trade-map')))
      .then(d => { if (alive) setTrades(Array.isArray(d) ? d : []) })
      .catch(err => console.error('Trade map fetch error:', err))
      .finally(() => { if (alive) setFetching(false) })
    return () => { alive = false }
  }, [resync, view])

  // (re)compute target layout whenever data / grouping / size changes
  const relayout = useCallback(() => {
    const canvas = canvasRef.current, wrap = wrapRef.current
    if (!canvas || !wrap || !trades) return
    const W = wrap.clientWidth, H = wrap.clientHeight
    if (W === 0 || H === 0) return

    // Reconcile sprites against the current trade set, keyed by id. Existing
    // sprites KEEP their position (so a clock tick that adds trades doesn't reset
    // the whole map) — new arrivals start scattered and fly into place, removed
    // ones drop out. On first data everything scatters in.
    if (spritesRef.current.length !== trades.length ||
        spritesRef.current.some((sp, i) => sp.t !== trades[i])) {
      const byId = new Map(spritesRef.current.map(sp => [sp.t.id, sp]))
      spritesRef.current = trades.map((t) => {
        const existing = byId.get(t.id)
        if (existing) { existing.t = t; return existing }   // keep position; refresh status
        return { t, x: Math.random() * W, y: Math.random() * H, tx: 0, ty: 0, size: 6 }
      })
    }
    const sprites = spritesRef.current

    const PAD = 2
    const groupRects = []

    // Pack `items` (sprite refs) into the w×h box at (x,y) with the LARGEST cell
    // that still fits them all, centering the block so it fills the box. Returns
    // the chosen cell + block geometry (for label placement).
    const packBox = (items, x, y, w, h, cell) => {
      const cols = Math.max(1, Math.floor(w / cell))
      const rows = Math.ceil(items.length / cols)
      const blockW = Math.min(items.length, cols) * cell
      const blockH = rows * cell
      const ox = x + Math.max(0, (w - blockW) / 2)   // center horizontally
      const oy = y + Math.max(0, (h - blockH) / 2)   // center vertically
      items.forEach((sp, idx) => {
        const c = idx % cols, r = Math.floor(idx / cols)
        sp.tx = ox + c * cell + PAD / 2
        sp.ty = oy + r * cell + PAD / 2
        sp.size = cell - PAD
      })
      return { ox, oy, blockW, blockH }
    }

    // within-group sort comparator (operates on the trade object sp.t)
    const scmp = SORTS[sortBy]?.cmp
    const sortSprites = (arr) => { if (scmp) arr.sort((a, b) => scmp(a.t, b.t)) }

    if (groupBy === 'none') {
      // ONE grid filling the whole box: biggest square that fits all N. Row-major
      // packing means the sort reads top-left → bottom-right.
      const ordered = scmp ? [...sprites] : sprites
      sortSprites(ordered)
      const cell = fitCell(W, H, ordered.length)
      packBox(ordered, 0, 0, W, H, cell)
    } else {
      // Free-floating clusters that FILL the box regardless of how unequal the
      // groups are. A squarified treemap gives each group a region sized to its
      // share (regions tile the whole canvas); we don't draw the region borders —
      // we grid-pack each cluster's squares into its region and float a label
      // above it. Because a region's area ∝ its count, every region packs to about
      // the SAME cell size, so squares stay ~uniform and the canvas fills evenly.
      const groups = new Map()
      for (const sp of sprites) {
        const k = sp.t[groupBy] ?? '—'
        if (!groups.has(k)) groups.set(k, [])
        groups.get(k).push(sp)
      }
      const items = [...groups.entries()]
        .map(([k, arr]) => ({ key: k, arr, value: arr.length }))
        .sort((a, b) => b.value - a.value)
      items.forEach(it => sortSprites(it.arr))   // order squares WITHIN each cluster

      const LABEL = 16
      const GAP = 14                              // gutter between clusters
      const regions = squarify(items, 0, 0, W, H)
      for (const rg of regions) {
        const cw = Math.max(4, rg.w - GAP)
        const ch = Math.max(4, rg.h - GAP - LABEL)
        const cell = Math.max(2, fitCell(cw, ch, rg.arr.length))
        const bx = rg.x + GAP / 2
        const by = rg.y + GAP / 2 + LABEL
        const { ox, oy, blockW } = packBox(rg.arr, bx, by, cw, ch, cell)
        // floating label above the block (no box)
        groupRects.push({ label: `${rg.key}`, count: rg.arr.length, x: ox, y: oy - 5, w: blockW })
      }
    }
    groupRectsRef.current = groupRects
    // arm the collision/separation pass for a window after any re-layout, so
    // squares settle into non-overlapping positions then go quiet (a static EOD
    // map costs nothing). ~150 frames ≈ 2.5s of settling at 60fps.
    settleRef.current = 150
  }, [trades, groupBy, sortBy])

  // animation loop: tween sprite x,y → tx,ty; draw every frame
  useEffect(() => {
    const canvas = canvasRef.current, wrap = wrapRef.current
    if (!canvas || !wrap || !trades) return
    const ctx = canvas.getContext('2d')

    const resize = () => {
      const dpr = window.devicePixelRatio || 1
      dprRef.current = dpr
      canvas.width = wrap.clientWidth * dpr
      canvas.height = wrap.clientHeight * dpr
      canvas.style.width = wrap.clientWidth + 'px'
      canvas.style.height = wrap.clientHeight + 'px'
      relayout()
    }
    resize()
    const ro = new ResizeObserver(resize)
    ro.observe(wrap)

    const draw = () => {
      const dpr = dprRef.current
      const W = wrap.clientWidth, H = wrap.clientHeight
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0)
      ctx.clearRect(0, 0, W, H)

      // MOTION: weak attraction to the target + separation (collision) so squares
      // can't stack — they wiggle past each other into place. Attraction alone is
      // the old lerp; separation is the force-style behavior the map now has.
      const sprites = spritesRef.current
      const filterActive = statusFilter !== 'ALL'

      // 1) attract each square toward its layout target (gentle spring). Track
      // how settled the field is: `moving` = anything still gliding; `nearCount`
      // = squares within a few px of target. Label opacity is driven by the
      // FRACTION settled, so titles fade in as the clusters take shape rather than
      // waiting for the last straggler to land.
      const ATTRACT = 0.055
      let moving = false, nearCount = 0
      const NEAR = 6   // px: "close enough to read the cluster it belongs to"
      for (const sp of sprites) {
        sp.x += (sp.tx - sp.x) * ATTRACT
        sp.y += (sp.ty - sp.y) * ATTRACT
        const dxr = Math.abs(sp.tx - sp.x), dyr = Math.abs(sp.ty - sp.y)
        if (dxr > 0.3 || dyr > 0.3) moving = true
        if (dxr < NEAR && dyr < NEAR) nearCount++
      }
      const settledFrac = sprites.length ? nearCount / sprites.length : 1

      // 2) separation: while unsettled, push apart any pair of squares that overlap.
      // Resolved via a spatial hash (bucket = one cell edge) so each square only
      // tests its 3×3 neighbourhood → O(n), not O(n²). Runs for a countdown window
      // after any re-layout (settleRef), plus a couple frames whenever squares are
      // still gliding, then stops so a parked map is free.
      if (settleRef.current > 0 || moving) {
        if (settleRef.current > 0) settleRef.current--
        const cell = Math.max(3, (sprites[0]?.size || 6) + 2)   // bucket ≈ square pitch
        const grid = gridRef.current
        grid.clear()
        const keyOf = (cx, cy) => cx * 100000 + cy
        for (const sp of sprites) {
          const cx = Math.floor(sp.x / cell), cy = Math.floor(sp.y / cell)
          const k = keyOf(cx, cy)
          let b = grid.get(k)
          if (!b) { b = []; grid.set(k, b) }
          b.push(sp)
        }
        // check each sprite against its own + neighbouring buckets; on overlap,
        // push both apart RADIALLY (along the center-to-center line), like d3's
        // collide force. Radial (not axis-aligned) is the fix for the horizontal-
        // streak bug: axis separation almost always chose the X axis for same-row
        // neighbours (their dy≈0), so squares smeared sideways and rows merged.
        // Isotropic push has no such bias and relaxes cleanly back to the grid.
        // `mind` uses the square PITCH (edge + tiny gap) as the min center spacing.
        for (const sp of sprites) {
          const sz = Math.max(2, sp.size)
          const cx = Math.floor(sp.x / cell), cy = Math.floor(sp.y / cell)
          const scx = sp.x + sz / 2, scy = sp.y + sz / 2
          for (let gx = cx - 1; gx <= cx + 1; gx++) {
            for (let gy = cy - 1; gy <= cy + 1; gy++) {
              const b = grid.get(keyOf(gx, gy))
              if (!b) continue
              for (const o of b) {
                if (o === sp) continue
                const osz = Math.max(2, o.size)
                const mind = (sz + osz) / 2            // min center-to-center distance
                let dx = scx - (o.x + osz / 2)
                let dy = scy - (o.y + osz / 2)
                let d2 = dx * dx + dy * dy
                if (d2 >= mind * mind) continue        // not overlapping
                let d = Math.sqrt(d2)
                if (d < 1e-4) {                        // exactly coincident → nudge deterministically
                  const j = ((sp.t.id ? sp.t.id.length : 1) % 7) - 3
                  dx = (j || 1) * 0.5; dy = 0.5; d = Math.hypot(dx, dy)
                }
                // move each square half the penetration along the unit normal.
                // 0.5 gain keeps it stable (both squares share the correction).
                const pen = (mind - d) * 0.5
                const nx = dx / d, ny = dy / d
                sp.x += nx * pen; sp.y += ny * pen
                o.x -= nx * pen;  o.y -= ny * pen
              }
            }
          }
        }
      }

      // 3) draw
      const COL = colorsRef.current
      for (const sp of sprites) {
        const s = statusOf(sp.t.st)
        const dim = filterActive && sp.t.st !== statusFilter
        ctx.globalAlpha = dim ? 0.08 : 0.92
        ctx.fillStyle = COL[s.key] || s.color
        const sz = Math.max(2, sp.size)
        ctx.fillRect(sp.x, sp.y, sz, sz)
      }
      ctx.globalAlpha = 1

      // Floating cluster labels (no boxes) — fade in PROGRESSIVELY as the clusters
      // take shape: start appearing once ~55% of squares are near their target,
      // full opacity by ~85%. This shows the titles well before the squares fully
      // come to rest (they used to wait for a dead-still field), while still not
      // hanging in empty space at the very start of a migration.
      const grects = groupRectsRef.current
      const labelAlpha = Math.max(0, Math.min(1, (settledFrac - 0.55) / 0.30))
      if (grects.length && labelAlpha > 0.02) {
        ctx.font = '600 11px "DM Mono", ui-monospace, monospace'
        ctx.textBaseline = 'alphabetic'
        for (const g of grects) {
          const lbl = `${g.label}  ·  ${g.count.toLocaleString()}`
          const tw = ctx.measureText(lbl).width
          const lx = g.x + (g.w - tw) / 2      // center label over its block
          const ly = g.y
          // subtle plate for legibility over squares (theme-aware)
          ctx.globalAlpha = labelAlpha * 0.55
          ctx.fillStyle = COL.tipBg
          ctx.fillRect(lx - 5, ly - 11, tw + 10, 15)
          ctx.globalAlpha = labelAlpha
          ctx.fillStyle = COL.tipTxt
          ctx.fillText(lbl, lx, ly)
        }
        ctx.globalAlpha = 1
      }
      rafRef.current = requestAnimationFrame(draw)
    }
    rafRef.current = requestAnimationFrame(draw)
    return () => { cancelAnimationFrame(rafRef.current); ro.disconnect() }
  }, [trades, statusFilter, relayout])

  // re-target on group OR sort change (both feed the tween targets)
  useEffect(() => { relayout() }, [groupBy, sortBy, relayout])

  // shared hit-test: which trade is under (mx,my) in canvas coords, if any.
  // Squares are tiny (a few px), so an exact-containment test is a fiddly target.
  // We first try containment with a small PAD around each square, and if nothing
  // contains the cursor, snap to the NEAREST square center within a forgiving
  // radius — so hovering just off a square still picks the intended (closest) one.
  const HIT_PAD = 3          // px of slack added around each square's bounds
  const SNAP_RADIUS = 10     // px: how far off a square the cursor can be and still snap
  const hitTest = (mx, my) => {
    const sprites = spritesRef.current
    // When a status filter is active, only the HIGHLIGHTED (matching) squares are
    // interactive — the dimmed ones are visually backgrounded, so hover/click must
    // ignore them entirely (otherwise you'd pick a faint square you can't even see).
    const active = statusFilter !== 'ALL'
    let best = null, bestD2 = SNAP_RADIUS * SNAP_RADIUS
    for (let i = sprites.length - 1; i >= 0; i--) {
      const sp = sprites[i], sz = Math.max(2, sp.size)
      if (active && sp.t.st !== statusFilter) continue   // skip dimmed squares
      // padded containment → immediate hit (topmost wins, matching draw order)
      if (mx >= sp.x - HIT_PAD && mx <= sp.x + sz + HIT_PAD &&
          my >= sp.y - HIT_PAD && my <= sp.y + sz + HIT_PAD) return sp.t
      // else track nearest center for the snap fallback
      const cx = sp.x + sz / 2, cy = sp.y + sz / 2
      const d2 = (mx - cx) * (mx - cx) + (my - cy) * (my - cy)
      if (d2 < bestD2) { bestD2 = d2; best = sp.t }
    }
    return best
  }

  // hover: hit-test against sprite target positions (cheap enough at these counts).
  // Inert while the detail popup is open — the popup covers the map, so we must
  // NOT hit-test squares hidden underneath it.
  const onMove = (e) => {
    if (detailId) return
    const canvas = canvasRef.current
    if (!canvas) return
    const r = canvas.getBoundingClientRect()
    const found = hitTest(e.clientX - r.left, e.clientY - r.top)
    setHover(found ? { t: found, x: e.clientX - r.left, y: e.clientY - r.top } : null)
  }

  // click a square → fetch the full trade bundle and open the detail overlay
  const openTrade = async (tradeId) => {
    setDetailId(tradeId)
    setDetail(null)
    setDetailLoading(true)
    setHover(null)
    try {
      const res = await fetch(`/data/trade/${tradeId}`)
      if (!res.ok) throw new Error('trade detail')
      setDetail(await res.json())
    } catch (err) {
      console.error('Trade detail load error:', err)
      setDetail(null)
    } finally {
      setDetailLoading(false)
    }
  }
  const onClick = (e) => {
    if (detailId) return   // popup open → ignore map clicks (it covers the squares)
    const canvas = canvasRef.current
    if (!canvas) return
    const r = canvas.getBoundingClientRect()
    const found = hitTest(e.clientX - r.left, e.clientY - r.top)
    if (found) openTrade(found.id)
  }
  const closeDetail = () => { setDetailId(null); setDetail(null); setDetailLoading(false) }

  // Loading state depends ONLY on the map's OWN fetch (/data/trade-map), never
  // the parent's EOD book-panel `loading` flag — that flag only clears inside the
  // EOD fetch effect, so keying off it left the overlay stuck when the map opened
  // before EOD had loaded. Clear as soon as our own trades arrive.
  const isLoading = fetching && !trades
  const counts = trades ? trades.reduce((a, t) => { a[t.st] = (a[t.st] || 0) + 1; return a }, {}) : {}
  const total = trades ? trades.length : 0

  return (
    <div className="tradmap glass">
      <div className="tradmap-bar">
        <div className="tradmap-controls">
          <label className="tradmap-ctl">
            <span>Group by</span>
            <select value={groupBy} onChange={(e) => setGroupBy(e.target.value)} className="filter-input">
              {GROUPS.map(g => <option key={g.key} value={g.key}>{g.label}</option>)}
            </select>
          </label>
          <label className="tradmap-ctl">
            <span>Sort {groupBy === 'none' ? '' : 'within group'}</span>
            <select value={sortBy} onChange={(e) => setSortBy(e.target.value)} className="filter-input">
              {Object.entries(SORTS).map(([k, s]) => <option key={k} value={k}>{s.label}</option>)}
            </select>
          </label>
          {/* status legend doubles as a filter */}
          <div className="tradmap-legend">
            <button className={`tm-leg ${statusFilter === 'ALL' ? 'on' : ''}`} onClick={() => setStatusFilter('ALL')}>
              All <b>{total.toLocaleString()}</b>
            </button>
            {['RECONCILED', 'PENDING', 'BREAK'].map(k => (
              <button key={k} className={`tm-leg ${statusFilter === k ? 'on' : ''}`}
                onClick={() => setStatusFilter(statusFilter === k ? 'ALL' : k)}>
                <span className="tm-sw" style={{ background: `var(${STATUS[k].swatch || STATUS[k].token})` }} />
                {STATUS[k].label} <b>{(counts[k] || 0).toLocaleString()}</b>
              </button>
            ))}
          </div>
        </div>
      </div>

      <div className="tradmap-canvas-wrap" ref={wrapRef}
           onMouseMove={onMove} onMouseLeave={() => setHover(null)}
           onClick={onClick}
           style={{ cursor: hover ? 'pointer' : 'default' }}>
        {isLoading && <div className="tradmap-loading">Loading trade map…</div>}
        <canvas ref={canvasRef} />
        {hover && !detailId && (
          <div className="tradmap-tip" style={{
            left: Math.min(hover.x + 12, (wrapRef.current?.clientWidth || 600) - 200),
            top: Math.max(hover.y - 8, 0),
          }}>
            <div className="tradmap-tip-head">
              <span style={{ color: `var(${statusOf(hover.t.st).token})`, fontWeight: 700 }}>{hover.t.id}</span>
              <span className="tradmap-tip-st">{statusOf(hover.t.st).label}</span>
            </div>
            <div className="tradmap-tip-row">{hover.t.sd} {hover.t.tk} · {hover.t.ccy}</div>
            <div className="tradmap-tip-row">Pod {hover.t.pod} · {hover.t.cp} · {hover.t.ac}</div>
            {hover.t.clr && <div className="tradmap-tip-row">Clears via {hover.t.clr}</div>}
            <div className="tradmap-tip-cta">Click for full reconciliation detail</div>
          </div>
        )}

        {/* Trade-detail overlay — the same pane the blotter shows, floated over
            the map, dismissible with the X. Stop mouse events from bubbling to the
            canvas handlers below: otherwise clicking a stage/break INSIDE the popup
            would also hit-test the square under it and re-open (blanking) the pane. */}
        {detailId && (
          <div className="tradmap-detail-overlay"
               onClick={(e) => e.stopPropagation()}
               onMouseMove={(e) => e.stopPropagation()}>
            <div className="tradmap-detail-head">
              <span className="tradmap-detail-id">{detailId}</span>
              <button className="tradmap-detail-close" onClick={closeDetail} title="Close (back to map)">✕</button>
            </div>
            <div className="tradmap-detail-body">
              {detailLoading ? (
                <DetailSkeleton />
              ) : detail ? (
                <TradeDetail key={detailId} detail={detail} onAskGenie={onAskGenie} view={view} />
              ) : (
                <div style={{ color: 'var(--bad)', padding: '8px 2px' }}>Failed to load trade detail.</div>
              )}
            </div>
          </div>
        )}
      </div>
    </div>
  )
}
