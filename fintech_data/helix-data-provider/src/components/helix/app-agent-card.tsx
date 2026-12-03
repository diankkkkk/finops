"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import { Copy, Loader2, Play, RefreshCw, Sparkles } from "lucide-react";
import React from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { usePersona } from "@/components/helix/persona-context";
import { useBrand } from "@/components/helix/brand-context";
import { BrandedText } from "@/components/helix/branded-text";
import { resolveGrounding } from "@/lib/ai-grounding";
import { APP_AGENTS, renderInstruction, type AppAgent, type AppAgentId } from "@/lib/app-agents";
import { personaPromptContext } from "@/lib/personas";
import {
  getFixtureRecord,
  setFixture,
  PREBAKE_EVENT,
  type PrebakeDetail,
} from "@/lib/agent-fixtures";
import { getDataAsOf } from "@/lib/data-as-of";

type Props = {
  agentId: AppAgentId;
  /** What this agent is acting on — substituted into the agent's instruction
   *  template via {{SUBJECT}}. */
  subject: string;
  /** Optional extra page context merged into grounding.context. */
  pageContext?: Record<string, unknown>;
  /** Optional override of the persona-resolved current pathname. */
  pathname?: string;
  /** Force a re-fetch when this value changes (e.g., ticker prop changes). */
  refreshKey?: string | number;
  /** Position in a row/grid — used to stagger MAS calls so a page of 6 cards
   *  doesn't hit the endpoint with 6 simultaneous requests. Each card waits
   *  `index * STAGGER_MS` after mount before firing. */
  index?: number;
  /** If provided, render this content verbatim instead of calling the MAS.
   *  Use for surfaces whose subject is fixed (e.g., the /research corpus
   *  Profiler) — avoids re-billing the model and gives an instant render. */
  staticContent?: string;
};

/* Cache the streamed final content per (persona, agent, refreshKey) so
 * navigating back to a ticker doesn't re-bill the MAS. 5-minute TTL — long
 * enough for a typical demo + browsing session, short enough that the data
 * doesn't go stale. */
const CACHE_TTL_MS = 5 * 60 * 1000;
const STAGGER_MS = 400;

function cacheKey(agentId: string, refreshKey: string | number | undefined): string {
  // Persona is NOT in the cache key. Tiles with persona-specific data
  // bake persona into `refreshKey` themselves (e.g., /assets uses
  // `persona.id` as the refreshKey). Tiles without persona-specific
  // data share their cache across personas — desirable so a persona
  // switch surfaces the same content unless the MAS is hit live.
  return `helix-agent:${agentId}:${refreshKey ?? "_"}`;
}

function readCache(key: string, asOf: string | null): string | null {
  if (typeof window === "undefined") return null;
  try {
    const raw = sessionStorage.getItem(key);
    if (!raw) return null;
    const parsed = JSON.parse(raw) as { ts: number; content: string; asOf?: string };
    if (Date.now() - parsed.ts > CACHE_TTL_MS) return null;
    if (asOf && parsed.asOf !== asOf) return null;
    return parsed.content;
  } catch {
    return null;
  }
}

function writeCache(key: string, content: string, asOf: string | null): void {
  if (typeof window === "undefined") return;
  try {
    sessionStorage.setItem(key, JSON.stringify({ ts: Date.now(), content, asOf }));
  } catch {
    // Quota / private mode — silently ignore.
  }
}

/**
 * One named agent card. Auto-fires its instruction against the MAS on mount
 * (or when refreshKey / persona changes), streams markdown into the body.
 * Header shows the agent's identity (icon + name + role + accent stripe).
 * Footer surfaces a "regenerate" + "open in dock" affordance.
 */
export function AppAgentCard({
  agentId,
  subject,
  pageContext,
  pathname,
  refreshKey,
  index = 0,
  staticContent,
}: Props) {
  const agent = APP_AGENTS[agentId];

  const { persona } = usePersona();
  const { brand } = useBrand();
  const [content, setContent] = useState(staticContent ?? "");
  const [streaming, setStreaming] = useState(false);
  const [error, setError] = useState<string | null>(null);
  /** Epoch ms when the current content was generated. Sourced from the
   *  fixture record on a fixture hit, or from Date.now() on a fresh
   *  live fetch. null = no timestamp to show. */
  const [contentTs, setContentTs] = useState<number | null>(null);
  const abortRef = useRef<AbortController | null>(null);

  const ck = cacheKey(agent.id, refreshKey);

  const grounding = useMemo(() => {
    const base = resolveGrounding(pathname ?? "/", persona, brand.name);
    return {
      ...base,
      context: {
        ...base.context,
        // Page context layered ON TOP of the route grounding so the agent
        // sees both the route's catalog snapshot AND the page's specific
        // payload (ticker rows, news, peer set, etc.).
        ...(pageContext ?? {}),
        // Persona already inside base.context via resolveGrounding; re-stamp
        // defensively in case the caller's pageContext shadowed it.
        persona: personaPromptContext(persona),
        active_agent: { id: agent.id, name: agent.name, role: agent.role },
      },
    };
  }, [agent.id, agent.name, agent.role, pageContext, pathname, persona, brand.name]);

  const run = useCallback(async (opts?: { force?: boolean }) => {
    // Lookup precedence on a non-forced run:
    //   1. Durable fixture (localStorage) — explicit pre-bake, has a
    //      timestamp shown to the user as "Updated Nh ago." Skipped if
    //      it was generated against older data than the lakehouse has.
    //   2. Sessionstorage cache — short-lived warm-cache from a prior
    //      load this session.
    //   3. Live fetch.
    // Both caches are skipped if written against an older data date.
    const asOf = await getDataAsOf();
    if (!opts?.force) {
      const fixture = getFixtureRecord(agent.id, refreshKey, asOf);
      if (fixture) {
        setContent(fixture.content);
        setContentTs(fixture.ts);
        setStreaming(false);
        return;
      }
      const cached = readCache(ck, asOf);
      if (cached) {
        setContent(cached);
        setContentTs(null); // sessionStorage cache has no displayed ts
        setStreaming(false);
        return;
      }
    }
    abortRef.current?.abort();
    const controller = new AbortController();
    abortRef.current = controller;
    setContent("");
    setError(null);
    setContentTs(null);
    setStreaming(true);
    try {
      const res = await fetch("/api/ai/product-qa/", {
        method: "POST",
        signal: controller.signal,
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          grounding: {
            kind: grounding.kind,
            name: grounding.name,
            description: grounding.description,
            identifier: grounding.identifier,
            context: grounding.context,
          },
          messages: [
            { role: "user", content: renderInstruction(agent, subject) },
          ],
          brand: brand.name,
        }),
      });
      if (!res.ok || !res.body) {
        const txt = await res.text().catch(() => `HTTP ${res.status}`);
        setError(txt.slice(0, 240));
        return;
      }
      const reader = res.body.getReader();
      const decoder = new TextDecoder();
      let acc = "";
      while (true) {
        const { value, done } = await reader.read();
        if (done) break;
        acc += decoder.decode(value, { stream: true });
        setContent(acc);
      }
      // Persist completed response. Two stores:
      //   - sessionStorage (5-min TTL) — within-session warmth
      //   - localStorage fixture — durable across reloads + visible
      //     timestamp ("Updated Nh ago" in the footer)
      if (acc) {
        writeCache(ck, acc, asOf);
        setFixture(agent.id, refreshKey, acc, asOf);
        setContentTs(Date.now());
      }
    } catch (err) {
      if ((err as Error).name !== "AbortError") {
        setError(err instanceof Error ? err.message : String(err));
      }
    } finally {
      setStreaming(false);
      abortRef.current = null;
    }
  }, [agent, subject, grounding, ck, persona.id, refreshKey]);

  // Fire on mount + on persona/refreshKey/subject change. Stagger by index
  // so a page of 6 cards spreads its MAS calls over ~2.4s instead of all
  // hitting at once. Static-content tiles never fetch.
  useEffect(() => {
    if (staticContent) {
      setContent(staticContent);
      setStreaming(false);
      return;
    }
    // Fixture-hit fast path — skip the stagger entirely if we have a
    // pre-baked fixture for this exact (persona, agent, refreshKey) that
    // matches the current data date. The fetch is what we stagger to
    // throttle, and there's no fetch here, so the tile renders as soon
    // as the (shared, once-per-page-load) data date resolves.
    let cancelled = false;
    let timer: number | undefined;
    getDataAsOf().then((asOf) => {
      if (cancelled) return;
      const fixture = getFixtureRecord(agent.id, refreshKey, asOf);
      if (fixture) {
        setContent(fixture.content);
        setContentTs(fixture.ts);
        setStreaming(false);
        return;
      }
      const delay = Math.max(0, index) * STAGGER_MS;
      timer = window.setTimeout(() => { run(); }, delay);
    });
    return () => {
      cancelled = true;
      window.clearTimeout(timer);
      abortRef.current?.abort();
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [persona.id, refreshKey, subject, agent.id]);

  // Listen for `helix:prebake` events from Demo Setup. When fired, every
  // mounted tile force-regenerates and writes back to the fixture store.
  // Static-content tiles ignore the event — they're explicitly authored.
  useEffect(() => {
    if (staticContent) return;
    function onPrebake(e: Event) {
      const detail = (e as CustomEvent<PrebakeDetail>).detail ?? {};
      // Optional pathname scoping — if the event names a route, only
      // tiles on that route should regenerate. In practice the only
      // mounted tiles are on the current page, so this is a safety net.
      if (detail.pathname && pathname && detail.pathname !== pathname) return;
      run({ force: true });
    }
    window.addEventListener(PREBAKE_EVENT, onPrebake as EventListener);
    return () => window.removeEventListener(PREBAKE_EVENT, onPrebake as EventListener);
  }, [run, staticContent, pathname]);

  return (
    <AgentChrome agent={agent}>
      {/* Fixed body height so the page layout doesn't reflow when content
          streams in or when a tile is refreshed. Overflow scrolls inside
          the tile — keeps the surrounding grid stable. */}
      <div className="px-4 py-3 h-[320px] overflow-y-auto flex flex-col gap-2">
        {streaming && !content && (
          <>
            <div className="flex items-center gap-1.5 text-[11px] text-slate-500">
              <Loader2 className="h-3 w-3 animate-spin" />
              {agent.name} is working…
            </div>
            {/* Skeleton lines — keep the card from looking empty while the
                MAS warms up. Three lines of varying widths approximate a
                short paragraph; pulsed gently. */}
            <div className="space-y-1.5 pt-1">
              <div className="h-2 bg-slate-100 rounded animate-pulse" style={{ width: "92%" }} />
              <div className="h-2 bg-slate-100 rounded animate-pulse" style={{ width: "78%" }} />
              <div className="h-2 bg-slate-100 rounded animate-pulse" style={{ width: "64%" }} />
            </div>
          </>
        )}
        {error && (
          <div className="text-[12px] text-rose-700">
            <span className="font-medium">{agent.name}</span> couldn't run: {error}
          </div>
        )}
        {content && (
          <div className="prose-helix-tile text-[12.5px] text-slate-800 leading-relaxed">
            <BrandedText>
              <ReactMarkdown remarkPlugins={[remarkGfm]} components={TILE_MARKDOWN}>
                {sanitizeTileContent(content)}
              </ReactMarkdown>
            </BrandedText>
          </div>
        )}
      </div>
      <AgentFooter
        streaming={streaming}
        onRegenerate={() => run({ force: true })}
        ts={contentTs}
      />
    </AgentChrome>
  );
}

/**
 * Strip stale streaming-indicator markers from tile content before
 * rendering. An older version of the SSE proxy injected
 * `_Helix AI is thinking…_` into the content stream itself, which then
 * got persisted into the fixture cache. The proxy no longer does that,
 * but existing fixtures may still carry the marker — strip on read so
 * tiles display cleanly until the next refresh.
 */
function sanitizeTileContent(s: string): string {
  // Match either the literal sentinel surrounded by underscores or
  // bracketed markdown — both forms have appeared in older fixtures.
  return s
    .replace(/^\s*_+\s*[A-Za-z][A-Za-z\s]*\s+(?:AI\s+)?is\s+thinking[^_]*_+\s*/gi, "")
    .replace(/\b_+[A-Za-z][A-Za-z\s]*\s+(?:AI\s+)?is\s+thinking…?_+\s*/gi, "")
    .trimStart();
}

/** Short relative-time formatter — "just now", "Nm ago", "Nh ago", "Nd ago". */
function relativeTime(ms: number): string {
  const delta = Date.now() - ms;
  if (delta < 60_000) return "just now";
  const min = Math.floor(delta / 60_000);
  if (min < 60) return `${min}m ago`;
  const hr = Math.floor(min / 60);
  if (hr < 24) return `${hr}h ago`;
  const d = Math.floor(hr / 24);
  return `${d}d ago`;
}

function AgentChrome({
  agent,
  children,
}: {
  agent: AppAgent;
  children: React.ReactNode;
}) {
  const Icon = agent.icon;
  return (
    <div className="bg-white border border-slate-200 rounded-md overflow-hidden flex flex-col">
      {/* Top accent stripe — agent's color */}
      <div className="h-0.5 w-full shrink-0" style={{ background: agent.accentColor }} />
      <div className="px-4 pt-3 pb-2 flex items-center gap-2 border-b border-slate-100">
        <div
          className="h-7 w-7 rounded inline-flex items-center justify-center text-white shrink-0"
          style={{ background: agent.accentColor }}
        >
          <Icon className="h-3.5 w-3.5" />
        </div>
        <div className="min-w-0 flex-1">
          <div className="text-[12.5px] font-semibold text-slate-900 truncate">{agent.name}</div>
          <div className="text-[10.5px] text-slate-500 truncate">{agent.role}</div>
        </div>
      </div>
      {children}
    </div>
  );
}

function AgentFooter({
  streaming,
  onRegenerate,
  ts,
}: {
  streaming: boolean;
  onRegenerate: () => void;
  ts: number | null;
}) {
  return (
    <div className="px-3 py-1.5 border-t border-slate-100 bg-slate-50 flex items-center justify-between gap-2">
      <span className="text-[10px] text-slate-400 truncate">
        {streaming
          ? "generating…"
          : ts != null
            ? `Updated ${relativeTime(ts)}`
            : ""}
      </span>
      <button
        type="button"
        onClick={onRegenerate}
        disabled={streaming}
        title="Regenerate"
        aria-label="Regenerate"
        className="inline-flex items-center gap-1 px-1.5 py-0.5 rounded text-[10.5px] text-slate-500 hover:text-slate-800 hover:bg-white disabled:opacity-50 shrink-0"
      >
        <RefreshCw className={`h-3 w-3 ${streaming ? "animate-spin" : ""}`} />
      </button>
    </div>
  );
}

/* ── shared tile markdown component overrides ────────────────────── */

const TILE_MARKDOWN = {
  p: ({ children }: { children?: React.ReactNode }) => (
    <p className="text-[12.5px] leading-relaxed text-slate-800 mb-1.5 last:mb-0">{children}</p>
  ),
  ul: ({ children }: { children?: React.ReactNode }) => (
    <ul className="list-disc pl-5 space-y-0.5 mb-1.5 text-[12.5px] text-slate-800 marker:text-slate-400">{children}</ul>
  ),
  ol: ({ children }: { children?: React.ReactNode }) => (
    <ol className="list-decimal pl-5 space-y-0.5 mb-1.5 text-[12.5px] text-slate-800">{children}</ol>
  ),
  li: ({ children }: { children?: React.ReactNode }) => (
    <li className="leading-relaxed">{children}</li>
  ),
  strong: ({ children }: { children?: React.ReactNode }) => (
    <strong className="font-semibold text-slate-900">{children}</strong>
  ),
  a: ({ href, children }: { href?: string; children?: React.ReactNode }) => {
    if (href && href.startsWith("/")) {
      return (
        <Link
          href={href}
          className="text-[color:var(--brand-topbar)] underline decoration-[color:var(--brand-topbar)]/40 hover:decoration-[color:var(--brand-topbar)] font-medium"
        >
          {children}
        </Link>
      );
    }
    return (
      <a href={href} target="_blank" rel="noreferrer" className="text-[color:var(--brand-topbar)] underline">
        {children}
      </a>
    );
  },
  code: ({ className, children }: { className?: string; children?: React.ReactNode }) => {
    if (className?.includes("language-")) {
      return (
        <code className="block font-mono text-[11px] text-slate-100 whitespace-pre overflow-x-auto">{children}</code>
      );
    }
    return (
      <code className="font-mono text-[11px] bg-slate-100 text-slate-800 px-1 py-0.5 rounded">{children}</code>
    );
  },
  // Fenced code blocks. Two recognized languages get turned into action
  // affordances:
  //   - ```ask  — the agent suggests a natural-language follow-up.
  //     Renders as an "Ask Helix AI" button that opens the dock with the
  //     question pre-filled and auto-sends it. This is the primary
  //     next-step pattern for non-technical subscribers.
  //   - ```sql  — secondary, for the technical user. Renders the code
  //     plus a "Run in workbench" action that deep-links to /workbench.
  pre: ({ children }: { children?: React.ReactNode }) => {
    const code = extractCodeFromPre(children);
    if (isCodeOfLang(children, "ask") && code) {
      return <AskActionBlock question={code} />;
    }
    if (isCodeOfLang(children, "sql") && code) {
      return <SqlActionBlock sql={code} />;
    }
    return <pre className="my-1.5 bg-slate-900 rounded p-2.5 overflow-x-auto">{children}</pre>;
  },
} as const;

function isCodeOfLang(children: React.ReactNode, lang: string): boolean {
  let found = false;
  const needle = `language-${lang}`;
  React.Children.forEach(children, (child) => {
    if (React.isValidElement(child)) {
      const cls = (child.props as { className?: string }).className ?? "";
      if (cls.includes(needle)) found = true;
    }
  });
  return found;
}

function extractCodeFromPre(children: React.ReactNode): string {
  let acc = "";
  const walk = (node: React.ReactNode): void => {
    if (typeof node === "string") {
      acc += node;
      return;
    }
    if (typeof node === "number") {
      acc += String(node);
      return;
    }
    if (Array.isArray(node)) {
      node.forEach(walk);
      return;
    }
    if (React.isValidElement(node)) {
      walk((node.props as { children?: React.ReactNode }).children);
    }
  };
  walk(children);
  return acc.replace(/\n+$/, "");
}

/**
 * Fenced ```ask block — renders a quoted question as a clickable "Ask
 * Helix AI" action. Clicking dispatches a `helix:ask` event that the dock
 * listens for; the dock expands, the question lands in the composer, and
 * fires immediately. The router decides which engine (Genie / KA) to use.
 */
function AskActionBlock({ question }: { question: string }) {
  const q = question.trim();
  const onClick = () => {
    window.dispatchEvent(
      new CustomEvent("helix:ask", { detail: { question: q, autoSend: true } }),
    );
  };
  return (
    <div className="my-2 rounded overflow-hidden border border-slate-200 bg-slate-50">
      <div className="px-3 py-2 text-[12.5px] text-slate-800 leading-snug italic">
        “{q}”
      </div>
      <div className="flex items-center justify-between gap-2 bg-white border-t border-slate-200 px-2 py-1.5">
        <span className="text-[9.5px] uppercase tracking-wider font-semibold text-slate-500">
          Suggested follow-up
        </span>
        <button
          type="button"
          onClick={onClick}
          className="inline-flex items-center gap-1 px-2 py-0.5 rounded text-[10.5px] font-semibold text-white"
          style={{ background: "var(--brand-topbar)" }}
        >
          <Sparkles className="h-3 w-3" />
          Ask AI
        </button>
      </div>
    </div>
  );
}

/**
 * Fenced SQL block — renders the code in a dark panel and adds an action
 * row with "Run in workbench" (deep-links to /workbench?sql=<encoded>) and
 * "Copy". Turns the agent's suggestion into a clickable execution.
 */
function SqlActionBlock({ sql }: { sql: string }) {
  const href = `/workbench?sql=${encodeURIComponent(sql)}`;
  const [copied, setCopied] = React.useState(false);
  const onCopy = async () => {
    try {
      await navigator.clipboard.writeText(sql);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1200);
    } catch {
      // ignore
    }
  };
  return (
    <div className="my-2 rounded overflow-hidden border border-slate-800">
      <pre className="bg-slate-900 px-3 py-2 overflow-x-auto text-slate-100">
        <code className="block font-mono text-[11px] whitespace-pre">{sql}</code>
      </pre>
      <div className="flex items-center justify-between gap-2 bg-slate-800 px-2 py-1.5">
        <span className="text-[9.5px] uppercase tracking-wider font-semibold text-slate-400">
          SQL · ready to run
        </span>
        <div className="flex items-center gap-1">
          <button
            type="button"
            onClick={onCopy}
            className="inline-flex items-center gap-1 px-1.5 py-0.5 rounded text-[10.5px] text-slate-300 hover:text-white hover:bg-slate-700"
          >
            <Copy className="h-3 w-3" />
            {copied ? "Copied" : "Copy"}
          </button>
          <Link
            href={href}
            className="inline-flex items-center gap-1 px-2 py-0.5 rounded text-[10.5px] font-semibold text-white"
            style={{ background: "var(--brand-topbar)" }}
          >
            <Play className="h-3 w-3" />
            Run in workbench
          </Link>
        </div>
      </div>
    </div>
  );
}
