import { useState, useEffect, useRef, useCallback } from 'react'
import './styles.css'
import { installViewFetch, setView as setFetchView } from './view'
import Header from './components/Header'

// Install the global /data/ fetch interceptor ONCE, before any component fetches,
// so every request carries the current ?view= (live streaming vs frozen EOD).
installViewFetch()
import KPIStrip from './components/KPIStrip'
import BlotterWithDetail from './components/BlotterWithDetail'
import AnomalyChart from './components/AnomalyChart'
import ReadinessRail from './components/ReadinessRail'
import PodStatsStrip from './components/PodStatsStrip'
import AdminDrawer from './components/AdminDrawer'
import CollapsiblePanel from './components/CollapsiblePanel'
import GeniePanel from './components/GeniePanel'
import { getLinks } from './links'
import TradeMap from './components/TradeMap'

// Silent background-refetch cadence while the day plays (no skeletons on these).
// 1s at 10× accel = ~10 sim-sec/tick ≈ ~8 new trades per poll — small enough that
// each batch reads as a trickle, not a lurch, once staggered into the blotter.
const DATA_POLL_MS = 1000
// sim-time formatting helpers (local Date → strings)
const pad = (n) => String(n).padStart(2, '0')
const isoDate = (d) => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`
const hhmm = (d) => `${pad(d.getHours())}:${pad(d.getMinutes())}`
const hhmmss = (d) => `${pad(d.getHours())}:${pad(d.getMinutes())}:${pad(d.getSeconds())}`
const isoMinute = (d) => `${isoDate(d)}T${hhmm(d)}`
// Second-precision as-of. Minute-bucketing made the play LURCH: at 10× accel six
// consecutive 1s polls share a minute (identical data), then the seventh jumps a
// whole sim-minute (~45 trades) at once. Second precision advances the window by
// ~10 sim-sec each poll, so ~8 trades trickle in per tick instead of dumping.
const isoSecond = (d) => `${isoDate(d)}T${hhmm(d)}:${pad(d.getSeconds())}`

export default function App() {
  const [adminOpen, setAdminOpen] = useState(false)

  // ── View: LIVE (streaming, trickles in) vs EOD (frozen closed-book snapshot) ──
  // Persisted per session so a refresh keeps the chosen tab. Changing it re-points
  // the global fetch interceptor and forces every panel to refetch immediately.
  const [view, setView] = useState(() => {
    try { return sessionStorage.getItem('mo_view') === 'eod' ? 'eod' : 'live' } catch { return 'live' }
  })
  useEffect(() => {
    setFetchView(view)
    try { sessionStorage.setItem('mo_view', view) } catch {}
  }, [view])

  // ── Theme: dark (default, customer-facing) vs light. Persisted in localStorage
  // so it sticks across sessions. Stamps data-theme on <html> so the CSS token
  // layer flips; dark is the bare :root, light is [data-theme="light"]. Kept off
  // the initial-paint flash by also stamping in index.html's inline head script.
  const [theme, setTheme] = useState(() => {
    try { return localStorage.getItem('mo_theme') === 'light' ? 'light' : 'dark' } catch { return 'dark' }
  })
  useEffect(() => {
    const el = document.documentElement
    if (theme === 'light') el.setAttribute('data-theme', 'light')
    else el.removeAttribute('data-theme')
    try { localStorage.setItem('mo_theme', theme) } catch {}
  }, [theme])

  // Deployment-resolved deep-links (the pipeline/"backend" URL). Fetched once; the
  // backend resolves host + pipeline id at runtime so this works in any workspace.
  // Empty → the admin panel hides the Pipeline link.
  const [pipelineUrl, setPipelineUrl] = useState('')
  useEffect(() => {
    let alive = true
    getLinks().then(d => { if (alive && d && d.pipeline_url) setPipelineUrl(d.pipeline_url) })
    return () => { alive = false }
  }, [])

  // Genie panel: open state + seed. seedKey bumps on each open so it re-triggers
  // even with identical seeds. `askGenie` accepts either a string (auto-asked) or
  // an options object { suggestions, title } (shows options to pick, no auto-ask).
  const [genieOpen, setGenieOpen] = useState(false)
  const [genieSeed, setGenieSeed] = useState('')
  const [genieSuggestions, setGenieSuggestions] = useState(null)
  const [genieTitle, setGenieTitle] = useState('')
  const [genieKey, setGenieKey] = useState(0)
  const askGenie = (arg = '') => {
    if (arg && typeof arg === 'object') {
      setGenieSeed(''); setGenieSuggestions(arg.suggestions || null); setGenieTitle(arg.title || '')
    } else {
      setGenieSeed(arg); setGenieSuggestions(null); setGenieTitle('')
    }
    setGenieKey(k => k + 1)
    setGenieOpen(true)
  }
  const [scrolled, setScrolled] = useState(false) // scrolled → header gets border/shadow + KPIs shrink

  // ── Sim clock (session-scoped playback) ─────────────────────────────────────
  // The dashboard is "as of" a simulated instant. DEFAULT is end-of-day: a fresh
  // load / manual refresh always shows the full book, NOT the intraday build-up —
  // even if the shared server clock is mid-play from someone's restart. Playback
  // is opt-in PER SESSION: the admin "Restart trading day" button sets a
  // sessionStorage flag (which survives the reload it triggers) and only then do
  // we follow the live clock. "Skip to End of Day" / a new tab / a plain refresh
  // clears it → back to the parked EOD view.
  const [liveMode, setLiveMode] = useState(() => {
    try { return sessionStorage.getItem('mo_live') === '1' } catch { return false }
  })

  // The server clock is authoritative and wall-clock-derived (it advances on its
  // own and PARKS at close). We simply POLL sim_now_ts from it — no local
  // interpolation or clock-skew math (that was snapping the client back to 8:00
  // when the browser/server timezones differed). The header/asOf come straight
  // from the server's value.
  const [anchor, setAnchor] = useState(null)   // latest raw clock fields from the server
  const [simNow, setSimNow] = useState(null)   // Date parsed from server sim_now_ts

  // Panel data
  const [kpis, setKpis] = useState(null)
  const [blotter, setBlotter] = useState([])
  const [anomalyData, setAnomalyData] = useState([])
  const [readinessData, setReadinessData] = useState([])
  const [firstLoad, setFirstLoad] = useState(true)   // skeletons ONLY on first load / restart
  const [error, setError] = useState(null)
  const [filters, setFilters] = useState({ status: 'ALL', assetClass: 'ALL', pod: '', currency: '', search: '' })

  // Scroll behavior: once scrolled, the header gains its border/shadow and the
  // KPI "big numbers" SHRINK to a compact strip — but stay visible.
  useEffect(() => {
    const onScroll = () => setScrolled(window.scrollY > 12)
    onScroll()
    window.addEventListener('scroll', onScroll, { passive: true })
    return () => window.removeEventListener('scroll', onScroll)
  }, [])

  // Is the server clock DATA-DRIVEN? In the fully-streaming build the server reports
  // sim_now = max(event_ts) actually arrived (write-bound producer, ~2× real-time),
  // NOT the wall-clock anchor. When true we show the server value verbatim and skip
  // the client accel sweep (which would overshoot the real data between polls). Set
  // from the payload each poll; the EOD view is a frozen book (paused at close).
  const [dataClock, setDataClock] = useState(false)

  // Keep the live feed running while this tab is open (background tabs count): the
  // backend starts the pipeline and producer on a heartbeat and stops them after a
  // quiet spell. Beats every 10 s until the feed is up, then every minute.
  const [liveFeed, setLiveFeed] = useState(null)
  useEffect(() => {
    let alive = true, timer
    const beat = async () => {
      let next = 60000
      try {
        const res = await fetch('/data/live/heartbeat', { method: 'POST' })
        if (res.ok) {
          const s = await res.json()
          if (alive) setLiveFeed(s)
          if (s.managed && !s.running) next = 10000
        }
      } catch { /* retry on the next beat */ }
      if (alive) timer = setTimeout(beat, next)
    }
    beat()
    return () => { alive = false; clearTimeout(timer) }
  }, [])

  // Poll the server clock for TRUTH (~1s while live). On each poll we store the
  // server sim time + the local performance.now() we received it, so the header
  // clock can sweep smoothly BETWEEN polls without any server-vs-browser skew math
  // (the reset-to-8am bug). syncRef holds {simMs, atPerf, accel}.
  const syncRef = useRef(null)
  useEffect(() => {
    let alive = true, timer
    // Poll fast when following the day (session opted live, OR the server is
    // data-clocked and trickling), slow otherwise.
    const fast = liveMode || dataClock
    const poll = async () => {
      try {
        const res = await fetch('/data/sim-clock')
        if (res.ok) {
          const c = await res.json()
          if (alive) {
            setAnchor(c)
            // server tells us it's data-driven by NOT being paused while the recon
            // schema is the streaming one — we infer via a flag the backend sets:
            // in streaming mode paused=false and the ts tracks the data. We detect
            // "streaming" as: not at end AND accel present but data lags. Simplest &
            // robust: the backend sends the real ts; we just stop client accel when
            // the view is EOD or the server marks streaming (see below).
            if (typeof c.streaming_clock === 'boolean') setDataClock(c.streaming_clock)
            if (c.sim_now_ts) {
              const simMs = Date.parse(c.sim_now_ts.replace(' ', 'T'))
              const nowPerf = performance.now()
              // Anchor the sweep to this server ts. Streaming runs at 1× real-time (see
              // the sweep effect), so we no longer measure a data-rate — the old
              // dSim/dReal machinery over-estimated the rate off startup-backfill and
              // commit-spike jumps, and the monotonic guard then locked that overshoot
              // in, running the header minutes ahead of the wall clock. accel is kept
              // only for the legacy accelerated-replay path.
              syncRef.current = { simMs, atPerf: nowPerf, accel: c.acceleration_factor || 10 }
              // Monotonic, but rollover-safe: if the server ts jumped BACKWARD by a lot
              // (ET-midnight rollover, or an admin reset), snap to it; otherwise hold a
              // small forward sweep overshoot rather than stepping the display back.
              setSimNow(prev => {
                if (!prev) return new Date(simMs)
                const p = prev.getTime()
                if (simMs < p - 60000) return new Date(simMs)   // rollover / reset → snap
                return p > simMs ? prev : new Date(simMs)
              })
            }
          }
        }
      } catch (err) { console.error('Clock fetch error:', err) }
      // Data-clocked: poll at 3s (matches the server-side clock cache); legacy
      // accel playback needs 1s for a smooth swept header. Idle: 30s.
      finally { if (alive) timer = setTimeout(poll, dataClock ? 3000 : (fast ? 1000 : 30000)) }
    }
    poll()
    return () => { alive = false; clearTimeout(timer) }
  }, [liveMode, dataClock])

  // "playing" gates the ticking header + live cadence. STREAMING Live follows the
  // server data-clock on its own (no session opt-in); legacy batch-live gates on
  // liveMode; EOD (frozen book) never plays. Defined here (above the sweep effect)
  // so the sweep can depend on it without a temporal-dead-zone reference.
  const simEnd = anchor ? Date.parse(anchor.sim_end_ts.replace(' ', 'T')) : null
  const beforeClose = !!(simNow && simEnd && simNow.getTime() < simEnd - 1000)
  const streamingLive = view === 'live' && dataClock
  const playing = view === 'live' && beforeClose && (streamingLive || liveMode)

  // Smooth SWEEP of the displayed clock between polls so the header seconds counter
  // ticks continuously. Extrapolate from the last server sync by LOCAL elapsed ×
  // rate (never compares to server wall-clock, so it can't snap backwards).
  //  • legacy accel playback → nominal accel (10×).
  //  • STREAMING data-clock → 1× REAL-TIME. The producer appends one sim-second of
  //    trades per real-second, so the data frontier (max event_ts) advances at 1×;
  //    the sweep just fills the gaps between the ~microbatch-spaced server commits at
  //    that same pace. HARD-CAPPED to never lead the last server ts by more than one
  //    poll interval, so the startup backfill or a data stall can't let it gallop
  //    ahead. (The old code MEASURED dSim/dReal and extrapolated — fine for the 10×
  //    replay, but on a 1× stream an early commit spike inflated that rate and the
  //    monotonic guard made the overshoot permanent, so the clock ran minutes ahead
  //    of the wall clock. 1× + cap is correct by construction and stays behind real
  //    ET by exactly the pipeline latency, which is the honest "as of latest data".)
  const sweepOn = (liveMode && !dataClock) || (dataClock && playing)
  const SWEEP_CAP_MS = 6000   // max the streaming sweep may lead the last server ts
  useEffect(() => {
    if (!sweepOn) return
    let alive = true, raf
    const tick = () => {
      const s = syncRef.current
      if (s) {
        const rate = dataClock ? 1 : s.accel      // 1× real-time for streaming
        let est = s.simMs + (performance.now() - s.atPerf) * rate
        if (dataClock) est = Math.min(est, s.simMs + SWEEP_CAP_MS)   // never gallop ahead
        setSimNow(prev => {
          const p = prev ? prev.getTime() : 0
          // Rollover/reset: the server anchor jumped far BACKWARD (ET midnight → new
          // day, or an admin clock reset). The poll handler resyncs `syncRef.simMs`,
          // so `est` is already on the new day; without this the pure-monotonic guard
          // would hold `prev` at 23:59 for ~24h (frozen header). Snap down to follow.
          if (est < p - 60000) return new Date(est)
          return est > p ? new Date(est) : prev   // else monotonic within the cap
        })
      }
      if (alive) raf = requestAnimationFrame(tick)
    }
    raf = requestAnimationFrame(tick)
    return () => { alive = false; cancelAnimationFrame(raf) }
  }, [sweepOn, dataClock])

  const tradingDayDate = anchor?.trading_day_date || (simNow ? isoDate(simNow) : null)
  // header shows a live-ticking seconds counter while playing (HH:MM:SS), else null
  const simTime = playing && simNow ? hhmmss(simNow) : null

  // When the sim reaches close, this session drops out of live mode → parks at EOD.
  useEffect(() => {
    if (liveMode && simNow && simEnd && simNow.getTime() >= simEnd - 1000) {
      try { sessionStorage.removeItem('mo_live') } catch {}
      setLiveMode(false)
    }
  }, [liveMode, simNow, simEnd])

  // ── Silent data refetch ───────────────────────────────────────────────────
  // The DISPLAY clock (simNow) interpolates every 250ms for a smooth header, but
  // we must NOT rebuild the fetch loop that fast — at 120× the sim-minute changes
  // ~twice a real second, which was aborting every in-flight fetch (panels stayed
  // blank). So the fetch loop owns its OWN cadence (setTimeout, DATA_POLL_MS) and
  // reads the latest sim time from a ref each tick — it is NOT re-created when the
  // clock advances. It only restarts on things that truly change the QUERY: the
  // filters, and whether we're playing at all. No skeletons on a tick refresh;
  // only `firstLoad` (mount / just after a Restart) shows them.
  const filterKey = `${filters.status}|${filters.assetClass}|${filters.pod}|${filters.currency}|${filters.search}`
  const playingRef = useRef(playing); useEffect(() => { playingRef.current = playing }, [playing])
  const simNowRef = useRef(simNow); useEffect(() => { simNowRef.current = simNow }, [simNow])
  const dataClockRef = useRef(dataClock); useEffect(() => { dataClockRef.current = dataClock }, [dataClock])

  // The Trade Map is a canvas of the WHOLE book — it doesn't need per-tick updates
  // (re-fetching + re-running its fly-in/re-layout each second was the "flash").
  // Give it its own SLOW resync key that advances every 15s while playing; the map
  // refetches on that, staying current without churning. The light panels (KPIs/
  // blotter/readiness/anomaly) keep trickling at the fast cadence below.
  const [mapResync, setMapResync] = useState(0)
  useEffect(() => {
    if (!playing) return
    const id = setInterval(() => setMapResync(n => n + 1), 15000)
    return () => clearInterval(id)
  }, [playing])

  useEffect(() => {
    let alive = true, timer
    const fetchAll = async () => {
      // LIGHT panels (KPIs, blotter, readiness, anomaly) trickle at the fast cadence
      // and update IN PLACE (odometer tween + per-row glow-in) → smooth, no flash.
      // In streaming mode the server ignores as_of (physical arrival is the clock),
      // so pass null and let each poll surface whatever newly reconciled; the
      // blotter's own id-diff still glows only the genuinely-new rows.
      const streaming = dataClockRef.current
      const asOf = (playingRef.current && !streaming && simNowRef.current)
        ? isoSecond(simNowRef.current) : null
      const base = () => { const p = new URLSearchParams(); if (asOf) p.append('as_of', asOf); return p }
      const withPod = () => { const p = base(); if (filters.pod) p.append('pod', filters.pod); return p }
      const bp = base()
      if (filters.status !== 'ALL') bp.append('status', filters.status)
      if (filters.assetClass !== 'ALL') bp.append('asset_class', filters.assetClass)
      if (filters.pod) bp.append('pod', filters.pod)
      if (filters.currency) bp.append('currency', filters.currency)
      if (filters.search) bp.append('search', filters.search)
      // Each panel paints AS ITS OWN fetch resolves — no Promise.all gating the
      // fast panels (readiness ~0.16s, KPIs/blotter in-memory) behind the slowest.
      // This is what killed the "click a pod dot, everything sits unchanged for 5s
      // then all animate at once" feel: the slow one no longer holds the others.
      const jobs = [
        // KPIs (BANs) + blotter take the full filter set (bp); the two charts
        // filter by pod only (their only meaningful dimension here).
        fetch(`/data/kpis?${bp}`).then(x => x.ok ? x.json() : null)
          .then(k => { if (alive && k) setKpis(k) }),
        fetch(`/data/readiness-rail?${withPod()}`).then(x => x.ok ? x.json() : null)
          .then(r => { if (alive && Array.isArray(r)) setReadinessData(r) }),
        fetch(`/data/blotter?${bp}`).then(x => x.ok ? x.json() : null)
          .then(b => { if (alive && Array.isArray(b)) setBlotter(b) }),
        fetch(`/data/anomaly-history?${withPod()}`).then(x => x.ok ? x.json() : null)
          .then(a => { if (alive && Array.isArray(a)) setAnomalyData(a) }),
      ]
      try {
        await Promise.allSettled(jobs)   // wait for ALL only to schedule the next tick
        if (alive) { setError(null); setFirstLoad(false) }
      } catch (err) {
        if (alive) console.error('Data fetch error:', err)
      } finally {
        // Fast cadence while playing (light panels trickle + update in place); idle
        // otherwise. The heavy Trade Map is NOT on this loop — it has its own 15s
        // resync — so a fast tick here no longer causes the flash.
        if (alive) timer = setTimeout(fetchAll, playingRef.current ? DATA_POLL_MS : 30000)
      }
    }
    fetchAll()
    return () => { alive = false; clearTimeout(timer) }
  }, [filterKey, playing, view])

  return (
    <div className="app-root">
      {/* Sticky top region: header + KPI big numbers stay pinned; shrink on scroll. */}
      <div className="app-sticky" data-scrolled={scrolled ? '1' : '0'}>
        <div className="app-sticky-inner">
          <Header
            businessDate={tradingDayDate}
            simTime={simTime}
            playing={playing}
            view={view}
            feedStarting={!!(liveFeed && liveFeed.managed && !liveFeed.running)}
            onViewChange={setView}
            onAdminOpen={() => setAdminOpen(true)}
            onAskGenie={() => askGenie('')}
          />
          <div className="fx-rise"><KPIStrip kpis={kpis} loading={firstLoad} /></div>
        </div>
      </div>

      <div className="app-container">
        {error && <div className="error-banner">{error}</div>}

        <div className="main-content">
          {/* Three analysis charts + the Trade Map — full-width, stacked, COLLAPSED
              by default so the default view is just the BANs (KPI strip) + the
              blotter table. Each expands on demand. */}
          <CollapsiblePanel
            className="fx-rise-1"
            style={{ marginTop: '4px' }}
            defaultOpen={false}
            title="Pod Risk Distribution"
            subtitle="Break-rate by source pod · outliers pulled right · click a dot to filter"
            right={filters.pod ? (
              <button className="filter-chip" onClick={() => setFilters({ ...filters, pod: '' })}>
                Filtered: {filters.pod} ✕
              </button>
            ) : null}
          >
            <PodStatsStrip
              loading={firstLoad}
              activePod={filters.pod}
              onPodClick={(pod) => setFilters({ ...filters, pod: filters.pod === pod ? '' : pod })}
              endpoint={`/data/pod-stats?view=${view}`}
              refreshMs={playing ? (dataClock ? 6000 : DATA_POLL_MS) : 60000}
              embedded
            />
          </CollapsiblePanel>

          <CollapsiblePanel
            className="fx-rise-1"
            defaultOpen={false}
            title="Failure Rate · 3σ Control Chart"
            subtitle={filters.pod
              ? `Daily failure rate for ${filters.pod} vs. its own control limit`
              : "Daily reconciliation failure rate vs. statistical control limit"}
            right={filters.pod ? (
              <button className="filter-chip" onClick={() => setFilters({ ...filters, pod: '' })}>
                Filtered: {filters.pod} ✕
              </button>
            ) : null}
          >
            <AnomalyChart data={anomalyData} loading={firstLoad} embedded />
          </CollapsiblePanel>

          <CollapsiblePanel
            className="fx-rise-2"
            defaultOpen={false}
            title="Settlement Readiness"
            subtitle={filters.pod
              ? `Funding & inventory coverage for ${filters.pod} · click a bar to filter by currency`
              : 'Funding & inventory coverage by resource · click a bar to filter by currency'}
            right={(filters.pod || filters.currency) ? (
              <div style={{ display: 'flex', gap: '6px', flexWrap: 'wrap' }}>
                {filters.pod && (
                  <button className="filter-chip" onClick={() => setFilters({ ...filters, pod: '' })}>
                    Filtered: {filters.pod} ✕
                  </button>
                )}
                {filters.currency && (
                  <button className="filter-chip" onClick={() => setFilters({ ...filters, currency: '' })}>
                    Filtered: {filters.currency} ✕
                  </button>
                )}
              </div>
            ) : null}
          >
            <ReadinessRail
              data={readinessData}
              loading={firstLoad}
              activeCurrency={filters.currency}
              onCurrencyClick={(cur) => setFilters({ ...filters, currency: filters.currency === cur ? '' : cur })}
              embedded
            />
          </CollapsiblePanel>

          {/* Trade Map — 4th panel, between Readiness and the Blotter. Collapsed by
              default; expands large. Builds up with the clock (asOf). */}
          <CollapsiblePanel
            className="fx-rise-2"
            defaultOpen={false}
            title="Trade Map"
            subtitle="Every trade as a square · color = status · group / sort to re-lay-out"
            bodyClassName="tradmap-panel-body"
          >
            <TradeMap resync={mapResync} view={view} theme={theme} onAskGenie={askGenie} />
          </CollapsiblePanel>

          {/* Blotter — collapsible like the panels above, but OPEN by default
              (it's the primary surface). */}
          <CollapsiblePanel
            className="fx-rise-3"
            defaultOpen={true}
            title="Trade Blotter"
            subtitle="Trade-by-trade reconciliation status · click a row for the full check detail"
            bodyClassName="blotter-panel-body"
          >
            <BlotterWithDetail
              blotter={blotter}
              loading={firstLoad}
              filters={filters}
              onFilterChange={setFilters}
              onAskGenie={askGenie}
              totalCount={kpis?.total_trades}
              view={view}
              embedded
            />
          </CollapsiblePanel>
        </div>
      </div>

      <AdminDrawer isOpen={adminOpen} onClose={() => setAdminOpen(false)}
        theme={theme} onThemeChange={setTheme} pipelineUrl={pipelineUrl} />
      <GeniePanel
        open={genieOpen}
        onClose={() => setGenieOpen(false)}
        seedQuestion={genieSeed}
        seedSuggestions={genieSuggestions}
        seedTitle={genieTitle}
        seedKey={genieKey}
      />
    </div>
  )
}
