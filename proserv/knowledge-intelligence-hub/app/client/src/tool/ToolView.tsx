/**
 * "Knowledge Hub" — a showcase page for the Knowledge Intelligence Hub tool
 * itself (not the whole platform). Each band pairs a user-facing capability
 * with the Databricks features that power it.
 *
 * Reuses the /platform page's `dx-` design system (PlatformView.css) so the two
 * pages feel like siblings: hero → alternating capability bands → closing.
 */
import { useState, type ReactElement } from 'react';
import {
  ChevronDown,
  ExternalLink,
  UploadCloud,
  ShieldCheck,
  Search,
  MessagesSquare,
  LineChart,
  Database,
  Sparkles,
  Layers,
  ScanText,
  FunctionSquare,
  GitBranch,
  Network,
  BookOpen,
  AppWindow,
  Table2,
  Bot,
  Workflow,
  FileText,
  Route,
  Lock,
  type LucideIcon,
} from 'lucide-react';
import '../platform/PlatformView.css';

// ===========================================================================
// Types
// ===========================================================================

interface Feature {
  slug: string;
  /** The Databricks product/feature powering the capability. */
  name: string;
  /** Outcome-first headline shown in the closed row. */
  headline: string;
  icon: LucideIcon;
  pitch: string;
  bullets: string[];
  docUrl: string;
}

interface Band {
  id: string;
  step: string;
  title: string;
  tagline: string;
  pitch: string;
  /** The big capability glyph for the scene. */
  Icon: LucideIcon;
  tint: string;
  features: Feature[];
}

// ===========================================================================
// Content — the tool's capabilities + the Databricks tech behind each
// ===========================================================================

const BANDS: Band[] = [
  {
    id: 'capture',
    step: '01 · Capture',
    title: 'Capture once, governed from day one',
    tagline: 'Every deliverable, workpaper and model — in one governed home.',
    pitch:
      'Consultants drop finished work into the hub, or it syncs from connected sources. It lands in governed storage, is parsed and classified by a declarative pipeline, and enters a tracked lifecycle — nothing sits forgotten on a laptop.',
    Icon: UploadCloud,
    tint: 'var(--databricks-red)',
    features: [
      {
        slug: 'uc-volumes',
        name: 'Unity Catalog',
        headline: 'Governed storage & access from the first upload',
        icon: Database,
        pitch:
          'Every file lands in a Unity Catalog Volume with catalog/schema governance, tier-based access control, and end-to-end lineage — one permission model across files, tables and AI.',
        bullets: [
          'UC Volumes hold the raw documents and page renders',
          'Confidentiality tier + entitlements enforced at read time',
          'Lineage links every asset to who created and used it',
        ],
        docUrl: 'https://www.databricks.com/product/unity-catalog',
      },
      {
        slug: 'lakeflow',
        name: 'Lakeflow Spark Declarative Pipelines',
        headline: 'Bronze → silver → gold, declared once',
        icon: Workflow,
        pitch:
          'A declarative pipeline turns raw captures into a clean, classified asset registry — and computes the lifecycle signals (stale, duplicate, retire) that Manage acts on.',
        bullets: [
          'Bronze ingest → silver classified assets → gold lifecycle & discoverable layers',
          'Data-quality expectations in the silver layer',
          'Gold tables sync into the app on boot',
        ],
        docUrl: 'https://docs.databricks.com/aws/en/dlt/',
      },
      {
        slug: 'ai-parse',
        name: 'AI Functions',
        headline: 'Every PDF becomes searchable, summarized text',
        icon: FileText,
        pitch:
          'AI Functions read the documents straight from the Volume in SQL — parsing full text out of every PDF and writing a one-line summary — so Search and Genie can reason over what documents actually say.',
        bullets: [
          'ai_parse_document extracts full text from every PDF',
          'ai_summarize writes a one-sentence summary per document',
          'Computed once into Delta — no per-query model cost',
        ],
        docUrl: 'https://docs.databricks.com/aws/en/large-language-models/ai-functions.html',
      },
      {
        slug: 'delta',
        name: 'Delta Lake',
        headline: 'One source of truth for the asset registry',
        icon: Layers,
        pitch:
          'The asset registry and lifecycle state live in Delta tables — ACID transactions, time travel and a lakehouse foundation the whole tool reads from.',
        bullets: [
          'Lifecycle state (in-sanitization → cleared) tracked in Delta',
          'Time travel to audit any change',
          'Same tables feed Discover, Manage and Measure',
        ],
        docUrl: 'https://www.databricks.com/product/delta-lake-on-databricks',
      },
    ],
  },
  {
    id: 'sanitize',
    step: '02 · Sanitize',
    title: 'Turn confidential work into reusable IP',
    tagline: 'AI de-identification and framework extraction, reviewed page by page.',
    pitch:
      "The hub detects client names, people and financials in context, routes each document to the right level of review, lets a reviewer redact at Minimum or Maximum, or distills a deliverable into a generalized, reusable framework — all before anything is published.",
    Icon: ShieldCheck,
    tint: '#0891b2',
    features: [
      {
        slug: 'model-serving',
        name: 'Mosaic AI Model Serving',
        headline: 'In-context de-identification with foundation models',
        icon: ScanText,
        pitch:
          'A foundation model reads each page and flags sensitive spans in context — not just regex — and drafts the reusable framework version of a deliverable. Served on governed Databricks endpoints.',
        bullets: [
          'Foundation Model APIs detect client / person / financial spans',
          'Minimum vs Maximum generalization levels',
          'Framework generation for reusable slides',
        ],
        docUrl: 'https://docs.databricks.com/aws/en/machine-learning/model-serving/',
      },
      {
        slug: 'ai-functions',
        name: 'AI Functions',
        headline: 'A SQL-native second opinion, at scale',
        icon: FunctionSquare,
        pitch:
          'The detection is cross-checked by AI Functions on the SQL warehouse, and the pipeline applies the same functions in batch — so sanitization scales across the backlog with full auditability.',
        bullets: [
          'Independent second-pass detection from SQL for recall',
          'Batch entity detection in the silver pipeline layer',
          'Runs inside Unity Catalog governance',
        ],
        docUrl: 'https://docs.databricks.com/aws/en/large-language-models/ai-functions.html',
      },
      {
        slug: 'mlflow-triage',
        name: 'MLflow · triage model',
        headline: 'Routes each document to the right review',
        icon: Route,
        pitch:
          'A classifier trained and registered with MLflow scores every incoming document and suggests dual review, human review or auto-clear — so reviewers spend time where the risk is.',
        bullets: [
          'Trained, versioned and registered in Unity Catalog',
          'Suggests dual-review / human-review / clear-pass',
          'Trained by the setup Lakeflow Job',
        ],
        docUrl: 'https://docs.databricks.com/aws/en/mlflow/',
      },
      {
        slug: 'lineage-sanitize',
        name: 'Unity Catalog lineage',
        headline: 'Every framework traces back to its source',
        icon: GitBranch,
        pitch:
          'A published framework keeps a provenance link to the original deliverable, so reviewers can always see what a reusable asset was distilled from.',
        bullets: [
          'derived_from provenance on every framework',
          'Auditable path from raw doc → cleared asset',
          'Governed reuse without losing the trail',
        ],
        docUrl: 'https://docs.databricks.com/aws/en/data-governance/unity-catalog/data-lineage.html',
      },
    ],
  },
  {
    id: 'discover',
    step: '03 · Discover',
    title: 'Find the right asset before you even search',
    tagline: 'Personalized to your practice, industry, region and engagements.',
    pitch:
      'Discover opens already scoped to the user’s world, ranks reusable assets by keyword and meaning, surfaces the experts behind them, and lets people rate and flag content — so the best material rises to the top.',
    Icon: Search,
    tint: '#C9622C',
    features: [
      {
        slug: 'vector-search',
        name: 'Mosaic AI Vector Search',
        headline: 'Semantic retrieval over the cleared corpus',
        icon: Search,
        pitch:
          'Search finds assets by meaning, not just keywords — a vector index over the sanitized knowledge base returns the most relevant frameworks even when the words differ, blended with exact keyword matches.',
        bullets: [
          'Embedding index over cleared assets',
          'Keyword matches first, semantic hits as the fallback',
          'Kept in sync with the governed tables',
        ],
        docUrl: 'https://docs.databricks.com/aws/en/generative-ai/vector-search.html',
      },
      {
        slug: 'uc-entitlements',
        name: 'Unity Catalog governance',
        headline: 'People only see what they are entitled to',
        icon: Lock,
        pitch:
          'A governed view and column masks decide what each user can see — gated assets show up as "request access", and client-confidential fields stay masked.',
        bullets: [
          'Governed view over the discoverable layer',
          'Column mask on client-confidential fields',
          'Sensitive columns tagged by classification',
        ],
        docUrl: 'https://docs.databricks.com/aws/en/data-governance/unity-catalog/',
      },
      {
        slug: 'personalized-ranking',
        name: 'Mosaic AI Model Serving',
        headline: 'Personalized ranking & instant summaries',
        icon: Sparkles,
        pitch:
          'Results are ranked against the user’s practice, region and recent engagements, and a model summarizes a result set on demand — the "recommended for you" view before any query.',
        bullets: [
          'Relevance blended from reuse, freshness & fit',
          'On-demand result summaries',
          'Scoped to the person, adjustable to broaden',
        ],
        docUrl: 'https://docs.databricks.com/aws/en/machine-learning/model-serving/',
      },
      {
        slug: 'genie-discover',
        name: 'Genie One',
        headline: 'Take any search into a conversation',
        icon: MessagesSquare,
        pitch:
          'One click hands the current search to Genie One, which answers in plain language over the governed tables and the full document text — no SQL required.',
        bullets: [
          'Opens Genie One with the query ready to paste',
          'Governed by the same Unity Catalog permissions',
          'Answers with the query it ran',
        ],
        docUrl: 'https://docs.databricks.com/aws/en/genie/',
      },
      {
        slug: 'lakebase-discover',
        name: 'Lakebase',
        headline: 'Instant ratings, folders and access requests',
        icon: Table2,
        pitch:
          'The entitled asset catalog, personal ratings, saved folders and access requests are served from Lakebase, so filtering and ranking feel instant.',
        bullets: [
          'Millisecond keyword filtering over the entitled set',
          'Ratings, flags and folders written transactionally',
          'Access requests routed to approvers',
        ],
        docUrl: 'https://docs.databricks.com/aws/en/lakebase/index.html',
      },
    ],
  },
  {
    id: 'assistant',
    step: '04 · Ask',
    title: 'Ask across your whole firm knowledge',
    tagline: 'One question, routed to the right tool, grounded in your data.',
    pitch:
      'The assistant decides how to answer — semantic search over the documents, Genie for metrics, or a workflow action — then returns a grounded, cited answer instead of a guess.',
    Icon: Bot,
    tint: '#7c3aed',
    features: [
      {
        slug: 'agent',
        name: 'Mosaic AI Model Serving · tool-calling agent',
        headline: 'Picks the right tool for each question',
        icon: Network,
        pitch:
          'A tool-calling agent on a Databricks-served foundation model plans each turn, calls search, Genie or sanitization actions, and synthesizes one grounded response.',
        bullets: [
          'Tools: document search, Genie, queue & access actions',
          'Runs as the app identity on governed endpoints',
          'Answers cite the assets they used',
        ],
        docUrl: 'https://docs.databricks.com/aws/en/machine-learning/model-serving/',
      },
      {
        slug: 'vector-search-ask',
        name: 'Mosaic AI Vector Search',
        headline: 'Grounds answers in the documents themselves',
        icon: BookOpen,
        pitch:
          'Document questions are answered from a vector index over the knowledge base chunks, so every claim links back to a source asset.',
        bullets: [
          'Semantic search over document chunks',
          'Excerpts returned with title and classification',
          'No hallucinated policy or numbers',
        ],
        docUrl: 'https://docs.databricks.com/aws/en/generative-ai/vector-search.html',
      },
      {
        slug: 'genie-ask',
        name: 'Databricks Genie',
        headline: 'Metrics questions answered from governed tables',
        icon: MessagesSquare,
        pitch:
          'Questions about counts, trends and lifecycle health go to a Genie space over the governed tables — including the full text of every document.',
        bullets: [
          'Natural-language to SQL over curated tables',
          'Covers the intake inbox and the published knowledge base',
          'Answers with the query it ran',
        ],
        docUrl: 'https://docs.databricks.com/aws/en/genie/',
      },
      {
        slug: 'ai-functions-ask',
        name: 'AI Functions',
        headline: 'Genie reads what documents actually say',
        icon: FileText,
        pitch:
          'AI Functions parse and summarize every PDF into Delta, so the assistant can answer "which documents discuss X, and what do they say?" — not just metadata.',
        bullets: [
          'ai_parse_document: full document text',
          'ai_summarize: one-line summary per document',
          'Same governance as every other table',
        ],
        docUrl: 'https://docs.databricks.com/aws/en/large-language-models/ai-functions.html',
      },
      {
        slug: 'mlflow',
        name: 'MLflow tracing & evaluation',
        headline: 'Every answer is traceable and measurable',
        icon: GitBranch,
        pitch:
          'Each assistant turn is traced end-to-end in MLflow — the tools called, the queries run, the tokens used — so quality can be evaluated and improved.',
        bullets: [
          'Full trace of every agent step',
          '"View trace" from any answer',
          'User feedback logged against the trace',
        ],
        docUrl: 'https://docs.databricks.com/aws/en/mlflow/',
      },
    ],
  },
  {
    id: 'measure',
    step: '05 · Manage & Measure',
    title: 'Keep it fresh — and prove the impact',
    tagline: 'Own the taxonomy, curate content, measure reuse and audit every change.',
    pitch:
      'The Knowledge Hub owner edits the taxonomy and search ontology, retires stale assets and collapses duplicates, tracks reuse and freshness, and reviews an audit trail of every admin action — and the whole experience runs as a Databricks App.',
    Icon: LineChart,
    tint: '#5B7A6D',
    features: [
      {
        slug: 'lakebase',
        name: 'Lakebase',
        headline: 'Serverless Postgres for live app state',
        icon: Table2,
        pitch:
          'The taxonomy, search-ontology versions, review queue, feedback and audit log live in Lakebase — a serverless Postgres that gives the app instant transactional reads and writes alongside the lakehouse.',
        bullets: [
          'Taxonomy Manager and coverage matrix',
          'Search ontology drafts, versions, rollback and audit log',
          'Synced from the governed Delta tables',
        ],
        docUrl: 'https://docs.databricks.com/aws/en/lakebase/index.html',
      },
      {
        slug: 'lakeflow-manage',
        name: 'Lakeflow Spark Declarative Pipelines',
        headline: 'Stale, duplicate and retire signals, computed for you',
        icon: Workflow,
        pitch:
          'The gold lifecycle layer flags stale content, near-duplicate clusters and retirement candidates, so curation starts from a ranked list instead of a hunt.',
        bullets: [
          'Lifecycle and dedup signals in the gold layer',
          'Same definitions behind every count',
          'Re-run on demand with a full refresh',
        ],
        docUrl: 'https://docs.databricks.com/aws/en/dlt/',
      },
      {
        slug: 'apps',
        name: 'Databricks Apps',
        headline: 'The whole hub, running on the platform',
        icon: AppWindow,
        pitch:
          'This entire experience is a Databricks App — secure, governed, and deployed next to your data, so the tool inherits identity, permissions and compute from the platform.',
        bullets: [
          'Runs beside your data, inside your workspace',
          'On-behalf-of-user auth & Unity Catalog permissions',
          'Deployed with Asset Bundles and Lakeflow Jobs',
        ],
        docUrl: 'https://www.databricks.com/product/databricks-apps',
      },
    ],
  },
];

// ===========================================================================
// Feature row (accordion) — reuses the /platform dx-cap styling
// ===========================================================================

function FeatureRow({ feature }: { feature: Feature }) {
  const [open, setOpen] = useState(false);
  const Icon = feature.icon;
  return (
    <div className={`dx-cap ${open ? 'is-open' : ''}`}>
      <button type="button" className="dx-cap-row" onClick={() => setOpen((o) => !o)} aria-expanded={open}>
        <span className="dx-cap-icon">
          <Icon className="size-4" />
        </span>
        <span className="dx-cap-text">
          <span className="dx-cap-name">{feature.headline}</span>
          <span className="dx-cap-product">{feature.name}</span>
        </span>
        <ChevronDown className={`size-3.5 dx-cap-chev ${open ? 'rotate-180' : ''}`} />
      </button>
      {open && (
        <div className="dx-cap-details">
          <p className="dx-cap-pitch">{feature.pitch}</p>
          <ul>
            {feature.bullets.map((b, i) => (
              <li key={i}>{b}</li>
            ))}
          </ul>
          <a href={feature.docUrl} target="_blank" rel="noopener noreferrer" className="dx-cap-doc">
            Learn more <ExternalLink className="size-3" />
          </a>
        </div>
      )}
    </div>
  );
}

// ===========================================================================
// Scene — the capability glyph + the Databricks features that power it
// ===========================================================================

function BandScene({ band }: { band: Band }): ReactElement {
  const Big = band.Icon;
  return (
    <div className="dx-tool-scene">
      <div className="dx-tool-scene-glyph" style={{ background: `color-mix(in srgb, ${band.tint} 14%, var(--card))`, borderColor: `color-mix(in srgb, ${band.tint} 40%, transparent)` }}>
        <Big style={{ width: 40, height: 40, color: band.tint }} strokeWidth={1.75} />
      </div>
      <div className="dx-tool-scene-caption">Powered by</div>
      <div className="dx-tool-scene-pills">
        {band.features.map((f) => {
          const Icon = f.icon;
          return (
            <span key={f.slug} className="dx-tool-pill">
              <span className="dx-tool-pill-icon" style={{ color: band.tint }}>
                <Icon className="size-3.5" />
              </span>
              {f.name}
            </span>
          );
        })}
      </div>
    </div>
  );
}

// ===========================================================================
// Band
// ===========================================================================

function ToolBand({ band, index }: { band: Band; index: number }) {
  return (
    <section className="dx-layer" data-layer-id={band.id} style={{ animationDelay: `${index * 140}ms` }}>
      <div className="dx-layer-scene">
        <BandScene band={band} />
      </div>
      <div className="dx-layer-content">
        <div className="dx-layer-step">{band.step}</div>
        <h2 className="dx-layer-title">{band.title}</h2>
        <div className="dx-layer-tagline">{band.tagline}</div>
        <p className="dx-layer-pitch">{band.pitch}</p>
        <div className="dx-layer-caps">
          {band.features.map((f) => (
            <FeatureRow key={f.slug} feature={f} />
          ))}
        </div>
      </div>
    </section>
  );
}

function FlowConnector() {
  return (
    <div className="dx-flow-connector" aria-hidden>
      <svg viewBox="0 0 24 64" preserveAspectRatio="none">
        <line x1="12" y1="0" x2="12" y2="64" stroke="var(--border)" strokeWidth="1.5" strokeDasharray="3 3" />
        <circle r="3.5" fill="var(--primary)">
          <animateMotion dur="2.8s" repeatCount="indefinite" path="M 12 0 L 12 64" />
          <animate attributeName="opacity" values="0;1;1;0" keyTimes="0;0.1;0.9;1" dur="2.8s" repeatCount="indefinite" />
        </circle>
      </svg>
    </div>
  );
}

// ===========================================================================
// Main
// ===========================================================================

export function ToolView() {
  return (
    <div className="dx-platform">
      <div className="dx-platform-inner">
        <header className="dx-hero">
          <div className="dx-hero-eyebrow">Knowledge Intelligence Hub</div>
          <h1 className="dx-hero-title">Your firm&apos;s knowledge, working for you.</h1>
          <p className="dx-hero-sub">
            Capture once, sanitize with AI, discover what&apos;s relevant, and ask across it
            all — every capability built on the Databricks Data Intelligence Platform, so
            your knowledge stays governed and your people get answers.
          </p>
        </header>

        {BANDS.map((band, i) => (
          <div key={band.id}>
            <ToolBand band={band} index={i} />
            {i < BANDS.length - 1 && <FlowConnector />}
          </div>
        ))}

        <footer className="dx-closing">
          <div className="dx-closing-rule" aria-hidden />
          <p className="dx-closing-text">
            <strong>One tool. One governed source of truth for your firm&apos;s IP.</strong>
            <br />
            Unity Catalog, Mosaic AI, Vector Search, Genie, Lakebase and Databricks Apps — the
            hub is the platform, put to work for knowledge reuse.
          </p>
        </footer>
      </div>
    </div>
  );
}
