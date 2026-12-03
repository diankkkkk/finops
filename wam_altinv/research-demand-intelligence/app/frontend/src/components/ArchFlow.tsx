import { InfoButton, type FeatureKey } from './InfoButton'

/**
 * The hero centerpiece: a three-stage architecture / flow diagram showing how
 * the customer's governed data flows through named Databricks AI features into
 * market research. Left -> right: Governed Data (Unity Catalog) -> Databricks AI ->
 * Market Research. Animated connectors carry particles between the stages so it
 * visibly "flows" (respecting prefers-reduced-motion via CSS).
 */

interface DataNode {
  t: string
  s: string
}

interface AiNode {
  t: string
  code?: string
  s: string
  feature: FeatureKey
}

interface OutNode {
  t: string
  s: string
}

const DATA: DataNode[] = [
  { t: 'Executed client flow', s: 'UDP star schema — FactTrades · FactPositions · FactRevenue · DimAccount / Instrument / Exchange' },
  { t: 'Market & reference data', s: 'Prices, FX, venues — exchange feeds' },
  { t: 'External augmentation', s: 'SEC filings & news' },
]

const AI: AiNode[] = [
  { t: 'AI Functions', code: 'ai_query · ai_analyze_sentiment · ai_forecast', s: 'Score & forecast at scale, in SQL', feature: 'ai-functions' },
  { t: 'Vector Search', s: 'Ground answers in filings', feature: 'vector-search' },
  { t: 'Foundation Model APIs', code: 'Model Serving · AI Gateway', s: 'Reason & draft — any model, governed', feature: 'ai-gateway' },
  { t: 'AI/BI Genie', s: 'Ask in plain English → governed SQL', feature: 'genie' },
  { t: 'Lakeflow Jobs', code: 'serverless', s: 'Pre-compute & refresh the morning picture', feature: 'lakeflow' },
]

const OUT: OutNode[] = [
  { t: 'Demand & flow intelligence', s: 'Where demand is, and where it is heading' },
  { t: 'Cross-sell whitespace', s: 'AI-ranked opportunities' },
  { t: 'Live demand brief', s: 'A model-written narrative' },
  { t: 'Ask anything', s: 'Natural-language analytics' },
]

export function ArchFlow() {
  return (
    <div className="arch" role="group" aria-label="Architecture: governed data in Unity Catalog flows through Databricks AI features into market research, governed end to end.">
      <div className="arch-grid">
        {/* STAGE 1 — GOVERNED DATA */}
        <section className="arch-stage" aria-label="Stage 1: Governed data">
          <header className="arch-stage-head">
            <span className="arch-stage-num">01</span>
            <div className="arch-stage-titles">
              <h3 className="arch-stage-title">Governed data</h3>
              <div className="arch-stage-feat">
                Unity Catalog
                <InfoButton feature="unity-catalog" />
              </div>
            </div>
          </header>
          <div className="arch-nodes">
            {DATA.map((n) => (
              <div className="arch-node" key={n.t}>
                <div className="arch-node-t">{n.t}</div>
                <div className="arch-node-s">{n.s}</div>
              </div>
            ))}
          </div>
          <p className="arch-stage-cap">Unity Catalog — one governed layer: lineage, access, masking</p>
        </section>

        <Connector index={0} />

        {/* STAGE 2 — DATABRICKS AI */}
        <section className="arch-stage arch-stage-ai" aria-label="Stage 2: Databricks AI">
          <header className="arch-stage-head">
            <span className="arch-stage-num">02</span>
            <div className="arch-stage-titles">
              <h3 className="arch-stage-title">Databricks AI</h3>
              <div className="arch-stage-feat arch-stage-feat-ai">The engine</div>
            </div>
          </header>
          <div className="arch-nodes">
            {AI.map((n) => (
              <div className="arch-node arch-node-ai" key={n.t}>
                <div className="arch-node-row">
                  <div className="arch-node-t">{n.t}</div>
                  <InfoButton feature={n.feature} />
                </div>
                {n.code && <code className="arch-node-code">{n.code}</code>}
                <div className="arch-node-s">{n.s}</div>
              </div>
            ))}
          </div>
          <p className="arch-stage-cap arch-stage-cap-ai">Governed AI on the same platform — no data movement</p>
        </section>

        <Connector index={1} />

        {/* STAGE 3 — MARKET RESEARCH */}
        <section className="arch-stage" aria-label="Stage 3: Market research">
          <header className="arch-stage-head">
            <span className="arch-stage-num">03</span>
            <div className="arch-stage-titles">
              <h3 className="arch-stage-title">Market research</h3>
              <div className="arch-stage-feat arch-stage-feat-out">The desk gets</div>
            </div>
          </header>
          <div className="arch-nodes">
            {OUT.map((n) => (
              <div className="arch-node arch-node-out" key={n.t}>
                <div className="arch-node-t">{n.t}</div>
                <div className="arch-node-s">{n.s}</div>
              </div>
            ))}
          </div>
          <p className="arch-stage-cap">Delivered to the front office, governed end to end</p>
        </section>
      </div>
    </div>
  )
}

/**
 * Animated connector between two stages. On wide screens it draws a horizontal
 * path with travelling particles; on narrow screens CSS rotates it to point
 * downward. Three offset particles read as a continuous left-to-right flow.
 */
function Connector({ index }: { index: number }) {
  const gid = `arch-conn-${index}`
  return (
    <div className="arch-conn" aria-hidden="true">
      <svg className="arch-conn-svg" viewBox="0 0 120 40" preserveAspectRatio="none">
        <defs>
          <linearGradient id={gid} x1="0" x2="1" y1="0" y2="0">
            <stop offset="0" stopColor="rgba(138,160,255,0.05)" />
            <stop offset="0.5" stopColor="rgba(138,160,255,0.5)" />
            <stop offset="1" stopColor="rgba(176,122,255,0.65)" />
          </linearGradient>
        </defs>
        <path id={`${gid}-path`} d="M2 20 H108" fill="none" stroke={`url(#${gid})`} strokeWidth="1.6" />
        <path d="M104 14 l8 6 -8 6" fill="none" stroke="rgba(176,122,255,0.85)" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" />
        {[0, 1, 2].map((p) => (
          <circle key={p} className="arch-particle" r="2.4" fill="#bcd2ff">
            <animateMotion dur="2.8s" begin={`${p * 0.93}s`} repeatCount="indefinite" keyPoints="0;1" keyTimes="0;1" calcMode="linear">
              <mpath href={`#${gid}-path`} />
            </animateMotion>
            <animate attributeName="opacity" dur="2.8s" begin={`${p * 0.93}s`} repeatCount="indefinite" values="0;1;1;0" keyTimes="0;0.12;0.82;1" />
          </circle>
        ))}
      </svg>
    </div>
  )
}
