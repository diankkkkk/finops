/** Background / reference tab.
 *
 * For someone new to insurance OR to Databricks semantics. Two halves:
 *   1. Architecture, bottom to top — the real artifacts of THIS build, from raw tables up to the
 *      Genie Agents and BI tools that consume them, with the relationships between layers spelled out.
 *   2. Glossary — every insurance term/acronym used in the app (live from the governed Pages), plus a
 *      short platform-terms glossary (metric view, domain, Page, certification, Genie Agent…).
 *
 * It's reference material, so it sits last in the tab order; the 5-10 minute spine never needs it, but
 * a newcomer can read it to decode everything else.
 */
import { Page, useApi } from "../api";
import { Card, ErrorState, Loading } from "./Common";
import { DetailedArchitecture } from "./Architecture";

/* ------------------------------------------------------------------ architecture, bottom-up */

type Layer = {
  tier: string; tone: "consumer" | "trust" | "domain" | "page" | "metric" | "meta" | "silver" | "bronze";
  what: string; items: string; rel: string;
};

// Read bottom (data) to top (consumers). `rel` explains how this layer relates to the one below it.
const LAYERS: Layer[] = [
  { tier: "Consumers", tone: "consumer",
    what: "Who asks the questions",
    items: "Genie One · 5 Genie Agents (Underwriting, Claims, Actuarial, Catastrophe, + a raw control) · Power BI / Tableau · the AI/BI dashboard",
    rel: "All of them read the SAME governed meaning below — so an AI answer and a dashboard can't disagree." },
  { tier: "Trust signals", tone: "trust",
    what: "What the org vouches for",
    items: "certification (mv_loss_ratio ✓) · deprecation (loss_ratio_v1 ✗) · ABAC column masks + row filters",
    rel: "Tells Genie which asset to believe when two look equally plausible." },
  { tier: "Domains & subdomains", tone: "domain",
    what: "How assets are organized",
    items: "Acme Mutual ▸ P&C Underwriting · P&C Claims · P&C Actuarial · P&C Reinsurance",
    rel: "Scopes an agent to the right handful of assets instead of every table in the workspace. Built on governed tags." },
  { tier: "Pages", tone: "page",
    what: "What each term means",
    items: "27 governed definitions — Loss Ratio, Accident Year, IBNR, LDF… each with synonyms + related assets",
    rel: "The authoritative definition Genie One cites. Points down at the metric views and tables that implement it." },
  { tier: "Metric views", tone: "metric",
    what: "The governed KPIs",
    items: "mv_loss_ratio · mv_underwriting_performance · mv_claims_performance · mv_reserve_development · mv_combined_ratio",
    rel: "Define KPIs once in YAML (6 loss-ratio bases as named measures) so every consumer computes them identically. Built on the gold facts." },
  { tier: "Table metadata", tone: "meta",
    what: "Relationships & descriptions",
    items: "column comments on every field · PRIMARY/FOREIGN KEY constraints · certified lineage",
    rel: "Lets Genie join correctly and know what inc_loss_amt vs pd_loss_amt mean, without guessing." },
  { tier: "Gold (modeled)", tone: "silver",
    what: "Analytics-ready facts & dims",
    items: "gld_fact_underwriting_result_monthly · gld_fact_loss_transaction · gld_fact_loss_triangle · gld_dim_* ",
    rel: "Premium and losses pre-aligned on one grain, with accident-year and calendar-year columns side by side." },
  { tier: "Silver (cleaned)", tone: "silver",
    what: "Conformed, pro-rated",
    items: "slv_exposure_earned (policy-term × month) · slv_claim · slv_claim_transaction",
    rel: "Earned premium & exposure pro-rated by actual days; claims carry both accident and transaction dates." },
  { tier: "Bronze (raw)", tone: "bronze",
    what: "Generated source data",
    items: "brz_policy_term · brz_claim · brz_claim_transaction  —  plus the raw_-prefixed tables, the ungoverned twin",
    rel: "~120K synthetic policy terms across 4 lines of business, 2022–2026, from frequency × severity × development." },
];

const toneBg = (t: Layer["tone"]) => ({
  consumer: "color-mix(in srgb, var(--nw-blue) 16%, var(--nw-surface))",
  trust:    "color-mix(in srgb, var(--nw-green) 13%, var(--nw-surface))",
  domain:   "color-mix(in srgb, var(--nw-blue) 10%, var(--nw-surface))",
  page:     "color-mix(in srgb, #9f7aea 14%, var(--nw-surface))",
  metric:   "color-mix(in srgb, var(--nw-green) 10%, var(--nw-surface))",
  meta:     "color-mix(in srgb, var(--nw-amber) 11%, var(--nw-surface))",
  silver:   "color-mix(in srgb, var(--nw-muted) 10%, var(--nw-surface))",
  bronze:   "color-mix(in srgb, var(--nw-muted) 16%, var(--nw-surface))",
}[t]);

function Architecture() {
  return (
    <div>
      <p className="small muted" style={{ marginTop: 0, marginBottom: 14, maxWidth: "82ch" }}>
        Read bottom to top. Each layer adds meaning on top of the one below it; by the time a question
        reaches the consumers at the top, the data has a governed, documented, trusted definition. This
        is the actual stack of this app, with real object names.
      </p>
      <div style={{ display: "flex", flexDirection: "column", gap: 0 }}>
        {LAYERS.map((l, i) => (
          <div key={l.tier}>
            {i > 0 && (
              <div aria-hidden style={{ textAlign: "center", color: "var(--nw-muted)", lineHeight: 1, margin: "3px 0" }}>▲</div>
            )}
            <div style={{
              background: toneBg(l.tone), border: "1px solid var(--nw-line)", borderRadius: 10,
              padding: "12px 16px", display: "grid", gridTemplateColumns: "180px 1fr", gap: 14,
            }} className="arch-row">
              <div>
                <div style={{ fontWeight: 700, fontSize: 14.5 }}>{l.tier}</div>
                <div className="small muted">{l.what}</div>
              </div>
              <div>
                <div className="mono small" style={{ marginBottom: 4 }}>{l.items}</div>
                <div className="small muted">{l.rel}</div>
              </div>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}

/* ------------------------------------------------------------------ platform terms (static) */

const PLATFORM_TERMS: [string, string][] = [
  ["Genie Ontology", "The governed meaning layer Genie reads: your written-down definitions plus context it infers, under one governance model."],
  ["Metric view", "A Unity Catalog object that defines a KPI once in YAML (e.g. loss ratio), so every tool computes it the same way."],
  ["Measure", "A named calculation inside a metric view, queried with MEASURE(). Here, each loss-ratio basis is its own measure."],
  ["Domain / subdomain", "An organizing layer that groups data assets by business area, built on governed tags, so an agent searches the right assets."],
  ["Page", "A governed, authoritative definition of a business term that Genie One cites in its answers."],
  ["Certification / deprecation", "Trust signals: a tag marking an asset as vouched-for (certified) or outdated (deprecated), which steers Genie."],
  ["Genie Agent", "A curated natural-language interface over a specific set of data, with instructions and example queries."],
  ["Genie One", "The single business-user entry point for asking questions across governed data in plain English."],
  ["ABAC", "Attribute-based access control — row filters and column masks that enforce per-user permissions, even through the AI."],
  ["Metric: PK / FK", "Primary- and foreign-key constraints that record how tables relate, so joins are correct and not guessed."],
  ["Loss triangle", "A table of losses by accident period and development age — how actuaries watch claims mature over time."],
  ["Chain-ladder", "The standard method to project today's losses to their ultimate value using historical development factors."],
];

/* ------------------------------------------------------------------ the tab */

export default function Background() {
  const { data, loading, error, reload } =
    useApi<{ pages: Page[]; count: number }>("/api/pages");

  const pages = (data?.pages ?? []).slice().sort((a, b) => a.term.localeCompare(b.term));

  return (
    <>
      <Card
        title="Architecture — bottom to top"
        lede="How the whole demo is built, from raw tables up to the Genie Agents and BI tools that read them.">
        <Architecture />
      </Card>

      <DetailedArchitecture />

      <Card
        title="Insurance terms & acronyms"
        lede="Every business term the app uses, in plain language — these are the live governed Pages, acronyms included.">
        {loading && <Loading rows={6} />}
        {error && <ErrorState error={error} onRetry={reload} />}
        {!loading && !error && (
          <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 12 }} className="gloss-grid">
            {pages.map((p) => (
              <div key={p.term} style={{
                border: "1px solid var(--nw-line)", borderRadius: 8, padding: "11px 13px",
                background: "var(--nw-surface)",
              }}>
                <div style={{ display: "flex", alignItems: "baseline", gap: 8, flexWrap: "wrap" }}>
                  <strong style={{ fontSize: 14.5 }}>{p.term}</strong>
                  {Array.isArray(p.synonyms) && p.synonyms.slice(0, 4).map((s) => (
                    <span key={s} className="pill neutral" style={{ fontSize: 11 }}>{s}</span>
                  ))}
                </div>
                <div className="small muted" style={{ marginTop: 5 }}>{p.description}</div>
              </div>
            ))}
          </div>
        )}
      </Card>

      <Card
        title="Platform & ontology terms"
        lede="The Databricks and semantic-layer words used throughout the app.">
        <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 12 }} className="gloss-grid">
          {PLATFORM_TERMS.map(([t, d]) => (
            <div key={t} style={{
              border: "1px solid var(--nw-line)", borderRadius: 8, padding: "11px 13px",
              background: "var(--nw-surface)",
            }}>
              <strong style={{ fontSize: 14.5 }}>{t}</strong>
              <div className="small muted" style={{ marginTop: 5 }}>{d}</div>
            </div>
          ))}
        </div>
      </Card>
    </>
  );
}
