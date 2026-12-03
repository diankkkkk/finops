import { useState, useEffect, useRef } from 'react'

export default function PodStatsStrip({ loading, onPodClick, activePod = '', embedded = false,
                                        endpoint = '/data/pod-stats', refreshMs = 30000 }) {
  const [distData, setDistData] = useState(null)
  const [fetchLoading, setFetchLoading] = useState(true)
  const [tip, setTip] = useState(null)   // {pod, x, y} hover tooltip, positioned in the chart box
  const chartBoxRef = useRef(null)

  // Show/move the tooltip for a pod at the event's position (relative to the chart box).
  const showTip = (pod, e) => {
    const box = chartBoxRef.current?.getBoundingClientRect()
    if (!box) return
    setTip({ pod, x: e.clientX - box.left, y: e.clientY - box.top })
  }
  const hideTip = () => setTip(null)

  // Fetch from `endpoint` (App passes /data/pod-stats?view=live|eod) and
  // re-poll every refreshMs. On a fast live refresh we DON'T flip the loading flag
  // after the first load, so the panel updates in place without flashing skeletons.
  // `loadedOnce` is a REF (not effect-local) so it survives effect re-subscribes —
  // e.g. when the endpoint changes on a Live/EOD switch. Otherwise the loading
  // skeleton would flash on every re-subscribe (that was the ~12s "full refresh"
  // pulse when a changing query-param was in the endpoint). After the first load
  // the panel only ever updates DATA in place — never drops back to the skeleton.
  const loadedOnceRef = useRef(false)
  useEffect(() => {
    let alive = true
    const fetchStats = async () => {
      if (!loadedOnceRef.current) setFetchLoading(true)
      try {
        const res = await fetch(endpoint)
        if (!res.ok) throw new Error('Pod stats fetch failed')
        const data = await res.json()
        if (alive) setDistData(data && data.pods ? data : null)
      } catch (err) {
        console.error('Pod stats fetch error:', err)
        if (alive && !loadedOnceRef.current) setDistData(null)
      } finally {
        if (alive && !loadedOnceRef.current) { setFetchLoading(false); loadedOnceRef.current = true }
      }
    }
    fetchStats()
    const interval = setInterval(fetchStats, refreshMs)
    return () => { alive = false; clearInterval(interval) }
  }, [endpoint, refreshMs])

  const isLoading = loading || fetchLoading

  // When embedded in a CollapsiblePanel, drop the glass surface + eyebrow (the
  // panel supplies both); otherwise render the standalone glass card.
  const wrapCls = embedded ? '' : 'glass'
  const wrapStyle = embedded ? {} : { padding: '14px 18px' }

  if (isLoading) {
    return (
      <div className={wrapCls} style={wrapStyle}>
        {!embedded && <div className="detail-eyebrow">POD RISK DISTRIBUTION</div>}
        <div className="skeleton-shimmer" style={{ height: '80px', borderRadius: '4px' }} />
      </div>
    )
  }

  if (!distData || !distData.pods || distData.pods.length === 0) {
    return (
      <div className={wrapCls} style={wrapStyle}>
        {!embedded && <div className="detail-eyebrow">POD RISK DISTRIBUTION</div>}
        <div style={{ color: 'var(--faint)', fontSize: '12px' }}>No pod data available.</div>
      </div>
    )
  }

  const pods = distData.pods || []
  const mean = distData.mean ?? 0
  const stddev = distData.stddev ?? 0
  const threshold = distData.threshold ?? 0
  const totalPods = distData.total_pods ?? pods.length
  const totalBreaks = distData.total_breaks ?? 0

  // Find max break rate for axis scaling (add 10% padding)
  const maxRate = Math.max(...pods.map(p => p.break_rate || 0), threshold)
  const axisMax = maxRate * 1.1

  // Separate outliers from non-outliers
  const outliers = pods.filter(p => p.is_outlier)
  const nonOutliers = pods.filter(p => !p.is_outlier)

  // Calculate positions (normalized 0-100 for SVG)
  const getPosX = (rate) => (rate / axisMax) * 100

  // X-axis ticks: nice round break-rate percentages from 0 → axisMax, so the
  // scatter reads against an actual scale (break rate increases left → right).
  const axisMaxPct = axisMax * 100
  const niceStep = (max, target = 5) => {
    const raw = (max || 1) / target
    const mag = Math.pow(10, Math.floor(Math.log10(raw) || 0))
    const norm = raw / mag
    const step = norm < 1.5 ? 1 : norm < 3 ? 2 : norm < 7 ? 5 : 10
    return step * mag
  }
  const stepPct = niceStep(axisMaxPct)
  const xTicks = []
  for (let v = 0; v <= axisMaxPct + 1e-9 && xTicks.length < 12; v += stepPct) xTicks.push(v)

  // Jitter for vertical spreading of overlapping dots
  const getRandJitter = (i) => {
    const seed = i * 12345
    return ((seed * 73856093) ^ (seed * 19349663)) % 100 / 100
  }

  // A pod filter can be a source_pod, pod_code, or pod_strategy (the blotter
  // matches any of the three), so match generously. When a filter is active, the
  // matching dot(s) stay lit and every other dot greys out — no chart reload.
  const filterActive = !!activePod
  const isActivePod = (pod) =>
    filterActive && [pod.pod, pod.pod_code, pod.pod_strategy].includes(activePod)

  return (
    <div className={wrapCls} style={wrapStyle}>
      {!embedded && <div className="detail-eyebrow">POD RISK DISTRIBUTION</div>}

      <div ref={chartBoxRef} style={{
        position: 'relative',
        display: 'flex',
        flexDirection: 'column',
        gap: '12px',
        marginTop: '10px'
      }}>
        {/* SVG beeswarm chart */}
        <svg width="100%" height="132" style={{ maxWidth: '100%', overflow: 'visible' }}>
          {/* Background area */}
          <rect x="0" y="0" width="100%" height="100%" fill="transparent" />

          {/* Axis line */}
          <line x1="0" y1="100" x2="100%" y2="100" stroke="var(--line)" strokeWidth="1" />

          {/* X-axis ticks + break-rate % labels (0 → axisMax). Break rate rises
              left → right; this is the scale the μ/threshold markers sit on. */}
          {xTicks.map((v, i) => {
            const x = `${getPosX(v / 100)}%`
            return (
              <g key={`xt-${i}`} className="pod-axis-tick">
                <line x1={x} y1="100" x2={x} y2="104" stroke="var(--line)" strokeWidth="1" />
                <text x={x} y="116" fontSize="9" fill="var(--faint)" textAnchor="middle"
                      fontFamily="var(--mono)">{v.toFixed(v < 10 ? 1 : 0)}%</text>
              </g>
            )
          })}
          {/* axis title */}
          <text x="100%" y="130" fontSize="9" fill="var(--faint)" textAnchor="end"
                fontFamily="var(--mono)" opacity="0.8">break rate →</text>

          {/* Mean marker (vertical line) */}
          <line
            x1={`${getPosX(mean)}%`}
            y1="10"
            x2={`${getPosX(mean)}%`}
            y2="100"
            stroke="var(--accent)"
            strokeWidth="2"
            strokeDasharray="4,4"
            opacity="0.6"
          />
          <text
            x={`${getPosX(mean)}%`}
            y="8"
            fontSize="11"
            fill="var(--accent)"
            textAnchor="middle"
            fontFamily="var(--mono)"
            fontWeight="500"
          >
            μ
          </text>

          {/* Threshold line (mean + 1σ) */}
          <line
            x1={`${getPosX(threshold)}%`}
            y1="10"
            x2={`${getPosX(threshold)}%`}
            y2="100"
            stroke="var(--bad)"
            strokeWidth="2"
            strokeDasharray="2,3"
            opacity="0.5"
          />
          <text
            x={`${getPosX(threshold)}%`}
            y="8"
            fontSize="11"
            fill="var(--bad)"
            textAnchor="middle"
            fontFamily="var(--mono)"
            fontWeight="500"
          >
            T
          </text>

          {/* Every dot is clickable (any pod can filter the blotter). Each is a
              <g class="pod-dot"> so CSS drives the hover-ring; the actively-
              filtered pod gets .is-active for a persistent glow. Native <title>
              names the pod on hover. Non-outliers are small/muted, outliers are
              larger/red. */}
          {nonOutliers.map((pod, i) => {
            const jitter = getRandJitter(i)
            const cx = `${getPosX(pod.break_rate || 0)}%`
            const cy = 50 + (jitter - 0.5) * 30
            const pct = ((pod.break_rate || 0) * 100).toFixed(1)
            const active = isActivePod(pod)
            const dimmed = filterActive && !active
            return (
              <g key={`non-${i}`}
                 className={`pod-dot ${active ? 'is-active' : ''} ${dimmed ? 'is-dimmed' : ''}`}
                 onClick={() => onPodClick && onPodClick(pod.pod)}
                 onMouseEnter={(e) => showTip(pod, e)}
                 onMouseMove={(e) => showTip(pod, e)}
                 onMouseLeave={hideTip}
                 style={{ cursor: 'pointer' }}>
                <circle className="pod-dot-hit" cx={cx} cy={cy} r="9" fill="transparent" />
                <circle className="pod-dot-ring" cx={cx} cy={cy} r="6" fill="none"
                        stroke="var(--muted)" strokeWidth="2" />
                <circle className="pod-dot-core" cx={cx} cy={cy} r="3"
                        fill="var(--muted)" opacity={pod.low_volume ? 0.35 : 0.55} />
              </g>
            )
          })}

          {outliers.map((pod, i) => {
            const jitter = getRandJitter(nonOutliers.length + i)
            const cx = `${getPosX(pod.break_rate || 0)}%`
            const cy = 50 + (jitter - 0.5) * 30
            const pct = ((pod.break_rate || 0) * 100).toFixed(1)
            const active = isActivePod(pod)
            const dimmed = filterActive && !active
            return (
              <g key={`outlier-${i}`}
                 className={`pod-dot pod-dot-outlier ${active ? 'is-active' : ''} ${dimmed ? 'is-dimmed' : ''}`}
                 onClick={() => onPodClick && onPodClick(pod.pod)}
                 onMouseEnter={(e) => showTip(pod, e)}
                 onMouseMove={(e) => showTip(pod, e)}
                 onMouseLeave={hideTip}
                 style={{ cursor: 'pointer' }}>
                <circle className="pod-dot-hit" cx={cx} cy={cy} r="10" fill="transparent" />
                <circle className="pod-dot-ring" cx={cx} cy={cy} r="8" fill="none"
                        stroke="var(--bad)" strokeWidth="2" />
                <circle className="pod-dot-core" cx={cx} cy={cy} r="5"
                        fill="var(--bad)" opacity="0.85" />
              </g>
            )
          })}
        </svg>

        {/* Hover tooltip — follows the cursor within the chart box */}
        {tip && (
          <div className="pod-tip" style={{
            left: Math.min(tip.x + 14, (chartBoxRef.current?.clientWidth || 400) - 190),
            top: Math.max(tip.y - 8, 0),
          }}>
            <div className="pod-tip-head">
              <span className={`pod-tip-name ${tip.pod.is_outlier ? 'bad' : ''}`}>{tip.pod.pod_code}</span>
              {tip.pod.is_outlier && <span className="pod-tip-flag">OUTLIER</span>}
              {tip.pod.low_volume && <span className="pod-tip-lv">low volume</span>}
            </div>
            <div className="pod-tip-rate">{((tip.pod.break_rate || 0) * 100).toFixed(1)}% break rate</div>
            <div className="pod-tip-row"><span>Breaks</span><b>{tip.pod.breaks} / {tip.pod.trades} trades</b></div>
            {tip.pod.pod_strategy && <div className="pod-tip-strat">{tip.pod.pod_strategy}</div>}
            <div className="pod-tip-cta">Click to filter the blotter</div>
          </div>
        )}

        {/* Caption */}
        <div style={{
          fontSize: '11px',
          color: 'var(--muted)',
          fontFamily: 'var(--mono)',
          marginTop: '4px'
        }}>
          {totalPods} pods · mean {(mean * 100).toFixed(1)}% · {outliers.length} above threshold · {totalBreaks} total breaks
        </div>
      </div>
    </div>
  )
}
