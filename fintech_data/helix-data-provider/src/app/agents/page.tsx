"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { ArrowUpRight, ShieldCheck } from "lucide-react";
import { ModulePage, SectionCard } from "@/components/helix/module-page";
import { WhyDatabricks } from "@/components/helix/why-databricks";
import {
  APP_AGENTS,
  APP_AGENT_FOOTPRINTS,
  type AppAgent,
  type AppAgentId,
} from "@/lib/app-agents";
import { AUDIT_EVENTS, type AuditAction } from "@/lib/audit-events";

/** Shape returned by /api/chat/recent — Lakebase row joined with its
 *  parent conversation. */
type LakebaseMessage = {
  id: string | number;
  conversation_id: string;
  role: "user" | "assistant";
  content: string;
  persona_id: string;
  pathname: string | null;
  mas_route: string | null;
  latency_ms: number | null;
  error: string | null;
  created_at: string;
  user_email: string | null;
  title: string | null;
};

/* ── Engines behind the dock — reframed in customer language ───────── */

type Engine = {
  id: string;
  name: string;
  kind: "router" | "data-qa" | "research-synthesis";
  detail: string;
};

const ENGINES: Engine[] = [
  {
    id: "helix-ai-supervisor",
    name: "Helix AI",
    kind: "router",
    detail:
      "The brain behind the dock and every inline agent tile. Reads what you're looking at and decides which of the capabilities below should answer — then assembles a single response with citations and runnable artifacts.",
  },
  {
    id: "equity-markets-qa",
    name: "Equities Data Q&A",
    kind: "data-qa",
    detail:
      "Answers English questions over the S&P 500 universe: daily prices, returns, GICS sectors, corporate actions, factor exposures, ESG and climate scores, top institutional holders, news, and earnings.",
  },
  {
    id: "bond-risk-qa",
    name: "Fixed Income Data Q&A",
    kind: "data-qa",
    detail:
      "Answers English questions over US fixed income markets — Treasury yield curves, corporate spread indices (IG/HY OAS), and bond ETF performance across IG, HY, Treasury, MBS, EM, TIPS, and muni.",
  },
  {
    id: "stress-test-qa",
    name: "Bank Capital + Stress Q&A",
    kind: "data-qa",
    detail:
      "Answers English questions over Top-25 US bank financials and DFAST-style supervisory scenarios (Baseline, Adverse, Severely Adverse) — capital ratios, NIM, projected losses.",
  },
  {
    id: "research-cross-ref",
    name: "Research × Market Cross-Reference",
    kind: "data-qa",
    detail:
      "Joins the analyst note corpus with the equity universe and daily prices. Used when a question needs both unstructured research and structured market data — e.g., 'how have AI-infrastructure tickers performed since the first AI-infra note ran?'",
  },
  {
    id: "research-library",
    name: "Research Library Synthesis",
    kind: "research-synthesis",
    detail:
      "Reads the full 50-note analyst research corpus and answers content questions with `[RPT-NNN]` citations. Used for any 'what does our research say about X' question — synthesizes across notes and calls out where they agree or diverge.",
  },
];

const KIND_LABEL: Record<Engine["kind"], string> = {
  router: "Routes questions",
  "data-qa": "English → data answers",
  "research-synthesis": "Cited research synthesis",
};

/* ── Live activity feed ─────────────────────────────────────────────── */

const AGENT_ACTIONS: AuditAction[] = [
  "agentDockChat",
  "agentInlineTile",
  "agentRouting",
  "knowledgeAssistantQuery",
];

const ACTION_LABEL: Record<AuditAction, string> = {
  executeQuery: "SQL",
  vectorSearchQuery: "Vector Search",
  mcpToolCall: "MCP",
  deltaShareRead: "Delta Share",
  getTable: "Get table",
  getCatalog: "Get catalog",
  agentDockChat: "Dock chat",
  agentInlineTile: "Inline tile",
  agentRouting: "Supervisor",
  knowledgeAssistantQuery: "Research Library",
};

function formatRelative(iso: string): string {
  const ms = Date.now() - new Date(iso).getTime();
  const min = Math.floor(ms / 60_000);
  if (min < 1) return "just now";
  if (min < 60) return `${min}m ago`;
  const h = Math.floor(min / 60);
  if (h < 24) return `${h}h ago`;
  const d = Math.floor(h / 24);
  return `${d}d ago`;
}

export default function AgentsPage() {
  const appAgentIds = Object.keys(APP_AGENTS) as AppAgentId[];

  // Live agent activity from Lakebase (`helix_chat.messages`). Falls
  // back to synthetic AUDIT_EVENTS when nothing has been chatted yet
  // so the page never looks empty on a fresh deploy.
  const [liveActivity, setLiveActivity] = useState<LakebaseMessage[]>([]);
  useEffect(() => {
    let cancelled = false;
    fetch("/api/chat/recent/?limit=15")
      .then((r) => (r.ok ? r.json() : { messages: [] }))
      .then((d: { messages?: LakebaseMessage[] }) => {
        if (cancelled) return;
        // Show only user-role messages — those are the "what was asked"
        // moments. Assistant rows carry the answer + latency, but the
        // feed reads better as a question stream.
        const userTurns = (d.messages ?? []).filter((m) => m.role === "user");
        setLiveActivity(userTurns);
      })
      .catch(() => { /* fall through to synthetic */ });
    return () => { cancelled = true; };
  }, []);

  // Fallback synthetic feed — only shown if Lakebase returned nothing.
  const syntheticActivity = AUDIT_EVENTS.filter((e) =>
    AGENT_ACTIONS.includes(e.action),
  ).slice(0, 7);
  const showingLive = liveActivity.length > 0;

  return (
      <ModulePage
        breadcrumb={[{ label: "AI Agents" }]}
        title="Helix AI Agents"
        blurb="The agents that ship with Helix — embedded directly in the surfaces you already use. Each one does a focused job: brief a company, flag movers, read factor or ESG exposures, pull the relevant research, suggest concrete next steps. Behind them is a single brain that picks the right capability for every question."
        toolbar={<WhyDatabricks sectionId="ai-dock" />}
      >
        {/* Top stats */}
        <div className="grid grid-cols-2 md:grid-cols-4 gap-3 mb-6">
          <StatPill label="Inline agents" value={String(appAgentIds.length)} sub="embedded in app pages" />
          <StatPill label="Engines" value={String(ENGINES.length)} sub="behind the dock" />
          <StatPill label="Surfaces covered" value="6" sub="Home · Companies · Research · Markets · Assets · Dock" />
          <StatPill label="Always cites sources" value="Yes" sub="data identifiers + research IDs" />
        </div>

        <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
          <div className="lg:col-span-2 space-y-5">
            <SectionCard title="Agents in the app">
              <p className="text-[12px] text-slate-600 mb-3 leading-relaxed">
                These render inline as tiles where you're already working — Companies, Research, Markets, Assets — so you don't have to leave the page or open a chat panel for the answer to come to you.
              </p>
              <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                {appAgentIds.map((id) => (
                  <AppAgentTile key={id} agent={APP_AGENTS[id]} />
                ))}
              </div>
            </SectionCard>

            <SectionCard title="Engines behind the dock">
              <p className="text-[12px] text-slate-600 mb-3 leading-relaxed">
                When you ask a question in the dock or in an inline agent, the question is routed to one of these. Each is specialized — one for equities data, one for fixed income, one for bank capital, one for research synthesis — and the router decides which to use.
              </p>
              <ul className="divide-y divide-slate-100">
                {ENGINES.map((e) => (
                  <li key={e.id} className="py-3 first:pt-0 last:pb-0">
                    <div className="flex items-center gap-2 mb-1 flex-wrap">
                      <span className="text-[13.5px] font-semibold text-slate-900">{e.name}</span>
                      <span className="text-[10px] uppercase tracking-wide font-semibold text-slate-500 bg-slate-100 px-1.5 py-[1px] rounded">
                        {KIND_LABEL[e.kind]}
                      </span>
                    </div>
                    <div className="text-[12px] text-slate-700 leading-relaxed">{e.detail}</div>
                  </li>
                ))}
              </ul>
            </SectionCard>
          </div>

          <div className="space-y-5">
            <SectionCard
              title="Live activity"
              action={
                <span className="inline-flex items-center gap-1 text-[11px] text-slate-500">
                  <span className="inline-block h-1.5 w-1.5 rounded-full bg-emerald-500 animate-pulse" />
                  streaming
                </span>
              }
            >
              {showingLive ? (
                <ul className="space-y-2.5">
                  {liveActivity.slice(0, 7).map((m) => (
                    <li key={String(m.id)} className="text-[12px] leading-snug">
                      <div className="flex items-center gap-1.5 mb-0.5 flex-wrap">
                        <span className="text-[10px] uppercase tracking-wide font-semibold text-emerald-700 bg-emerald-50 border border-emerald-100 px-1.5 py-[1px] rounded">
                          Dock chat
                        </span>
                        <span className="font-mono text-[10.5px] text-slate-600 truncate">
                          {m.pathname ?? "/"}
                        </span>
                        <span className="ml-auto text-[10.5px] text-slate-400">
                          {formatRelative(m.created_at)}
                        </span>
                      </div>
                      <div className="text-slate-700 truncate" title={m.content}>
                        {m.content}
                      </div>
                      <div className="text-[10.5px] text-slate-500 mt-0.5 truncate">
                        {m.user_email ?? "anon"} · persona: {m.persona_id}
                      </div>
                    </li>
                  ))}
                </ul>
              ) : (
                <ul className="space-y-2.5">
                  {syntheticActivity.map((e) => (
                    <li key={e.id} className="text-[12px] leading-snug">
                      <div className="flex items-center gap-1.5 mb-0.5 flex-wrap">
                        <span className="text-[10px] uppercase tracking-wide font-semibold text-emerald-700 bg-emerald-50 border border-emerald-100 px-1.5 py-[1px] rounded">
                          {ACTION_LABEL[e.action]}
                        </span>
                        <span className="font-mono text-[10.5px] text-slate-600 truncate">
                          {e.target}
                        </span>
                        <span className="ml-auto text-[10.5px] text-slate-400">{formatRelative(e.eventTime)}</span>
                      </div>
                      <div className="text-slate-700 truncate" title={e.snippet ?? ""}>
                        {e.snippet ?? "(no prompt)"}
                      </div>
                      <div className="text-[10.5px] text-slate-500 mt-0.5 truncate">
                        {e.user} · {e.elapsedMs}ms · {e.authMode}
                      </div>
                    </li>
                  ))}
                </ul>
              )}
            </SectionCard>

            <SectionCard
              title="Try the dock"
              action={<ShieldCheck className="h-3.5 w-3.5 text-slate-400" />}
            >
              <p className="text-[12.5px] text-slate-700 leading-relaxed mb-3">
                Same brain, conversational. Open the Helix AI dock on the right side of any page and ask anything — the router picks the right capability for each question.
              </p>
              <Link
                href="/companies/AAPL"
                className="inline-flex items-center gap-1 text-[12.5px] font-medium text-[color:var(--brand-topbar)] hover:underline"
              >
                See agents in action on AAPL
                <ArrowUpRight className="h-3 w-3" />
              </Link>
            </SectionCard>
          </div>
        </div>
      </ModulePage>
  );
}

function StatPill({ label, value, sub }: { label: string; value: string; sub: string }) {
  return (
    <div className="bg-white border border-slate-200 rounded-md px-3 py-2.5">
      <div className="text-[10px] uppercase tracking-wide font-semibold text-slate-500">{label}</div>
      <div className="mt-0.5 text-[18px] font-semibold text-slate-900 leading-tight">{value}</div>
      <div className="text-[10.5px] text-slate-500 leading-snug">{sub}</div>
    </div>
  );
}

function AppAgentTile({ agent }: { agent: AppAgent }) {
  const footprint = APP_AGENT_FOOTPRINTS[agent.id] ?? [];
  return (
    <div className="bg-white border border-slate-200 rounded-md p-3">
      <div className="text-[14px] font-semibold text-slate-900 mb-1">{agent.name}</div>
      <div className="text-[12.5px] text-slate-700 leading-relaxed mb-2.5">
        {agent.description}
      </div>
      {footprint.length > 0 && (
        <div className="mt-2">
          <div className="text-[10px] uppercase tracking-wide font-semibold text-slate-500 mb-1">
            Where it shows up
          </div>
          <div className="flex flex-wrap gap-1">
            {footprint.map((p, i) => (
              <Link
                key={i}
                href={p.href}
                className="text-[10.5px] font-mono px-1.5 py-[1px] rounded border border-slate-200 bg-slate-50 text-slate-600 hover:border-[color:var(--brand-topbar)] hover:text-[color:var(--brand-topbar)] transition-colors"
              >
                {p.label}
              </Link>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
