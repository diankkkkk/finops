"use client";

import { useEffect, useMemo, useState } from "react";
import {
  Activity,
  Bot,
  Boxes,
  Database,
  Globe,
  MessageSquare,
  Network,
  Search,
  ShieldCheck,
  Share2,
  Sparkles,
} from "lucide-react";
import { ModulePage, SectionCard } from "@/components/helix/module-page";
import { usePersona } from "@/components/helix/persona-context";
import { BrandedText } from "@/components/helix/branded-text";
import { WhyDatabricks } from "@/components/helix/why-databricks";
import {
  AUDIT_EVENTS,
  type AuditAction,
  type AuditEvent,
} from "@/lib/audit-events";

const ACTION_LABEL: Record<AuditAction, string> = {
  executeQuery: "SQL query",
  vectorSearchQuery: "Vector Search",
  mcpToolCall: "MCP tool call",
  deltaShareRead: "Delta Share read",
  getTable: "Get table metadata",
  getCatalog: "Get catalog metadata",
  agentDockChat: "Helix AI chat turn",
  agentInlineTile: "Inline agent tile",
  agentRouting: "Supervisor routing",
  knowledgeAssistantQuery: "Research Library query",
};

// Helix-AI actions get a faint emerald accent in the row so they read as
// a distinct event family from the SQL/MCP/share row stream.
const AGENT_ACTIONS = new Set<AuditAction>([
  "agentDockChat",
  "agentInlineTile",
  "agentRouting",
  "knowledgeAssistantQuery",
]);

export function isAgentAction(a: AuditAction): boolean {
  return AGENT_ACTIONS.has(a);
}

function ActionIcon({ action }: { action: AuditAction }) {
  const Icon =
    action === "executeQuery" ? Database :
    action === "vectorSearchQuery" ? Sparkles :
    action === "mcpToolCall" ? Bot :
    action === "deltaShareRead" ? Share2 :
    action === "agentDockChat" ? MessageSquare :
    action === "agentInlineTile" ? Sparkles :
    action === "agentRouting" ? Network :
    action === "knowledgeAssistantQuery" ? Boxes :
    Database;
  return <Icon className="h-3 w-3" />;
}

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

/** Lakebase row joined with conversation metadata. Matches the shape
 *  returned by /api/chat/recent. */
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

/** Convert a Lakebase row into an AuditEvent so it slots into the same
 *  event log as the synthetic data-read rows. We surface USER messages
 *  as dock-chat entries (the "what did the subscriber ask" view) and
 *  carry the latency from the paired assistant row when we have it. */
function lakebaseToAuditEvent(
  m: LakebaseMessage,
  persona: { org: string; country: string },
  assistantLatencyMs: number | null,
): AuditEvent {
  const isUserTurn = m.role === "user";
  const action: AuditAction = isUserTurn ? "agentDockChat" : "knowledgeAssistantQuery";
  return {
    id: `lb-${m.id}`,
    eventTime: m.created_at,
    user: m.user_email ?? "anonymous",
    org: persona.org,
    action,
    target: m.mas_route ?? (isUserTurn ? "helix-ai-supervisor" : "helix-research-ka"),
    sourceIp: "internal",
    country: persona.country,
    rowCount: 0,
    elapsedMs: assistantLatencyMs ?? m.latency_ms ?? 0,
    authMode: "OBO",
    snippet: m.content,
  };
}

export default function AuditPage() {
  const { persona } = usePersona();
  const [actionFilter, setActionFilter] = useState<AuditAction | null>(null);
  const [search, setSearch] = useState("");
  const [liveAgentEvents, setLiveAgentEvents] = useState<AuditEvent[]>([]);

  // Fetch real Helix AI activity for the current persona from Lakebase
  // and convert to AuditEvent shape. Same source of truth as the
  // helix_chat.messages table — what the subscriber asked, when, what
  // engine answered, how long it took. SQL/MCP/Delta-Share rows stay
  // synthetic (no live capture for those in the demo).
  useEffect(() => {
    let cancelled = false;
    fetch(`/api/chat/recent/?persona=${encodeURIComponent(persona.id)}&limit=60`)
      .then((r) => (r.ok ? r.json() : { messages: [] }))
      .then((d: { messages?: LakebaseMessage[] }) => {
        if (cancelled) return;
        const msgs = d.messages ?? [];
        // Build a map: conversation_id -> assistant latency for the
        // assistant message paired with each user turn. Lakebase
        // currently stores latency on the assistant row only.
        const latencyByConvo = new Map<string, number>();
        for (const m of msgs) {
          if (m.role === "assistant" && m.latency_ms != null) {
            latencyByConvo.set(m.conversation_id, m.latency_ms);
          }
        }
        const events = msgs
          .filter((m) => m.role === "user")
          .map((m) =>
            lakebaseToAuditEvent(
              m,
              persona,
              latencyByConvo.get(m.conversation_id) ?? null,
            ),
          );
        setLiveAgentEvents(events);
      })
      .catch(() => { /* swallow — fall back to synthetic */ });
    return () => { cancelled = true; };
  }, [persona]);

  // Merge live agent events with the synthetic data-read events for
  // this persona's org. Live rows REPLACE the synthetic agent rows so
  // there's no double-counting.
  const myEvents = useMemo(() => {
    const synthetic = AUDIT_EVENTS.filter(
      (e) => e.org === persona.org && !AGENT_ACTIONS.has(e.action),
    );
    const merged = [...synthetic, ...liveAgentEvents];
    return merged.sort((a, b) =>
      new Date(b.eventTime).getTime() - new Date(a.eventTime).getTime(),
    );
  }, [persona.org, liveAgentEvents]);

  const filtered = useMemo(() => {
    const lower = search.trim().toLowerCase();
    return myEvents.filter((e) => {
      if (actionFilter && e.action !== actionFilter) return false;
      if (lower) {
        const hay = `${e.user} ${e.target} ${e.snippet ?? ""} ${e.sourceIp}`.toLowerCase();
        if (!hay.includes(lower)) return false;
      }
      return true;
    });
  }, [myEvents, actionFilter, search]);

  // Derived facet list scoped to this persona.
  const actions = useMemo(() => {
    const counts = new Map<AuditAction, number>();
    for (const e of myEvents) counts.set(e.action, (counts.get(e.action) ?? 0) + 1);
    return [...counts.entries()]
      .map(([action, events]) => ({ action, events }))
      .sort((a, b) => b.events - a.events);
  }, [myEvents]);

  // KPI tiles — your last 24h count, distinct users on your account, p95 latency, total.
  const stats = useMemo(() => {
    const cutoff24 = Date.now() - 24 * 60 * 60 * 1000;
    const last24 = myEvents.filter((e) => new Date(e.eventTime).getTime() >= cutoff24);
    const uniqueUsers = new Set(myEvents.map((e) => e.user)).size;
    const latencies = myEvents.map((e) => e.elapsedMs).sort((a, b) => a - b);
    const p95 = latencies[Math.floor(latencies.length * 0.95)] ?? 0;
    return {
      total: myEvents.length,
      last24: last24.length,
      uniqueUsers,
      p95,
    };
  }, [myEvents]);

  return (
      <ModulePage
        breadcrumb={[
          { label: "Account" },
          { label: "My Activity" },
        ]}
        title="My Activity"
        blurb={`Every read and every Helix AI interaction your account has made — SQL queries, MCP tool calls, Delta Share reads, dock chat turns, inline agent tile fires, supervisor routing decisions, Research Library synthesis. Captured by Unity Catalog system tables (data reads) and the helix_chat schema in Lakebase (AI turns), filtered to your organization.`}
        toolbar={
          <div className="flex items-center gap-2">
            <div className="inline-flex items-center gap-1.5 text-[12px] text-emerald-700 font-medium px-2 py-1 rounded bg-emerald-50 border border-emerald-100">
              <ShieldCheck className="h-3 w-3" />
              UC system.access.audit
            </div>
            <WhyDatabricks sectionId="governance" />
          </div>
        }
      >
        {/* Persona context banner */}
        <div className="mb-5 flex items-center gap-3 px-4 py-3 rounded-md border border-slate-200 bg-white">
          <div
            className="h-8 w-8 rounded-full text-white text-[11.5px] font-semibold inline-flex items-center justify-center shrink-0"
            style={{ background: persona.avatarColor }}
          >
            {persona.firstName[0]}
            {persona.lastName[0]}
          </div>
          <div className="min-w-0 flex-1">
            <div className="text-[13px] font-semibold text-slate-900 truncate">
              {persona.org}
            </div>
            <div className="text-[11.5px] text-slate-500 truncate">
              Activity scoped to your organization · {persona.tier} tier · {persona.country}
            </div>
          </div>
          <span className="text-[11px] text-slate-500">
            {myEvents.length.toLocaleString()} events captured
          </span>
        </div>
        {/* KPI tiles */}
        <div className="grid grid-cols-2 md:grid-cols-4 gap-3 mb-5">
          <Tile
            icon={Activity}
            label="Your events (30 days)"
            value={stats.total.toLocaleString()}
          />
          <Tile
            icon={Activity}
            label="Last 24 hours"
            value={stats.last24.toLocaleString()}
            sub={stats.total > 0 ? `${Math.round((stats.last24 / stats.total) * 100)}% of trailing 30d` : "no recent activity"}
          />
          <Tile
            icon={Globe}
            label="Users on your account"
            value={String(stats.uniqueUsers)}
            sub="distinct users"
          />
          <Tile
            icon={Activity}
            label="p95 latency"
            value={`${stats.p95} ms`}
            sub="your account's reads"
          />
        </div>

        <div className="grid grid-cols-1 lg:grid-cols-[1fr_300px] gap-5">
          {/* Event log */}
          <div className="space-y-5 min-w-0">
            <SectionCard title="Recent events">
              {/* Filters */}
              <div className="flex flex-wrap items-center gap-2 mb-3">
                <div className="relative flex-1 min-w-[240px]">
                  <Search className="h-3.5 w-3.5 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none" />
                  <input
                    type="text"
                    value={search}
                    onChange={(e) => setSearch(e.target.value)}
                    placeholder="Search user, org, table, IP…"
                    className="w-full pl-9 pr-3 py-1.5 text-[12.5px] rounded border border-slate-300 focus:border-[color:var(--brand-topbar)] focus:outline-none focus:ring-2 focus:ring-blue-100"
                  />
                </div>
                {actionFilter && (
                  <button
                    type="button"
                    onClick={() => setActionFilter(null)}
                    className="text-[11.5px] text-slate-500 hover:text-slate-900"
                  >
                    Clear filters
                  </button>
                )}
              </div>

              <div className="text-[11px] text-slate-500 mb-2">
                Showing{" "}
                <span className="font-semibold text-slate-900">
                  {filtered.length.toLocaleString()}
                </span>{" "}
                of {myEvents.length.toLocaleString()} events on your account
              </div>

              {/* Event table */}
              <div className="border border-slate-200 rounded overflow-hidden">
                <div className="overflow-x-auto max-h-[640px] overflow-y-auto">
                  <table className="w-full text-[11.5px] border-collapse">
                    <thead className="bg-slate-50 sticky top-0">
                      <tr className="text-left text-[10.5px] font-semibold uppercase tracking-wide text-slate-500 border-b border-slate-200">
                        <th className="px-2 py-2 whitespace-nowrap">Time</th>
                        <th className="px-2 py-2 whitespace-nowrap">Action</th>
                        <th className="px-2 py-2 whitespace-nowrap">User</th>
                        <th className="px-2 py-2 whitespace-nowrap">Target</th>
                        <th className="px-2 py-2 whitespace-nowrap text-right">Rows</th>
                        <th className="px-2 py-2 whitespace-nowrap text-right">Latency</th>
                        <th className="px-2 py-2 whitespace-nowrap">Source</th>
                        <th className="px-2 py-2 whitespace-nowrap">Auth</th>
                      </tr>
                    </thead>
                    <tbody>
                      {filtered.slice(0, 80).map((e) => (
                        <EventRow key={e.id} e={e} />
                      ))}
                    </tbody>
                  </table>
                </div>
                {filtered.length > 80 && (
                  <div className="px-3 py-2 text-[11px] text-slate-500 bg-slate-50 border-t border-slate-200">
                    Showing first 80 of {filtered.length.toLocaleString()} matching events.
                    Refine the filters above for a tighter view.
                  </div>
                )}
              </div>
            </SectionCard>
          </div>

          {/* Right rail — facets */}
          <aside className="space-y-4 min-w-0">
            <FacetCard title="By action">
              {actions.map((a) => (
                <FacetRow
                  key={a.action}
                  label={ACTION_LABEL[a.action]}
                  icon={<ActionIcon action={a.action} />}
                  count={a.events}
                  active={actionFilter === a.action}
                  onToggle={() =>
                    setActionFilter(actionFilter === a.action ? null : a.action)
                  }
                />
              ))}
            </FacetCard>

            <div className="border border-slate-200 rounded p-4 bg-white text-[12px] text-slate-700 leading-relaxed">
              <div className="text-[11px] font-semibold uppercase tracking-wide text-slate-500 mb-2 flex items-center gap-1.5">
                <ShieldCheck className="h-3 w-3 text-emerald-600" />
                Why we surface this
              </div>
              <ul className="space-y-1.5 list-disc list-inside">
                <li>Your SOX / SOC 2 access reviews — a per-event trail you can export.</li>
                <li>License compliance — your usage vs your entitlement.</li>
                <li>Lineage of analytical outputs your team derives from <BrandedText>Helix</BrandedText> data.</li>
                <li>Anomaly checks (spike in reads from an unfamiliar IP).</li>
                <li>Billing reconciliation against your invoice.</li>
              </ul>
              <p className="mt-3 text-[11.5px] text-slate-500">
                Every event is captured in <code className="font-mono px-1 py-0.5 rounded bg-slate-100">system.access.audit</code> — same governance plane as the data itself. <BrandedText>Helix</BrandedText> sees only your organization&apos;s activity, never another subscriber&apos;s.
              </p>
            </div>
          </aside>
        </div>
      </ModulePage>
  );
}

function EventRow({ e }: { e: AuditEvent }) {
  const time = new Date(e.eventTime);
  const isAgent = isAgentAction(e.action);
  return (
    <tr className="border-b border-slate-100 hover:bg-slate-50">
      <td className="px-2 py-1.5 whitespace-nowrap">
        <div className="text-slate-900">{formatRelative(e.eventTime)}</div>
        <div className="text-[10px] text-slate-400 font-mono">
          {time.toISOString().replace("T", " ").slice(0, 19)}Z
        </div>
      </td>
      <td className="px-2 py-1.5 whitespace-nowrap">
        <span
          className={`inline-flex items-center gap-1 px-1.5 py-0.5 rounded text-[10.5px] font-medium ${
            isAgent
              ? "bg-emerald-50 text-emerald-800"
              : "bg-blue-50 text-[color:var(--brand-topbar)]"
          }`}
        >
          <ActionIcon action={e.action} />
          {ACTION_LABEL[e.action]}
        </span>
      </td>
      <td className="px-2 py-1.5">
        <div className="text-[10.5px] text-slate-700 font-mono">{e.user}</div>
      </td>
      <td className="px-2 py-1.5 max-w-[360px]">
        <div className="font-mono text-[10.5px] text-slate-700 truncate">
          {e.target}
        </div>
        {e.snippet && (
          <div className="text-[10px] text-slate-500 truncate font-mono mt-0.5">
            {e.snippet}
          </div>
        )}
      </td>
      <td className="px-2 py-1.5 whitespace-nowrap text-right font-mono text-slate-700 tabular-nums">
        {e.rowCount.toLocaleString()}
      </td>
      <td className="px-2 py-1.5 whitespace-nowrap text-right font-mono text-slate-700 tabular-nums">
        {e.elapsedMs}ms
      </td>
      <td className="px-2 py-1.5 whitespace-nowrap">
        <div className="font-mono text-[10.5px] text-slate-700">{e.sourceIp}</div>
        <div className="text-[10px] text-slate-500">{e.country}</div>
      </td>
      <td className="px-2 py-1.5 whitespace-nowrap">
        <span className="text-[10.5px] font-medium text-slate-700">
          {e.authMode}
        </span>
      </td>
    </tr>
  );
}

function Tile({
  icon: Icon,
  label,
  value,
  sub,
}: {
  icon: React.ComponentType<{ className?: string }>;
  label: string;
  value: string;
  sub?: string;
}) {
  return (
    <div className="bg-white border border-slate-200 rounded-md p-4">
      <div className="text-[10.5px] uppercase tracking-wide font-semibold text-slate-500 inline-flex items-center gap-1">
        <Icon className="h-3 w-3" />
        {label}
      </div>
      <div className="mt-1 text-[22px] font-semibold text-slate-900 tabular-nums">
        {value}
      </div>
      {sub && <div className="text-[11px] text-slate-500 mt-0.5">{sub}</div>}
    </div>
  );
}

function FacetCard({
  title,
  children,
}: {
  title: string;
  children: React.ReactNode;
}) {
  return (
    <div className="border border-slate-200 rounded p-4 bg-white">
      <div className="text-[11px] font-semibold uppercase tracking-wide text-slate-500 mb-2">
        {title}
      </div>
      <div className="space-y-0.5">{children}</div>
    </div>
  );
}

function FacetRow({
  label,
  icon,
  count,
  active,
  onToggle,
}: {
  label: string;
  icon?: React.ReactNode;
  count: number;
  active: boolean;
  onToggle: () => void;
}) {
  return (
    <button
      type="button"
      onClick={onToggle}
      className={`w-full flex items-center justify-between gap-2 px-2 py-1 rounded text-[12px] transition-colors ${
        active
          ? "bg-blue-50 text-[color:var(--brand-topbar)] font-medium"
          : "text-slate-700 hover:bg-slate-50"
      }`}
    >
      <span className="inline-flex items-center gap-1.5 min-w-0">
        {icon && <span className="text-slate-500 shrink-0">{icon}</span>}
        <span className="truncate text-left">{label}</span>
      </span>
      <span className="text-[11px] text-slate-500 tabular-nums shrink-0">{count}</span>
    </button>
  );
}
