/**
 * Layout-matched loading skeleton for the expanded trade detail. Mirrors the
 * CURRENT TradeDetail shape so the load reads as the real content resolving in,
 * not a placeholder that jumps: a top metadata strip (label/value pairs), then a
 * two-column body — left is a vertical stack of full-width reconciliation-check
 * rows, right is the break-detail pane (field-diff rows, next-best-action, chips).
 * Used by both the EOD and Live blotters.
 */
export default function DetailSkeleton() {
  return (
    <div className="detail-skeleton" aria-hidden="true">
      {/* Meta strip — 9 label/value pairs, matching the real meta row */}
      <div className="sk-meta">
        {[64, 78, 96, 70, 58, 82, 82, 66, 90].map((w, i) => (
          <div key={i} className="sk-meta-cell">
            <div className="sk-line sk-shimmer" style={{ width: '70%', height: '7px' }} />
            <div className="sk-line sk-shimmer" style={{ width: w + 'px' }} />
          </div>
        ))}
      </div>

      {/* Two-column body */}
      <div className="sk-cols">
        {/* Left: vertical stack of reconciliation-check rows (full width) */}
        <div className="sk-col-left">
          <div className="sk-eyebrow sk-shimmer" />
          <div className="sk-checks">
            {[0, 1, 2, 3, 4, 5, 6, 7, 8].map((i) => (
              <div key={i} className="sk-check-row">
                <div className="sk-dot sk-shimmer" />
                <div className="sk-check-body">
                  <div className="sk-line sk-shimmer" style={{ width: (150 + (i % 4) * 26) + 'px', height: '11px' }} />
                  {/* most cards carry a second description line */}
                  {i % 3 !== 2 && <div className="sk-line sk-shimmer" style={{ width: (210 + (i % 3) * 40) + 'px', height: '8px', marginTop: '6px' }} />}
                </div>
                <div className="sk-pill sk-shimmer" />
              </div>
            ))}
          </div>
        </div>
        {/* Right: break-detail pane */}
        <div className="sk-col-right">
          <div className="sk-pane">
            <div className="sk-eyebrow sk-shimmer" />
            {[0, 1, 2].map((i) => (
              <div key={i} className="sk-diff-row">
                <div className="sk-line sk-shimmer" style={{ width: '30%' }} />
                <div className="sk-line sk-shimmer" style={{ width: '22%' }} />
                <div className="sk-line sk-shimmer" style={{ width: '22%' }} />
              </div>
            ))}
            <div className="sk-nba">
              <div className="sk-line sk-shimmer" style={{ width: '40%', height: '8px' }} />
              <div className="sk-line sk-shimmer" style={{ width: '96%' }} />
              <div className="sk-line sk-shimmer" style={{ width: '90%' }} />
              <div className="sk-line sk-shimmer" style={{ width: '64%' }} />
            </div>
            <div className="sk-chips">
              {[0, 1, 2].map((i) => <div key={i} className="sk-chip sk-shimmer" />)}
            </div>
          </div>
        </div>
      </div>
    </div>
  )
}
