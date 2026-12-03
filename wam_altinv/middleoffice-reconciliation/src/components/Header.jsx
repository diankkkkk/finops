export default function Header({ businessDate, simTime, playing, view = 'live', feedStarting = false, onViewChange, onAdminOpen, onAskGenie }) {
  return (
    <header className="app-header fx-rise">
      <div className="app-header-inner">
        <div className="app-brand">
          <div className="app-brand-titles">
            <div className="app-title fx-display">Trade Reconciliation</div>
            <div className="app-subtitle">Middle Office · Post-Trade Operations</div>
          </div>
          {onAskGenie && (
            <button className="ask-genie-btn" onClick={onAskGenie} title="Ask Genie about the book">
              <span className="ag-spark">✦</span> Ask Genie
            </button>
          )}
        </div>

        {/* Live vs End-of-Day tab. LIVE = the streaming schema (reconciles as feeds
            trickle in). EOD = a frozen closed-book snapshot (complete, instant). */}
        {onViewChange && (
          <div className="view-toggle" role="tablist" aria-label="Data view">
            <button
              role="tab" aria-selected={view === 'live'}
              className={`view-toggle-opt${view === 'live' ? ' is-active' : ''}`}
              onClick={() => onViewChange('live')}
              title="Live streaming reconciliation — trades trickle in and reconcile as feeds arrive"
            >
              <span className="vt-dot vt-dot-live" aria-hidden="true" /> Live
            </button>
            <button
              role="tab" aria-selected={view === 'eod'}
              className={`view-toggle-opt${view === 'eod' ? ' is-active' : ''}`}
              onClick={() => onViewChange('eod')}
              title="End-of-day snapshot — the complete, frozen closed book"
            >
              End of Day
            </button>
          </div>
        )}

        {/* Right cluster: business date + the "as of" sim time (the state the whole
            dashboard reflects). A live dot shows while the day is still playing;
            once parked at close it reads "Close". The admin gear sits in the gutter. */}
        <div className="app-header-right">
          <div className="app-asof">
            <div className="app-asof-label">BUSINESS DATE</div>
            <div className="app-asof-value">{businessDate || '—'}</div>
            <div className="app-asof-time">
              {view === 'eod' ? (
                'closed book'
              ) : feedStarting ? (
                'starting live feed…'
              ) : (
                <>
                  {playing && <span className="asof-live-dot" aria-hidden="true" />}
                  as of {simTime ? simTime : 'close'}{!playing && simTime ? ' · close' : ''}
                </>
              )}
            </div>
            <div className="app-asof-src">NYFIX (Broadridge) · Custodians · CCP · Nostro · SDR</div>
          </div>
        </div>

        <button
          className="admin-btn"
          onClick={onAdminOpen}
          title="Admin controls"
        >
          ⚙
        </button>
      </div>
    </header>
  )
}
