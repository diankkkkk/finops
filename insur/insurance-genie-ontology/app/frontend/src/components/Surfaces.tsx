/** The remaining ontology surfaces: domains, metric views, Pages, Genie A/B, trust, scorecard. */
import { useEffect, useState, type ReactNode } from "react";
import {
  AbPayload, DomainsPayload, LinksPayload, MetricView, Page, ScorecardPayload, pct, post, useApi,
} from "../api";
import { CacheBadge, Card, Empty, ErrorState, Loading, ScopeNote, Sql } from "./Common";
import { Yaml } from "./Yaml";
import { SqlCode } from "./Sql";
import { Markdown } from "./Markdown";

/* ------------------------------------------------------------------ domains (O7/O8/O9) */

// Friendly label for an information_schema table_type.
const assetTypeLabel = (t: string) => {
  const u = (t || "").toUpperCase();
  if (u === "METRIC_VIEW") return "metric view";
  if (u === "VIEW") return "view";
  if (u === "MANAGED" || u === "EXTERNAL" || u === "TABLE") return "table";
  return (t || "table").toLowerCase();
};

/** Collapsible drill-down of the actual assets carrying a domain/subdomain tag — name + type. */
function AssetList({ assets }: { assets: { name: string; type: string }[] }) {
  if (!assets?.length) return null;
  return (
    <details style={{ marginTop: 8 }}>
      <summary className="small" style={{ cursor: "pointer", fontWeight: 600, color: "var(--nw-blue)" }}>
        Show the {assets.length} tagged {assets.length === 1 ? "asset" : "assets"}
      </summary>
      <table className="data" style={{ marginTop: 8 }}>
        <thead><tr><th>Asset</th><th>Type</th></tr></thead>
        <tbody>
          {assets.map((a) => (
            <tr key={a.name}>
              <td className="mono">{a.name}</td>
              <td><span className="pill neutral">{assetTypeLabel(a.type)}</span></td>
            </tr>
          ))}
        </tbody>
      </table>
    </details>
  );
}

export function Domains() {
  const { data, loading, error, reload } = useApi<DomainsPayload>("/api/domains");
  if (loading) return <Card title="Domains"><Loading /></Card>;
  if (error) return <Card title="Domains"><ErrorState error={error} onRetry={reload} /></Card>;
  if (!data) return <Card title="Domains"><Empty what="domains" /></Card>;

  const parent = data.nodes.find((n) => n.kind === "domain");
  const subs = data.nodes.filter((n) => n.kind === "subdomain");

  return (
    <>
      <Card
        title="Domains and subdomains"
        lede="A domain is what scopes an agent from every table in the workspace down to the handful that
              belong to a business area. This tree is read live from the account."
        right={<CacheBadge data={data} />}
      >
        {parent && (
          <div style={{
            border: "1px solid var(--nw-line)", borderRadius: 10, padding: 14,
            background: "var(--nw-blue-soft)",
          }}>
            <div style={{ display: "flex", gap: 10, alignItems: "center", flexWrap: "wrap" }}>
              <span className="pill neutral">domain</span>
              <strong className="mono" style={{ fontSize: 15 }}>{parent.tag_key}</strong>
              {parent.published === false
                ? <span className="pill warn">draft — visible only to curators</span>
                : <span className="pill ok">published</span>}
              <span className="pill neutral">{parent.asset_count} assets</span>
            </div>
            <p className="small muted" style={{ margin: "8px 0 0" }}>
              {parent.subtitle} — <strong>shared with other Acme Mutual demos.</strong> This project treats
              it as read-only: another team owns its title and description.
            </p>
            <AssetList assets={parent.assets} />
          </div>
        )}

        <div style={{ marginTop: 14, marginLeft: 22, borderLeft: "2px solid var(--nw-line)", paddingLeft: 18 }}>
          {subs.map((s) => (
            <div key={s.tag_key} style={{
              border: "1px solid var(--nw-line)", borderRadius: 8, padding: 12, marginBottom: 10,
            }}>
              <div style={{ display: "flex", gap: 10, alignItems: "center", flexWrap: "wrap" }}>
                <span className="pill neutral">subdomain</span>
                <strong className="mono">{s.tag_key}</strong>
                {!s.provisioned
                  ? <span className="pill bad">not yet provisioned</span>
                  : s.published === false
                    ? <span className="pill warn">draft</span>
                    : <span className="pill ok">published</span>}
                <span className="pill neutral">{s.asset_count} assets</span>
              </div>
              <p className="small muted" style={{ margin: "6px 0 0" }}>{s.subtitle}</p>
              <AssetList assets={s.assets} />
            </div>
          ))}
        </div>

        <p style={{
          marginTop: 18, padding: "12px 16px", background: "var(--nw-blue-soft)",
          border: "1px solid var(--nw-line)", borderRadius: 8, fontSize: 13.5, maxWidth: "82ch",
        }}>
          <strong>The mechanic worth knowing:</strong> {data.tag_independence_note}
        </p>
        {data.account_domain_count && (
          <ScopeNote>
            This account holds {data.account_domain_count} domains and subdomains against a combined cap
            of 1000 — domains are an account-level resource shared by every demo here.
          </ScopeNote>
        )}
      </Card>
    </>
  );
}

/* ------------------------------------------------------------------ metric views (O3/O4) */

export function MetricViews() {
  const { data, loading, error, reload } =
    useApi<{ views: MetricView[]; error?: string | null; note?: string }>("/api/metric-views");
  const [open, setOpen] = useState<string | null>(null);
  const { data: links } = useApi<LinksPayload>("/api/links");

  if (loading) return <Card title="Metric views"><Loading /></Card>;
  if (error) return <Card title="Metric views"><ErrorState error={error} onRetry={reload} /></Card>;
  const views = data?.views ?? [];
  if (!views.length) return <Card title="Metric views"><Empty what="metric views" /></Card>;

  const active = views.find((v) => v.table_name === open);

  return (
    <>
      <Card
        title="Metric views — the governed KPI layer"
        lede="Six loss-ratio bases as named measures, and deliberately no bare `loss_ratio`. Select a row to see its YAML.">
        <table className="data">
          <thead>
            <tr>
              <th>Metric view</th><th>Trust</th>
              <th className="num">Measures</th><th className="num">Synonyms</th><th></th>
            </tr>
          </thead>
          <tbody>
            {views.map((v) => (
              <tr key={v.table_name} onClick={() => setOpen(v.table_name === open ? null : v.table_name)}
                  aria-selected={v.table_name === open}
                  style={{ cursor: "pointer" }}>
                <td className="mono">
                  <strong>{v.table_name}</strong>
                  {links?.explore_base && !links.error && (
                    <a href={`${links.explore_base}/${encodeURIComponent(v.table_name)}`} target="_blank"
                       rel="noreferrer noopener" title="Open in Catalog Explorer"
                       onClick={(e) => e.stopPropagation()}
                       style={{ marginLeft: 8, color: "var(--nw-blue)", textDecoration: "none" }}>↗</a>
                  )}
                </td>
                <td>{v.certification === "certified"
                  ? <span className="pill ok">certified</span>
                  : v.certification === "deprecated"
                    ? <span className="pill warn">deprecated</span>
                    : <span className="pill neutral">—</span>}</td>
                <td className="num">{v.measure_count}</td>
                <td className="num">{v.synonym_count}</td>
                <td className="num" style={{ color: "var(--nw-blue)", fontWeight: 700, whiteSpace: "nowrap" }}>
                  {v.table_name === open ? "hide ▲" : "view YAML ▸"}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        {data?.note && <ScopeNote>{data.note}</ScopeNote>}
      </Card>

      {active && (
        <Card title={`${active.table_name} — the semantic layer itself`}
              lede="This YAML is the definition every consumer reads: Genie, the dashboard, and any
                    external BI tool pointed at it.">
          <Yaml text={active.yaml ?? ""} />
        </Card>
      )}
    </>
  );
}

/* ------------------------------------------------------------------ Pages (O10-O12) */

export function Pages() {
  const { data, loading, error, reload } =
    useApi<{ pages: Page[]; count: number; authoring_note: string; error?: string | null }>("/api/pages");
  const [open, setOpen] = useState<string | null>(null);

  if (loading) return <Card title="Pages"><Loading /></Card>;
  if (error) return <Card title="Pages"><ErrorState error={error} onRetry={reload} /></Card>;
  const pages = data?.pages ?? [];
  if (!pages.length) return <Card title="Pages"><Empty what="Pages" /></Card>;

  const active = pages.find((p) => p.term === open);

  return (
    <>
      <Card
        title={`Pages — ${data?.count} governed definitions`}
        lede="A Page is the authoritative definition of a business concept. When Genie One answers a question
              involving one, it uses the Page's definition over anything it inferred, and cites it — so
              the reader can check the reasoning rather than trust the number."
      >
        <div style={{ display: "flex", flexWrap: "wrap", gap: 8 }}>
          {pages.map((p) => (
            <button key={p.term} className="ghost" aria-pressed={p.term === open}
                    onClick={() => setOpen(p.term === open ? null : p.term)}>
              {p.term}
            </button>
          ))}
        </div>
        {data?.authoring_note && <ScopeNote>{data.authoring_note}</ScopeNote>}
      </Card>

      {active && (
        <Card title={active.term}>
          <div style={{ display: "flex", gap: 8, flexWrap: "wrap", marginBottom: 12 }}>
            <span className="pill neutral mono">{active.subdomain_tag}</span>
            {active.synonyms?.map((s) => <span key={s} className="pill neutral">{s}</span>)}
          </div>
          <p style={{ fontWeight: 600, maxWidth: "80ch", fontSize: 15 }}>{active.description}</p>
          {/* No inner scroll region: the definition flows at full height and the browser page scrolls. */}
          <div style={{ borderTop: "1px solid var(--nw-line)", paddingTop: 12, maxWidth: "84ch" }}>
            <Markdown text={active.body_md} />
          </div>
          {!!active.related_assets?.length && (
            <div style={{ marginTop: 12 }}>
              <div className="kpi-label">Related assets</div>
              <div style={{ display: "flex", gap: 6, flexWrap: "wrap", marginTop: 4 }}>
                {active.related_assets.map((a) => (
                  <span key={a} className="pill neutral mono">{a}</span>
                ))}
              </div>
            </div>
          )}
        </Card>
      )}
    </>
  );
}

/* ------------------------------------------------------------------ Genie A/B (O13-O17) */

/** Highlight ONLY the sentence that states the loss-ratio number — green on the governed side,
 *  red on the ungoverned side — leaving the rest of the agent's prose as plain text. The verdict
 *  pill reinforces it in words so color is never the sole signal. */
function highlightLossRatioSentence(prose: string, governed: boolean): ReactNode {
  if (!prose) return prose;
  // Genie emits the key terms wrapped in **double asterisks** — the figures, the line of business, the
  // basis. We color exactly those bold spans: green on the governed side, red on the ungoverned one.
  // This is the reliable signal (always present in Genie's prose) and far cleaner than guessing which
  // whole sentence to tint. Everything outside the stars stays plain. A leading ✓/✗ keeps the meaning
  // from resting on color alone.
  const col = governed ? "var(--v-correct)" : "var(--v-wrong)";
  const bg = `color-mix(in srgb, ${governed ? "var(--nw-green)" : "var(--nw-red)"} 20%, transparent)`;
  const parts = prose.split(/(\*\*[^*]+\*\*)/g);   // keep the delimited bold chunks
  let firstBold = true;
  return parts.map((p, i) => {
    const m = p.match(/^\*\*([^*]+)\*\*$/);
    if (!m) return <span key={i}>{p}</span>;
    const mark = (
      <mark key={i} style={{ background: bg, color: col, fontWeight: 700,
                             padding: "1px 5px", borderRadius: 4 }}>
        {firstBold ? (governed ? "✓ " : "✗ ") : ""}{m[1]}
      </mark>
    );
    firstBold = false;
    return mark;
  });
}

/** "Open in Databricks" for one Genie Agent; renders nothing until its URL is known. */
function AgentLink({ url }: { url?: string }) {
  if (!url) return null;
  return (
    <a href={url} target="_blank" rel="noreferrer noopener" className="small"
       title="Open this Genie Agent in the workspace"
       style={{ color: "var(--nw-blue)", fontWeight: 600, textDecoration: "none" }}>
      Open in Databricks ↗
    </a>
  );
}

export function GenieAb() {
  const { data: links } = useApi<LinksPayload>("/api/links");
  const [result, setResult] = useState<AbPayload | null>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [question, setQuestion] = useState(
    "What was our loss ratio for Commercial General Liability, accident year 2025?");

  // On mount, pull a pre-run result instantly (it's warmed at app startup). Never blocks: cached_only
  // returns immediately whether or not a run exists. A live Genie round-trip is ~15s, so showing the
  // last real run on arrival keeps the demo quick; "Run live" re-executes for anyone who wants proof.
  useEffect(() => {
    post<AbPayload>("/api/genie/ab", { question, cached_only: true })
      .then((r) => { if (!r.pending) setResult(r); })
      .catch(() => {});
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  const run = async (force = true) => {
    setBusy(true); setErr(null);
    try {
      setResult(await post<AbPayload>("/api/genie/ab", { question, force }));
    } catch (e) { setErr(String((e as Error)?.message ?? e)); }
    finally { setBusy(false); }
  };

  const Side = ({ a, governed }: { a: AbPayload["governed"]; governed: boolean }) => (
    <div style={{
      border: `1px solid color-mix(in srgb, ${governed ? "var(--nw-green)" : "var(--nw-red)"} 35%, transparent)`,
      borderRadius: 10, padding: 14,
      background: `color-mix(in srgb, ${governed ? "var(--nw-green)" : "var(--nw-red)"} 5%, transparent)`,
    }}>
      <div style={{ display: "flex", gap: 8, alignItems: "center", flexWrap: "wrap" }}>
        <span className={`pill ${governed ? "ok" : "bad"}`}>
          {governed ? "ontology-backed" : "no semantics"}
        </span>
        <strong className="small">{a.agent}</strong>
        {a.elapsed_ms && <span className="pill neutral">{(a.elapsed_ms / 1000).toFixed(1)}s</span>}
        <AgentLink url={links?.agents?.find((x) => x.title === a.agent)?.url} />
      </div>
      {a.error
        ? <div className="state err" style={{ marginTop: 10 }}>{a.error}</div>
        : <p style={{ fontSize: 14, marginTop: 10, whiteSpace: "pre-wrap", lineHeight: 1.55 }}>
            {highlightLossRatioSentence(a.prose ?? "", governed)}
          </p>}
      {!!a.citations?.length && (
        <div style={{ marginTop: 8 }}>
          <div className="kpi-label">Citations</div>
          {a.citations.map((c, i) => (
            <span key={i} className="pill ok" style={{ marginRight: 6 }}>
              Page: {c.title}
            </span>
          ))}
        </div>
      )}
      {!a.citations?.length && !a.error && (
        <span className="pill neutral" style={{ marginTop: 8 }}>Agents do not return Page citations yet</span>
      )}
      <Sql sql={a.sql} label="SQL the agent generated" />
    </div>
  );

  return (
    <>
      <Card
        title="Same question, two agents"
        lede="One agent reads the governed ontology. The other reads the same data through deliberately
              ungoverned tables — cryptic column names, no comments, no metric views, no instructions.
              Both answers, and both queries, are shown in full. The governed agent reaches the right basis
              from the rule written into its instructions, its curated example queries (this exact question is
              one of them) and the metric view, not by looking up a Page: the source it cites is that example
              query. Page citations are a Genie One feature, and Genie Agents do not return them yet."
      >
        <div style={{ display: "flex", gap: 8, flexWrap: "wrap", alignItems: "center" }}>
          <input value={question} onChange={(e) => setQuestion(e.target.value)}
                 style={{
                   flex: 1, minWidth: 320, padding: "9px 12px", fontSize: 14,
                   border: "1px solid var(--nw-line)", borderRadius: 8,
                   background: "var(--nw-surface)", color: "var(--nw-ink)",
                 }} />
          <button className="primary" onClick={() => run(true)} disabled={busy}>
            {busy ? "Asking both…" : result ? "Run live ↻" : "Ask both agents"}
          </button>
        </div>
        {result?.cached && !busy && (
          <div className="small muted" style={{ marginTop: 8 }}>
            Showing the last live run{result.ran_at_seconds !== undefined ? ` (${result.ran_at_seconds}s ago)` : ""}
            {" "}for instant display. A fresh Genie round-trip takes ~15s — press <strong>Run live ↻</strong> to re-execute.
          </div>
        )}
        {busy && <div style={{ marginTop: 14 }}><Loading rows={3} label="Genie is answering live — ~15s, asked concurrently so neither answer can influence the other…" /></div>}
        {err && <div style={{ marginTop: 14 }}><ErrorState error={err} onRetry={() => run(true)} /></div>}
      </Card>

      {result && (
        <>
          <div className="grid two">
            <Side a={result.governed} governed />
            <Side a={result.ungoverned} governed={false} />
          </div>
          <Card title="What to look for">
            <ul style={{ fontSize: 13.5, paddingLeft: 20, maxWidth: "84ch" }}>
              {result.what_to_look_for.map((w, i) => <li key={i} style={{ marginBottom: 6 }}>{w}</li>)}
            </ul>
          </Card>
        </>
      )}
    </>
  );
}

/* ------------------------------------------------------------------ trust (O5/O6/O19) */

export function Trust() {
  const { data, loading, error, reload } = useApi<any>("/api/trust");
  if (loading) return <Card title="Trust and governance"><Loading /></Card>;
  if (error) return <Card title="Trust and governance"><ErrorState error={error} onRetry={reload} /></Card>;

  return (
    <>
      <Card title="Certified versus deprecated — ask both, get different answers"
            lede="Two objects in the same schema both answer “loss ratio for Commercial General Liability,
                  2025” — and they disagree. The ANSWER column is the whole point: without a trust signal,
                  an agent has no way to tell the right source from the plausible-looking wrong one.">
        <table className="data">
          <thead><tr>
            <th>Source</th><th>Trust signal</th>
            <th className="num">Loss ratio it returns</th><th>Verdict</th>
          </tr></thead>
          <tbody>
            {(data?.deprecated_vs_certified ?? []).map((r: any) => {
              const good = r.status === "certified";
              return (
                <tr key={r.source}>
                  <td className="mono">{r.source}</td>
                  <td>{good
                    ? <span className="pill ok">certified</span>
                    : <span className="pill warn">deprecated</span>}</td>
                  <td className="num" style={{ fontWeight: 700,
                       color: good ? "var(--v-correct)" : "var(--v-wrong)" }}>{pct(r.value)}</td>
                  <td>{good
                    ? <span className="pill ok">correct — ultimate basis</span>
                    : <span className="pill bad">wrong — paid ÷ written premium</span>}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
        <ScopeNote>
          Certification is what points Genie at the first row and away from the second. Remove it and
          both are just two tables with plausible names and confident numbers.
        </ScopeNote>
      </Card>

      <Card title="Certification across the schema">
        <table className="data">
          <thead><tr><th>Asset</th><th>Status</th></tr></thead>
          <tbody>
            {(data?.certification ?? []).map((r: any) => (
              <tr key={r.table_name}>
                <td className="mono">{r.table_name}</td>
                <td>{r.status === "certified"
                  ? <span className="pill ok">certified</span>
                  : <span className="pill warn">deprecated</span>}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </Card>

      <Card title="Does governance survive the AI layer?"
            lede="The question that decides whether any of this is deployable at a regulated carrier.">
        <table className="data">
          <thead><tr><th>Function</th><th>Definition</th></tr></thead>
          <tbody>
            {(data?.abac_functions ?? []).map((r: any) => (
              <tr key={r.routine_name}>
                <td className="mono"><strong>{r.routine_name}</strong></td>
                <td><SqlCode sql={r.routine_definition} /></td>
              </tr>
            ))}
          </tbody>
        </table>
        {data?.abac_note && <ScopeNote>{data.abac_note}</ScopeNote>}
      </Card>
    </>
  );
}

/* ------------------------------------------------------------------ scorecard (O16) */

export function Scorecard() {
  const { data, loading, error, reload } = useApi<ScorecardPayload>("/api/scorecard");
  if (loading) return <Card title="Ontology health"><Loading rows={6} /></Card>;
  if (error) return <Card title="Ontology health"><ErrorState error={error} onRetry={reload} /></Card>;
  if (!data) return <Card title="Ontology health"><Empty what="scorecard data" /></Card>;

  const v = data.validation;
  return (
    <>
      <Card title="Ontology health" lede="Counted from the workspace, not from intent."
            right={<CacheBadge data={data} />}>
        <div className="grid three" style={{ marginBottom: 18 }}>
          <div>
            <div className="kpi-label">Components with a live artifact</div>
            <div className="kpi">{data.present}<span className="muted" style={{ fontSize: 20 }}>/{data.total}</span></div>
          </div>
          <div>
            <div className="kpi-label">Data validation</div>
            <div className="kpi" style={{ color: v.failed ? "var(--v-partial)" : "var(--v-correct)" }}>
              {v.passed}<span className="muted" style={{ fontSize: 20 }}>/{v.passed + v.failed}</span>
            </div>
            <div className="small muted">actuarial plausibility gate</div>
          </div>
          <div>
            <div className="kpi-label">Failing checks</div>
            <div className="kpi" style={{ color: v.failed ? "var(--v-wrong)" : "var(--v-correct)" }}>
              {v.failed}
            </div>
            <div className="small muted">published, not hidden</div>
          </div>
        </div>

        <table className="data">
          <thead><tr><th>ID</th><th>Component</th><th className="num">Evidence</th><th>Status</th></tr></thead>
          <tbody>
            {data.components.map((c) => (
              <tr key={c.id}>
                <td className="mono">{c.id}</td>
                <td>{c.name}</td>
                <td className="num">{c.count ?? "—"}</td>
                <td>{c.status === "present" ? <span className="pill ok">present</span>
                   : c.status === "missing" ? <span className="pill bad">missing</span>
                   : <span className="pill neutral">not countable</span>}</td>
              </tr>
            ))}
          </tbody>
        </table>
        <ScopeNote>
          Components marked “not countable” are real but cannot be counted from system tables — Genie One,
          lineage, verified answers and the dashboard. They are shown as unknown rather than asserted.
        </ScopeNote>
      </Card>

      {!!v.failures?.length && (
        <Card title="Failing validation checks"
              lede="Shown deliberately. A demo arguing for trustworthy AI does not hide its own failing checks.">
          <table className="data">
            <thead><tr><th>Check</th><th>Detail</th><th>Expected</th></tr></thead>
            <tbody>
              {v.failures.map((f: any) => (
                <tr key={f.check_name}>
                  <td className="mono">{f.check_name}</td>
                  <td className="small">{f.detail}</td>
                  <td className="small muted">{f.expected_range}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </Card>
      )}
    </>
  );
}
