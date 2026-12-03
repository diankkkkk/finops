import { useEffect, useMemo, useRef, useState } from 'react'
import type {
  Alert,
  CompanyDetail as Detail,
  CoveredRow,
  DemandSummary,
  ForecastResponse,
  ModelInfo,
  Opportunity,
  ScorecardRow,
} from '../types'
import { api } from '../api'
import { useBrand } from '../useAppConfig'
import { changeFor, priceFor } from '../prices'
import { intc, parseArr, usd, usdCompact } from '../format'
import { TerminalGenie } from './TerminalGenie'

interface Props {
  covered: CoveredRow[]
  scorecard: Record<string, ScorecardRow>
  alert: Alert | undefined
  selected: string | null
  detail: Detail | null
  detailLoading: boolean
  onSelect: (companyId: string) => void
  onDraftNote: (companyId: string, noteId: string) => void
  onDraftOutreach: (accountId: string) => void
  model: string
  models: ModelInfo[]
}

type FnKey = 'GENIE' | 'DRAFT' | 'FLOW'
type Screen = 'COVERAGE' | 'DEMAND' | 'OPP'

function toneSig(sc: ScorecardRow | undefined): { label: string; risk: boolean } {
  if (!sc) return { label: 'N/A', risk: false }
  const t = (sc.management_tone || '').toUpperCase().slice(0, 4) || 'N/A'
  const risk =
    ['cautious', 'negative'].includes((sc.management_tone || '').toLowerCase()) ||
    (sc.filing_sentiment || '').toLowerCase() === 'negative'
  return { label: t, risk }
}

function flagText(r: CoveredRow): { text: string; risk: boolean } {
  const parts: string[] = []
  if (r.material_flag_count > 0) parts.push(`${r.material_flag_count}MAT`)
  if (r.net_sell_streak >= 3) parts.push(`${r.net_sell_streak}D-SELL`)
  return { text: parts.length ? parts.join(' ') : '—', risk: parts.length > 0 }
}

export function TerminalView({
  covered,
  scorecard,
  alert,
  selected,
  detail,
  detailLoading,
  onSelect,
  onDraftNote,
  onDraftOutreach,
  model,
  models,
}: Props) {
  const brand = useBrand()
  const [cmd, setCmd] = useState('')
  const [cmdMsg, setCmdMsg] = useState<string | null>(null)
  const [genieOpen, setGenieOpen] = useState(false)
  const [alertsOpen, setAlertsOpen] = useState(false)
  const [screen, setScreen] = useState<Screen>('DEMAND')
  const flowRef = useRef<HTMLDivElement>(null)
  const cmdRef = useRef<HTMLInputElement>(null)

  const byTicker = useMemo(() => {
    const m = new Map<string, CoveredRow>()
    for (const r of covered) m.set(r.ticker.toUpperCase(), r)
    return m
  }, [covered])

  function runCommand(raw: string) {
    const tokens = raw.trim().toUpperCase().split(/\s+/).filter(Boolean)
    if (tokens.length === 0) return
    const head = tokens[0]
    if (head === 'DEMAND' || head === 'DMND') {
      setScreen('DEMAND')
      setCmdMsg('DEMAND: market & demand intelligence')
      setCmd('')
      return
    }
    if (head === 'OPP' || head === 'OPPS') {
      setScreen('OPP')
      setCmdMsg('OPP: cross-sell whitespace')
      setCmd('')
      return
    }
    if (head === 'COV' || head === 'COVERAGE') {
      setScreen('COVERAGE')
      setCmdMsg('COVERAGE: covered universe & filings')
      setCmd('')
      return
    }
    if (head === 'ALERTS') {
      setAlertsOpen(true)
      setCmdMsg('ALERTS: priority alert panel opened')
      setCmd('')
      return
    }
    if (head === 'GENIE') {
      setGenieOpen(true)
      setCmdMsg('GENIE: research agent opened')
      setCmd('')
      return
    }
    if (head === 'HELP') {
      setCmdMsg('CMDS: DEMAND · OPP · COV · <TKR> [GO] · ALERTS · GENIE · F2 Genie F3 Draft F4 Flow')
      setCmd('')
      return
    }
    const row = byTicker.get(head)
    if (row) {
      setScreen('COVERAGE')
      onSelect(row.company_id)
      setCmdMsg(`${head} GO — loading security`)
      setCmd('')
      return
    }
    setCmdMsg(`UNKNOWN: ${head}. Try DEMAND, OPP, COV, a ticker, or HELP.`)
  }

  function fn(key: FnKey) {
    if (key === 'GENIE') setGenieOpen(true)
    if (key === 'DRAFT') {
      if (detail?.draft_note_id && selected) onDraftNote(selected, detail.draft_note_id)
      else setCmdMsg('DRAFT: select a security with a note first')
    }
    if (key === 'FLOW') {
      flowRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' })
    }
  }

  // Function-key shortcuts (bonus): F2 Genie, F3 Draft, F4 Flow.
  useEffect(() => {
    function onKey(e: KeyboardEvent) {
      if (e.key === 'F2') { e.preventDefault(); fn('GENIE') }
      else if (e.key === 'F3') { e.preventDefault(); fn('DRAFT') }
      else if (e.key === 'F4') { e.preventDefault(); fn('FLOW') }
    }
    document.addEventListener('keydown', onKey)
    return () => document.removeEventListener('keydown', onKey)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [detail, selected])

  const sorted = covered

  return (
    <div className="term">
      <div className="term-statusline">
        <span className="term-sl-seg">{brand.toUpperCase()} RESEARCH TERMINAL</span>
        <span className="term-sl-seg">SCREEN: {screen}</span>
        <span className="term-sl-seg">DESK: GLOBAL MARKETS</span>
        {alert && (
          <button
            className="term-sl-alert"
            onClick={() => setAlertsOpen((o) => !o)}
            title="Toggle priority alert"
          >
            ALERT: {alert.entity_name.split(' ')[0].toUpperCase()} {alert.alert_type
              .replace(/_/g, ' ')
              .toUpperCase()}
          </button>
        )}
        <span className="term-sl-seg right">MODEL: {(models.find((m) => m.name === model)?.display || model).toUpperCase()}</span>
      </div>

      <div className="term-cmdbar">
        <span className="term-prompt">{'>_'}</span>
        <input
          ref={cmdRef}
          className="term-cmd-input"
          value={cmd}
          spellCheck={false}
          autoComplete="off"
          placeholder="DEMAND · OPP · COV · HON GO · GENIE · HELP"
          onChange={(e) => setCmd(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === 'Enter') runCommand(cmd)
          }}
        />
        <span className="term-cmd-hint">ENTER to run</span>
      </div>
      {cmdMsg && <div className="term-cmd-msg">{cmdMsg}</div>}

      <div className="term-screens">
        {(['DEMAND', 'OPP', 'COVERAGE'] as Screen[]).map((s) => (
          <button
            key={s}
            className={`term-screen-tab ${screen === s ? 'active' : ''}`}
            onClick={() => setScreen(s)}
          >
            {s === 'COVERAGE' ? 'COV — COVERAGE & FILINGS' : s === 'DEMAND' ? 'DEMAND — MARKET & DEMAND' : 'OPP — CROSS-SELL'}
          </button>
        ))}
      </div>

      {alertsOpen && alert && (
        <TerminalAlert
          alert={alert}
          onClose={() => setAlertsOpen(false)}
          onOpenSecurity={() => onSelect(alert.entity_id)}
          onDraft={() => {
            const nid = alert.payload?.draft_note_id
            if (nid) onDraftNote(alert.entity_id, nid)
          }}
        />
      )}

      {screen === 'DEMAND' && <TerminalDemand />}
      {screen === 'OPP' && <TerminalOpp onDraftOutreach={onDraftOutreach} />}

      {screen === 'COVERAGE' && (
      <div className="term-grid">
        <div className="term-watch">
          <div className="term-pane-head">
            <span>WATCHLIST — COVERED UNIVERSE [{covered.length}]</span>
            <span className="term-pane-note">AI SIG from coverage_scorecard · AI Functions</span>
          </div>
          <table className="term-table">
            <thead>
              <tr>
                <th>TKR</th>
                <th className="r">LAST</th>
                <th className="r">CHG%</th>
                <th>AI SIG</th>
                <th>FLAGS</th>
                <th>REC</th>
              </tr>
            </thead>
            <tbody>
              {sorted.map((r) => {
                const sc = scorecard[r.company_id]
                const px = priceFor(r.ticker)
                const chg = changeFor(r.ticker)
                const sig = toneSig(sc)
                const fl = flagText(r)
                const sell = r.recommendation.toLowerCase() === 'sell'
                return (
                  <tr
                    key={r.company_id}
                    className={`term-row ${selected === r.company_id ? 'sel' : ''}`}
                    onClick={() => onSelect(r.company_id)}
                  >
                    <td className="term-tkr">{r.ticker}</td>
                    <td className="r">{px.toFixed(2)}</td>
                    <td className={`r ${chg >= 0 ? 'mkt-up' : 'mkt-down'}`}>
                      {chg >= 0 ? '+' : ''}{chg.toFixed(2)}
                    </td>
                    <td className={sig.risk ? 'term-risk' : 'term-dim'}>{sig.label}</td>
                    <td className={fl.risk ? 'term-risk' : 'term-dim'}>{fl.text}</td>
                    <td className={sell ? 'term-risk' : ''}>{r.recommendation.toUpperCase()}</td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>

        <div className="term-detail" ref={flowRef}>
          {!selected && (
            <div className="term-empty">
              <div className="term-empty-cur">{'>_'}</div>
              <div>NO SECURITY SELECTED</div>
              <div className="term-empty-sub">
                Type a ticker in the command bar (e.g. HON GO) or click a watchlist row.
              </div>
            </div>
          )}
          {selected && detailLoading && (
            <div className="term-loading">LOADING SECURITY…</div>
          )}
          {selected && detail && (
            <TerminalDetail detail={detail} />
          )}
        </div>
      </div>
      )}

      <div className="term-fnbar">
        <button className="term-fn" onClick={() => fn('GENIE')}>
          <b>F2</b> GENIE
        </button>
        <button className="term-fn" onClick={() => fn('DRAFT')}>
          <b>F3</b> DRAFT
        </button>
        <button className="term-fn" onClick={() => fn('FLOW')}>
          <b>F4</b> FLOW
        </button>
        <span className="term-fn-spacer" />
        <span className="term-fn-note">AI generation routes through Model Serving · AI Gateway</span>
      </div>

      {genieOpen && <TerminalGenie onClose={() => setGenieOpen(false)} />}
    </div>
  )
}

function TerminalDetail({ detail }: { detail: Detail }) {
  const { profile, scorecard, doc_intelligence, flow, materiality, exposure } = detail
  const [openCite, setOpenCite] = useState<number | null>(null)
  const px = priceFor(profile.ticker)
  const chg = changeFor(profile.ticker)
  const maxAbs = Math.max(1, ...flow.map((f) => Math.abs(f.net_client_flow_mm)))

  return (
    <div className="term-detail-body">
      <div className="term-detail-head">
        <div className="term-detail-id">
          <span className="term-detail-tkr">{profile.ticker}</span>
          <span className="term-detail-name">{profile.company_name} · {profile.sector}</span>
        </div>
        <div className="term-detail-px">
          <span className="term-detail-last">{px.toFixed(2)}</span>
          <span className={chg >= 0 ? 'mkt-up' : 'mkt-down'}>
            {chg >= 0 ? '+' : ''}{chg.toFixed(2)}%
          </span>
          <span className={`term-rec ${profile.recommendation.toLowerCase() === 'sell' ? 'term-risk' : ''}`}>
            REC {profile.recommendation.toUpperCase()}
          </span>
        </div>
      </div>

      {scorecard && (
        <section className="term-block">
          <div className="term-block-h">AI COVERAGE SIGNAL // AI FUNCTIONS</div>
          <div className="term-kv"><span>THESIS</span><span>{scorecard.investment_thesis}</span></div>
          <div className="term-kv"><span>TOP RISK</span><span className="term-risk">{scorecard.top_risk}</span></div>
          <div className="term-kv">
            <span>TONE</span>
            <span className={['cautious', 'negative'].includes((scorecard.management_tone || '').toLowerCase()) ? 'term-risk' : ''}>
              {scorecard.management_tone?.toUpperCase()}
            </span>
          </div>
          <div className="term-kv">
            <span>GUIDANCE</span>
            <span className={(scorecard.guidance_direction || '').toLowerCase() === 'lowered' ? 'term-risk' : ''}>
              {scorecard.guidance_direction?.toUpperCase()}
            </span>
          </div>
          <div className="term-kv">
            <span>SENTIMENT</span>
            <span className={(scorecard.filing_sentiment || '').toLowerCase() === 'negative' ? 'term-risk' : ''}>
              {scorecard.filing_sentiment?.toUpperCase()}
            </span>
          </div>
          <div className="term-kv">
            <span>LEVERAGE</span>
            <span className={scorecard.leverage_concern ? 'term-risk' : ''}>
              {scorecard.leverage_concern ? 'FLAGGED' : 'NONE'}
            </span>
          </div>
        </section>
      )}

      <section className="term-block">
        <div className="term-block-h">DOCUMENT INTELLIGENCE // VECTOR SEARCH</div>
        {doc_intelligence.map((d, i) => (
          <div className="term-doc" key={i}>
            <div className="term-doc-line">
              <span className="term-doc-kpi">{d.kpi_name.replace(/_/g, ' ').toUpperCase()}</span>
              <span className="term-doc-val">{d.value}</span>
            </div>
            <div className="term-doc-finding">{d.finding}</div>
            <button className="term-cite" onClick={() => setOpenCite(openCite === i ? null : i)}>
              [DOC ¶{d.paragraph_idx}] {d.doc_title}
            </button>
            {openCite === i && <div className="term-excerpt">{d.source_excerpt}</div>}
          </div>
        ))}
      </section>

      <section className="term-block">
        <div className="term-block-h">CLIENT FLOW // DELTA · LAST {flow.length} SESSIONS</div>
        <div className="term-flow">
          {flow.map((f, i) => {
            const w = Math.round((Math.abs(f.net_client_flow_mm) / maxAbs) * 26)
            const neg = f.net_client_flow_mm < 0
            const hot = neg && f.session_count >= 3
            return (
              <div className="term-flow-row" key={i}>
                <span className="term-flow-date">{f.date.slice(5)}</span>
                <span className={`term-flow-bar ${neg ? (hot ? 'hot' : 'neg') : 'pos'}`}>
                  {neg ? '◄' : '►'}{'█'.repeat(Math.max(1, w))}
                </span>
                <span className={`term-flow-val ${neg ? 'mkt-down' : 'mkt-up'}`}>
                  {neg ? '' : '+'}{f.net_client_flow_mm}mm
                </span>
              </div>
            )
          })}
        </div>
      </section>

      <section className="term-block">
        <div className="term-block-h">MATERIALITY FLAGS</div>
        <table className="term-mat">
          <thead>
            <tr><th>KPI</th><th className="r">PRIOR</th><th className="r">CURR</th><th className="r">Δ%</th><th className="r">THR</th></tr>
          </thead>
          <tbody>
            {materiality.map((m, i) => (
              <tr key={i} className={m.is_material ? 'term-mat-hot' : ''}>
                <td>{m.kpi_name.replace(/_/g, ' ').toUpperCase()}{m.is_material && <span className="term-mat-tag">MATERIAL</span>}</td>
                <td className="r">{m.prior_quarter_value}</td>
                <td className="r">{m.current_value}</td>
                <td className={`r ${m.pct_change < 0 ? 'mkt-down' : 'mkt-up'}`}>{m.pct_change}</td>
                <td className="r term-dim">{m.materiality_threshold}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>

      {exposure.length > 0 && (
        <section className="term-block">
          <div className="term-block-h">CLIENT EXPOSURE</div>
          {exposure.map((e, i) => (
            <div className="term-kv" key={i}>
              <span>{(e.client_name || e.client_id).toUpperCase()}</span>
              <span>
                <span className={e.direction.toLowerCase() === 'short' ? 'mkt-down' : 'mkt-up'}>
                  {e.direction.toUpperCase()}
                </span>{' '}${e.position_size_mm}M
              </span>
            </div>
          ))}
        </section>
      )}
    </div>
  )
}

function TerminalAlert({
  alert,
  onClose,
  onOpenSecurity,
  onDraft,
}: {
  alert: Alert
  onClose: () => void
  onOpenSecurity: () => void
  onDraft: () => void
}) {
  return (
    <div className="term-alert">
      <div className="term-alert-head">
        <span className="term-alert-tag">PRIORITY ALERT // SEV {alert.severity.toUpperCase()}</span>
        <span className="term-alert-conf">CONF {Math.round(alert.confidence * 100)}%</span>
        <button className="term-alert-x" onClick={onClose} aria-label="Dismiss">×</button>
      </div>
      <div className="term-alert-body">{alert.summary}</div>
      <div className="term-alert-actions">
        <button className="term-fn" onClick={onOpenSecurity}>OPEN SECURITY</button>
        {alert.payload?.draft_note_id && (
          <button className="term-fn" onClick={onDraft}>VIEW DRAFT NOTE</button>
        )}
      </div>
    </div>
  )
}

// ---- DEMAND screen: asset-class demand table + the ai_forecast ----
function TerminalDemand() {
  const [summary, setSummary] = useState<DemandSummary | null>(null)
  const [forecast, setForecast] = useState<ForecastResponse | null>(null)
  const [product, setProduct] = useState<string | null>(null)

  useEffect(() => {
    api.demandSummary().then(setSummary).catch(console.error)
    api.demandForecast().then((r) => { setForecast(r); setProduct(r.product) }).catch(console.error)
  }, [])

  function pick(p: string) {
    setProduct(p)
    api.demandForecast(p).then(setForecast).catch(console.error)
  }

  const rows = summary?.rows || []
  const maxN = Math.max(1, ...rows.map((r) => r.notional_usd))
  const fc = forecast?.series || []
  const fcMax = Math.max(1, ...fc.map((p) => p.hi ?? p.notional_usd))

  return (
    <div className="term-grid">
      <div className="term-watch">
        <div className="term-pane-head">
          <span>DEMAND BY ASSET CLASS — LAST {summary?.window_days ?? 90}D</span>
          <span className="term-pane-note">executed notional · FactTrades</span>
        </div>
        <table className="term-table">
          <thead>
            <tr><th>CLASS</th><th className="r">NOTIONAL</th><th className="r">TRADES</th><th className="r">TREND</th><th>DEMAND</th></tr>
          </thead>
          <tbody>
            {rows.map((r) => {
              const tr = r.trend_pct
              return (
                <tr className="term-row" key={r.asset_class}>
                  <td className="term-tkr">{r.asset_class.toUpperCase()}</td>
                  <td className="r">{usdCompact(r.notional_usd)}</td>
                  <td className="r">{intc(r.trades)}</td>
                  <td className={`r ${tr == null ? 'term-dim' : tr >= 0 ? 'mkt-up' : 'mkt-down'}`}>
                    {tr == null ? '—' : `${tr >= 0 ? '+' : ''}${tr.toFixed(1)}%`}
                  </td>
                  <td className="term-dim" style={{ width: 120 }}>
                    <span className="mkt-up">{'█'.repeat(Math.max(1, Math.round((r.notional_usd / maxN) * 16)))}</span>
                  </td>
                </tr>
              )
            })}
            {rows.length === 0 && <tr><td colSpan={5} className="term-dim" style={{ padding: 16 }}>LOADING…</td></tr>}
          </tbody>
        </table>
      </div>

      <div className="term-detail">
        <div className="term-pane-head">
          <span>DEMAND FORECAST // AI_FORECAST</span>
          <span className="term-pane-note">{product} · actual + forward + lo/hi band</span>
        </div>
        <div className="term-fc-tabs">
          {(forecast?.products || []).map((p) => (
            <button key={p} className={`term-fc-tab ${p === product ? 'active' : ''}`} onClick={() => pick(p)}>{p.toUpperCase()}</button>
          ))}
        </div>
        <div className="term-fc-rows">
          {(() => {
            const actuals = fc.filter((p) => p.kind === 'actual')
            const forecasts = fc.filter((p) => p.kind === 'forecast')
            // Recent actuals (every 3rd for compactness) + the forecast tail
            // (every other), so both series are clearly visible side by side.
            const recentActuals = actuals.slice(-30).filter((_, i) => i % 3 === 0)
            const fwd = forecasts.filter((_, i) => i % 2 === 0)
            return [...recentActuals, ...fwd]
          })().map((p, i) => {
            const w = Math.round((p.notional_usd / fcMax) * 30)
            const isF = p.kind === 'forecast'
            return (
              <div className="term-fc-row" key={i}>
                <span className="term-fc-date">{p.d.slice(5)}</span>
                <span className={`term-fc-bar ${isF ? 'fcast' : ''}`}>{(isF ? '░' : '█').repeat(Math.max(1, w))}</span>
                <span className="term-fc-val">{usdCompact(p.notional_usd)}{isF ? ' ƒ' : ''}</span>
              </div>
            )
          })}
          {fc.length === 0 && <div className="term-loading">LOADING FORECAST…</div>}
        </div>
      </div>
    </div>
  )
}

// ---- OPP screen: cross-sell whitespace list + client drilldown ----
function TerminalOpp({ onDraftOutreach }: { onDraftOutreach: (accountId: string) => void }) {
  const [rows, setRows] = useState<Opportunity[]>([])
  const [sel, setSel] = useState<string | null>(null)

  useEffect(() => {
    api.opportunities().then((r) => { setRows(r); if (r.length) setSel(r[0].account_id) }).catch(console.error)
  }, [])

  const detail = rows.find((r) => r.account_id === sel) || null

  return (
    <div className="term-grid">
      <div className="term-watch">
        <div className="term-pane-head">
          <span>CROSS-SELL WHITESPACE [{rows.length}]</span>
          <span className="term-pane-note">ai_query propensity scorecard</span>
        </div>
        <table className="term-table">
          <thead>
            <tr><th>CLIENT</th><th>REC</th><th className="r">PROP</th><th className="r">OPP</th></tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.account_id} className={`term-row ${sel === r.account_id ? 'sel' : ''}`} onClick={() => setSel(r.account_id)}>
                <td className="term-tkr">{r.client_name}</td>
                <td>{r.top_recommendation.toUpperCase()}</td>
                <td className={`r ${r.propensity_score >= 80 ? 'mkt-up' : ''}`}>{r.propensity_score}</td>
                <td className="r">{usd(r.est_opportunity_usd)}</td>
              </tr>
            ))}
            {rows.length === 0 && <tr><td colSpan={4} className="term-dim" style={{ padding: 16 }}>LOADING…</td></tr>}
          </tbody>
        </table>
      </div>

      <div className="term-detail">
        {!detail && <div className="term-empty"><div className="term-empty-cur">{'>_'}</div><div>NO CLIENT SELECTED</div></div>}
        {detail && (
          <div className="term-detail-body">
            <div className="term-detail-head">
              <div className="term-detail-id">
                <span className="term-detail-tkr">{detail.client_name}</span>
                <span className="term-detail-name">{detail.segment} · {detail.region} · {detail.tier} · {detail.coverage_rep}</span>
              </div>
              <div className="term-detail-px">
                <span className={`term-detail-last ${detail.propensity_score >= 80 ? 'mkt-up' : ''}`}>{detail.propensity_score}</span>
                <span className="term-rec">PROPENSITY</span>
              </div>
            </div>
            <section className="term-block">
              <div className="term-block-h">RECOMMENDATION</div>
              <div className="term-kv"><span>PRODUCT</span><span className="term-doc-val">{detail.top_recommendation}</span></div>
              <div className="term-kv"><span>PEER PEN</span><span>{Math.round(detail.peer_penetration_pct * 100)}% of {detail.segment} peers</span></div>
              <div className="term-kv"><span>EST OPP</span><span>{usd(detail.est_opportunity_usd)}/yr</span></div>
              <div className="term-kv"><span>WHITESPACE</span><span>{parseArr(detail.whitespace_products).join(', ')}</span></div>
            </section>
            <section className="term-block">
              <div className="term-block-h">RATIONALE</div>
              <div className="term-doc-finding">{detail.rationale}</div>
            </section>
            <section className="term-block">
              <div className="term-block-h">RECOMMENDED ACTION</div>
              <div className="term-doc-finding">{detail.recommended_action}</div>
              <div style={{ marginTop: 10 }}>
                <button className="term-fn" onClick={() => onDraftOutreach(detail.account_id)}>DRAFT OUTREACH</button>
              </div>
            </section>
          </div>
        )}
      </div>
    </div>
  )
}
