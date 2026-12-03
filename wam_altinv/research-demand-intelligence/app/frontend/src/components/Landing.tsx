import { AmbientField } from './AmbientField'
import { ArchFlow } from './ArchFlow'
import { InfoButton } from './InfoButton'
import { BrandMark } from './BrandMark'
import { useBrand } from '../useAppConfig'

interface Props {
  onEnter: () => void
}

const STACK = [
  'Unity Catalog',
  'Vector Search',
  'Foundation Model APIs',
  'AI Functions',
  'AI/BI Genie',
  'Lakeflow',
  'Databricks Apps',
]

const GENIE_DOES = [
  'Answers in plain English — no SQL to write, no dashboards to hunt through.',
  'Shows the exact governed SQL it generated, so every answer is transparent and auditable.',
  'Grounded in Unity Catalog — answers respect the same governance, lineage, and permissions as the rest of the platform.',
  'Holds conversation context, so you can drill in with natural follow-ups.',
  'Reasons across the whole flow dataset at once — executed trades, venues, client segments, and revenue.',
]

const GENIE_ASKS = [
  "What's the demand trend by asset class over the last 90 days?",
  'Which client segment is driving the most rates flow?',
  'Where is our exchange-traded volume concentrated by region?',
  'Which hedge-fund clients have whitespace in rates execution?',
]

export function Landing({ onEnter }: Props) {
  const brand = useBrand()
  return (
    <div className="landing">
      <AmbientField dense />
      <div className="landing-veil" />

      <header className="landing-top">
        <div className="landing-brand">
          <Logo />
          <div className="landing-brand-text">
            <span className="landing-brand-name">{brand}</span>
            <span className="landing-brand-sub">Research Intelligence</span>
          </div>
        </div>
        <div className="landing-top-right">
          <span className="landing-pill">
            <span className="status-dot" /> Production workspace
          </span>
          <InfoButton feature="databricks-apps" label="Databricks App" />
        </div>
      </header>

      <main className="landing-hero">
        <div className="landing-eyebrow">AI-native market &amp; demand intelligence</div>
        <h1 className="landing-headline">
          See where demand is —
          <br />
          <span className="grad">and where it is going next.</span>
        </h1>
        <p className="landing-sub">
          Quantitative demand and flow intelligence over your executed client trades: demand by
          asset class, a forward forecast per product, flow concentration by venue and segment, and
          AI-ranked cross-sell whitespace. Ask it anything in plain English. Governed end to end.
        </p>

        <div className="landing-cta">
          <button className="enter-btn" onClick={onEnter}>
            <span>Enter workspace</span>
            <svg viewBox="0 0 20 20" width="16" height="16" aria-hidden="true">
              <path d="M4 10h11M11 5l5 5-5 5" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" />
            </svg>
          </button>
          <span className="landing-cta-note">No setup — your flow is already loaded.</span>
        </div>

        <div className="arch-eyebrow">
          Governed data <span className="arch-eyebrow-arrow">▸</span> Databricks AI{' '}
          <span className="arch-eyebrow-arrow">▸</span> Market research
        </div>
        <ArchFlow />

        <section className="genie-spotlight">
          <div className="gs-head">
            <div className="gs-eyebrow">
              Ask anything · AI/BI Genie
              <InfoButton feature="genie" />
            </div>
            <h2 className="gs-title">
              Talk to your flow in <span className="grad">plain English.</span>
            </h2>
            <p className="gs-lead">
              Genie is the conversational analyst built into the workspace. Ask a question the way
              you'd ask a colleague — it turns it into governed SQL over your demand and flow data
              and returns the answer with the exact query it ran. No SQL skills, no waiting on a data team.
            </p>
          </div>
          <div className="gs-grid">
            <div className="gs-col">
              <div className="gs-col-label">What Genie does</div>
              <ul className="gs-list">
                {GENIE_DOES.map((d) => (
                  <li key={d}>{d}</li>
                ))}
              </ul>
            </div>
            <div className="gs-col">
              <div className="gs-col-label">Try asking</div>
              <div className="gs-examples">
                {GENIE_ASKS.map((q) => (
                  <div className="gs-q" key={q}>
                    <span className="gs-q-mark">›_</span>
                    {q}
                  </div>
                ))}
              </div>
            </div>
          </div>
        </section>
      </main>

      <footer className="landing-foot">
        <span className="landing-foot-label">Powered by</span>
        <div className="stack-strip">
          {STACK.map((s) => (
            <span className="stack-item" key={s}>
              {s}
            </span>
          ))}
        </div>
      </footer>
    </div>
  )
}

function Logo() {
  return (
    <span className="landing-logo" aria-hidden="true">
      <BrandMark size={30} />
    </span>
  )
}
