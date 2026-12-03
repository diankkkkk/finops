"use client";

/**
 * Connect-AI surface — formerly hosted Claude Desktop / Cursor config
 * snippets and live MCP endpoint hand-out. Both removed because Databricks
 * Apps' OAuth gateway requires audience-specific tokens that mcp-remote
 * (the most common external-MCP-client proxy) can't currently obtain —
 * Databricks OIDC doesn't yet support OAuth Dynamic Client Registration
 * (RFC 7591), and Apps doesn't accept workspace `all-apis` tokens.
 *
 * For now the page reframes the AI-integration story honestly: MCP exists
 * as a platform primitive, the Helix tools (Genie + Vector Search + UC
 * functions) ARE exposed as MCP tools through workspace-managed servers,
 * but the "paste this JSON into Claude Desktop and go" beat is parked
 * until the platform's external-OAuth story lands.
 *
 * In-workspace agents (notebook agents, Databricks-native AI surfaces,
 * the Helix dock) still call these tools today — that's the surface we
 * lead with.
 */

import { Bot, Database, MessageSquare, Search, Sparkles, Wrench } from "lucide-react";
import { ModulePage, SectionCard } from "@/components/helix/module-page";
import { WhyDatabricks } from "@/components/helix/why-databricks";
import { BrandedText } from "@/components/helix/branded-text";
import { USE_CASES } from "@/lib/use-cases";
import { METRIC_VIEWS } from "@/lib/metric-views";

const SAMPLE_QUESTIONS = [
  {
    title: "Cross-source synthesis",
    text:
      "What are the top S&P 500 companies in renewable energy, and what does Helix research say about how IRA policy uncertainty is affecting them?",
    why:
      "Calls Genie (equity sectors) + semantic search (research notes) in a single agent turn.",
  },
  {
    title: "Time-series question",
    text:
      "Is the 10Y-2Y Treasury spread currently inverted, and what's Helix's view on what un-inversion implies for recession proximity?",
    why: "Calls Genie (FRED time series) + semantic search (yield curve research note).",
  },
  {
    title: "Multi-step stress reasoning",
    text:
      "How do JPMorgan and Bank of America's net income trends look over the past 8 quarters, and what does Helix say about CRE exposure under the 2026 DFAST scenarios?",
    why: "Calls Genie (bank financials) + semantic search (DFAST research note) + reasoning.",
  },
];

export default function ConnectAiPage() {
  return (
    <ModulePage
      breadcrumb={[{ label: "Developer", href: "/developer" }, { label: "AI integration" }]}
      title="AI integration"
      blurb="Every Helix surface — datasets, governed metrics, Genie spaces, semantic search — is also an agent tool. In-workspace AI surfaces call these tools today; external agent integration follows when the platform's OAuth flow supports it."
      toolbar={<WhyDatabricks sectionId="connect-ai" />}
    >
      <div className="grid grid-cols-1 lg:grid-cols-[1fr_320px] gap-5">
        <div className="space-y-5 min-w-0">
          <SectionCard title={<BrandedText>Managed MCP tools</BrandedText>}>
            <p className="text-[12.5px] text-slate-600 mb-4 leading-relaxed">
              Databricks exposes <strong>Vector Search</strong> indexes and
              registered <strong>Unity Catalog functions</strong> as managed
              MCP endpoints. In-workspace agents (the Helix dock, notebook
              agents, LangChain / LangGraph runtimes) call them as tools
              today, all gated by the same UC grants as SQL access.
            </p>
            <ul className="divide-y divide-slate-100 border border-slate-200 rounded-md overflow-hidden">
              <ToolRow
                icon={<Search className="h-4 w-4 text-emerald-600" />}
                title="Vector Search MCP"
                count={1}
                description="Semantic search over the analyst-notes corpus (50 notes, refreshed via change-data-feed). Callable as an agent tool."
              />
              <ToolRow
                icon={<Wrench className="h-4 w-4 text-slate-500" />}
                title="UC Functions MCP"
                count={1}
                description="search_notes() is the canonical UDF that wraps the vector index. Agents call it as a tool; Genie can call it from inside the SQL surface."
              />
            </ul>
            <p className="mt-3 text-[11px] text-slate-500 italic">
              External MCP clients (Claude Desktop, Cursor) land when the
              Databricks Apps OAuth surface supports Dynamic Client
              Registration — the discovery flow those clients depend on.
            </p>
          </SectionCard>

          <SectionCard title={<BrandedText>Genie spaces — REST, not MCP</BrandedText>}>
            <p className="text-[12.5px] text-slate-600 leading-relaxed">
              Genie spaces are <strong>not</strong> a managed MCP surface for
              Built-on Databricks. They're consumed via the{" "}
              <strong>Genie Conversation API</strong> — a REST surface the
              publisher calls from server-side code. The{" "}
              <a
                className="text-[color:var(--brand-topbar)] hover:underline"
                href="/genie"
              >
                /genie
              </a>{" "}
              page in this app is that pattern: a publisher-branded chat UI on
              top of the Conversation API, with the curated content (instructions,
              certified Q→SQL, joins, benchmarks) visible to the user.
            </p>
            <ul className="mt-3 divide-y divide-slate-100 border border-slate-200 rounded-md overflow-hidden">
              <ToolRow
                icon={<MessageSquare className="h-4 w-4 text-[color:var(--brand-topbar)]" />}
                title="Genie spaces (via Conversation API)"
                count={USE_CASES.length}
                description="Natural-language Q&A grounded on the publisher's curation. Reachable from the /genie page in this app; not MCP-callable for built-on."
              />
              <ToolRow
                icon={<Database className="h-4 w-4 text-violet-600" />}
                title="UC metric views"
                count={METRIC_VIEWS.length}
                description="Certified, pre-aggregated metrics that Genie spaces (and dashboards, and SQL) all resolve to the same way — no drift."
              />
            </ul>
          </SectionCard>

          <SectionCard title={<BrandedText>Why this matters</BrandedText>}>
            <p className="text-[12.5px] text-slate-700 leading-relaxed">
              Helix doesn't ship a SaaS chat client and doesn't write a custom
              NL→SQL layer. The platform exposes every governed surface — SQL
              warehouse, Vector Search, UC functions, Genie spaces — as
              agent-callable tools, all gated by the same Unity Catalog
              grants that gate raw table access. Adding a new dataset adds a
              new tool. No per-connector engineering.
            </p>
            <p className="mt-3 text-[12px] text-slate-500 italic">
              Databricks is rolling out the <strong>Genie Spaces App for MCP</strong>{" "}
              (private preview) — an embedded MCP Apps surface that brings the same
              Helix tools to external agents like Claude Desktop and Cursor, with
              full UI fidelity rendered inside the agent's chat surface.
            </p>
          </SectionCard>

          <SectionCard title={<BrandedText>Example questions agents handle</BrandedText>}>
            <ul className="space-y-3">
              {SAMPLE_QUESTIONS.map((q) => (
                <li key={q.title}>
                  <div className="flex items-baseline gap-2 mb-1">
                    <Sparkles className="h-3.5 w-3.5 text-[color:var(--brand-topbar)] mt-0.5 shrink-0" />
                    <h3 className="text-[12.5px] font-semibold text-slate-800">{q.title}</h3>
                  </div>
                  <p className="ml-5 text-[12.5px] text-slate-700">{q.text}</p>
                  <p className="ml-5 mt-0.5 text-[11px] text-slate-500 italic">{q.why}</p>
                </li>
              ))}
            </ul>
          </SectionCard>
        </div>

        <aside className="space-y-4">
          <div className="border border-slate-200 rounded-md bg-slate-50 p-4">
            <div className="flex items-center gap-1.5 text-[11px] uppercase tracking-wide text-slate-500 font-semibold mb-2">
              <Bot className="h-3.5 w-3.5" />
              In-workspace surfaces
            </div>
            <p className="text-[12px] text-slate-600 leading-relaxed">
              Today: the Helix dock, the Genie page on this app, and any
              Databricks notebook agent in this workspace can call the tools
              listed at left. Same UC grants gate every call.
            </p>
          </div>
          <div className="border border-slate-200 rounded-md bg-white p-4">
            <div className="text-[11px] uppercase tracking-wide text-slate-500 font-semibold mb-2">
              External agents
            </div>
            <p className="text-[12px] text-slate-600 leading-relaxed">
              <strong>Genie Spaces App for MCP</strong> (Databricks private
              preview) extends these tools to Claude Desktop, Cursor, and other
              MCP-capable agents — same UC grants, same Helix data intelligence,
              embedded UI fidelity in the agent's chat surface.
            </p>
            <p className="mt-2 text-[11px] text-slate-500 leading-relaxed">
              Today's preview uses end-user authentication. Service-principal
              access — the pattern publisher apps rely on — is the next
              milestone we're working through with Databricks.
            </p>
          </div>
        </aside>
      </div>
    </ModulePage>
  );
}

function ToolRow({
  icon,
  title,
  count,
  description,
}: {
  icon: React.ReactNode;
  title: string;
  count: number;
  description: string;
}) {
  return (
    <li className="flex items-start gap-3 px-3 py-2.5 bg-white">
      <span className="shrink-0 mt-0.5 inline-flex items-center justify-center h-7 w-7 rounded-md bg-slate-50 border border-slate-200">
        {icon}
      </span>
      <div className="flex-1 min-w-0">
        <div className="flex items-baseline gap-2">
          <h4 className="text-[12.5px] font-semibold text-slate-800">{title}</h4>
          <span className="text-[10.5px] font-mono text-slate-400">{count}</span>
        </div>
        <p className="mt-0.5 text-[11.5px] text-slate-600 leading-snug">{description}</p>
      </div>
    </li>
  );
}
