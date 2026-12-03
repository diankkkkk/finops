"use client";

/**
 * Genie-style conversational panel — single-turn (chunk 2 of the plan).
 *
 * UX shape mirrors the native Databricks Genie chat:
 *   ┌── conversation scroll area ─────────────────────────────────┐
 *   │  [user question card]                                       │
 *   │  Status pill while running                                  │
 *   │  Description (NL prose Genie wrote about what it did)       │
 *   │  Reasoning steps (collapsible — Genie's "thoughts")         │
 *   │  SQL (collapsible, COLLAPSED by default)                    │
 *   │  Results table (always visible when COMPLETED)              │
 *   │  Suggested follow-up question chips                         │
 *   ├──────────────────────────────────────────────────────────────┤
 *   │  [textarea]                              [Ask Genie] (⌘↵)   │ ← sticky bottom
 *   └──────────────────────────────────────────────────────────────┘
 *
 * Auto-scrolls to the bottom whenever new content arrives so the user
 * doesn't have to manually keep up with the stream.
 *
 * Status flow we render: SUBMITTED → IN_PROGRESS → ASKING_AI →
 * PENDING_WAREHOUSE → EXECUTING_QUERY → COMPLETED (or FAILED/CANCELLED).
 */

import { forwardRef, useCallback, useEffect, useImperativeHandle, useMemo, useRef, useState } from "react";
import {
  Loader2,
  Send,
  AlertCircle,
  CheckCircle2,
  ShieldCheck,
  ChevronRight,
  Code2,
  Brain,
  Plus,
  PanelRightClose,
  PanelRightOpen,
  History,
  Trash2,
  BarChart3,
  Table as TableIcon,
} from "lucide-react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import type {
  GenieAttachment,
  GenieMessage,
  GenieMessageStatus,
  GenieQueryResult,
  GenieStartConversationResponse,
  GenieThought,
} from "@/lib/databricks-genie";
import { format as formatSql } from "sql-formatter";
import {
  useGenieSessions,
  type StoredConversation,
  type StoredTurn,
} from "@/components/genie/use-genie-sessions";
import { inferChart, rowsToRecords } from "@/components/genie/infer-chart";
import { GenieResultChart } from "@/components/genie/genie-result-chart";

interface GenieChatPanelProps {
  spaceId: string;
  /** Pre-fill the input. Reserved for future "click a sample question" wiring. */
  initialQuestion?: string;
  /** When defined, the chat header renders a panel-toggle button. The parent
   *  owns the actual show/hide of the internals panel; this just dispatches. */
  internalsVisible?: boolean;
  onToggleInternals?: () => void;
}

/** Imperative handle exposed via ref: callers (the page) can drive ask()
 *  from outside the panel, e.g. when a user clicks a sample question in the
 *  internals panel. */
export type GenieChatHandle = {
  ask: (question: string) => void;
};

type AttachmentResultMap = Record<string, GenieQueryResult>;

const POLL_INTERVAL_MS = 1200;
const POLL_MAX_ATTEMPTS = 75; // ~90s

const TERMINAL: GenieMessageStatus[] = ["COMPLETED", "FAILED", "CANCELLED"];

const STATUS_LABEL: Record<GenieMessageStatus, string> = {
  SUBMITTED: "Submitting…",
  IN_PROGRESS: "Thinking…",
  FETCHING_METADATA: "Reading catalog metadata…",
  ASKING_AI: "Asking the AI…",
  PENDING_WAREHOUSE: "Warming the warehouse…",
  EXECUTING_QUERY: "Running query on warehouse…",
  COMPLETED: "Completed",
  FAILED: "Failed",
  CANCELLED: "Cancelled",
};

// Conversation history persisted per spaceId in localStorage. The hook
// returns the active conversation's turns, the active conversation_id (for
// follow-up API calls), and mutators we use during the ask/poll lifecycle.
type Turn = StoredTurn;

export const GenieChatPanel = forwardRef<GenieChatHandle, GenieChatPanelProps>(
  function GenieChatPanel(
    { spaceId, initialQuestion, internalsVisible, onToggleInternals },
    ref,
  ) {
  const [question, setQuestion] = useState(initialQuestion ?? "");
  // Per-space running flag so that a mid-ask in Bond Risk doesn't disable
  // the input in Equity Markets after a tab switch. Held in the panel
  // (kept mounted across switches) so closures can update the right key
  // whatever's currently visible.
  const [runningBySpace, setRunningBySpace] = useState<Record<string, boolean>>({});
  const running = !!runningBySpace[spaceId];
  const markRunning = useCallback((sid: string, v: boolean) => {
    setRunningBySpace((prev) => ({ ...prev, [sid]: v }));
  }, []);

  const sessions = useGenieSessions(spaceId);
  const turns = sessions.active?.turns ?? [];
  const conversationId = sessions.genieConversationId;
  const patchLastTurn = sessions.patchLastTurn;

  // Scroll-anchor behavior. Two principles fix the jumpiness:
  //   1. Streaming updates use behavior:"auto" (instant). Smooth animations
  //      stack badly when polls fire every ~1.2s — each new poll cancels
  //      the in-flight animation and restarts it. Only explicit user
  //      actions (clicking "Jump to latest") use smooth.
  //   2. Track scroll position via ref, not state. setState on every wheel
  //      tick causes re-renders that interact poorly with concurrent scrolls.
  //      We only update React state when crossing the threshold (UI-visible
  //      transitions), and coalesce scroll callbacks with rAF.
  const scrollContainerRef = useRef<HTMLDivElement>(null);
  const bottomRef = useRef<HTMLDivElement>(null);
  const stuckRef = useRef(true);
  const [stuckToBottom, setStuckToBottom] = useState(true);

  const SCROLL_BOTTOM_THRESHOLD = 120; // px from bottom counts as "at bottom"

  useEffect(() => {
    const el = scrollContainerRef.current;
    if (!el) return;
    let rafId = 0;
    const onScroll = () => {
      if (rafId) return; // already queued
      rafId = requestAnimationFrame(() => {
        rafId = 0;
        const distFromBottom = el.scrollHeight - el.scrollTop - el.clientHeight;
        const next = distFromBottom < SCROLL_BOTTOM_THRESHOLD;
        if (next !== stuckRef.current) {
          stuckRef.current = next;
          setStuckToBottom(next); // only re-render on threshold crossing
        }
      });
    };
    el.addEventListener("scroll", onScroll, { passive: true });
    return () => {
      el.removeEventListener("scroll", onScroll);
      if (rafId) cancelAnimationFrame(rafId);
    };
  }, []);

  const scrollToBottom = useCallback((behavior: ScrollBehavior = "smooth") => {
    bottomRef.current?.scrollIntoView({ behavior, block: "end" });
    stuckRef.current = true;
    setStuckToBottom(true);
  }, []);

  // Auto-scroll during streaming: instant, anchored to bottom. Reads the
  // ref (not state) so this effect doesn't re-fire when stuckToBottom flips
  // — only when actual content changes.
  useEffect(() => {
    if (stuckRef.current) {
      bottomRef.current?.scrollIntoView({ behavior: "auto", block: "end" });
    }
  }, [turns, running]);

  // Force re-anchor when the user switches Genie spaces. The scroll
  // container is shared (chat panel stays mounted), so without this we'd
  // land at the previous space's scroll offset against the new content.
  useEffect(() => {
    stuckRef.current = true;
    setStuckToBottom(true);
    bottomRef.current?.scrollIntoView({ behavior: "auto", block: "end" });
    setQuestion(""); // also clear the input so a half-typed question doesn't follow you across spaces
  }, [spaceId]);

  const pollUntilDone = useCallback(
    async (cid: string, mid: string): Promise<GenieMessage | null> => {
      for (let attempt = 0; attempt < POLL_MAX_ATTEMPTS; attempt++) {
        await new Promise((r) => setTimeout(r, POLL_INTERVAL_MS));
        const res = await fetch(
          `/api/genie/spaces/${encodeURIComponent(spaceId)}/conversations/${encodeURIComponent(
            cid,
          )}/messages/${encodeURIComponent(mid)}`,
        );
        if (!res.ok) {
          const body = await res.json().catch(() => ({}));
          throw new Error(body?.error || `Poll failed (${res.status})`);
        }
        const msg = (await res.json()) as GenieMessage;
        patchLastTurn({ message: msg });
        if (TERMINAL.includes(msg.status)) return msg;
      }
      throw new Error("Polling timed out after ~90 seconds");
    },
    [spaceId, patchLastTurn],
  );

  const fetchAttachmentResults = useCallback(
    async (msg: GenieMessage) => {
      const cid = msg.conversation_id;
      const mid = msg.id;
      const attachments = msg.attachments ?? [];
      const queryable = attachments.filter((a) => a.attachment_id && a.query?.query);
      const out: AttachmentResultMap = {};
      await Promise.all(
        queryable.map(async (a) => {
          const aid = a.attachment_id!;
          const res = await fetch(
            `/api/genie/spaces/${encodeURIComponent(spaceId)}/conversations/${encodeURIComponent(
              cid,
            )}/messages/${encodeURIComponent(mid)}/attachments/${encodeURIComponent(
              aid,
            )}/query-result`,
          );
          if (!res.ok) return;
          out[aid] = (await res.json()) as GenieQueryResult;
        }),
      );
      patchLastTurn({ attachmentResults: out });
    },
    [spaceId, patchLastTurn],
  );

  const ask = useCallback(
    async (content: string) => {
      const trimmed = content.trim();
      if (!trimmed || running) return;

      // Snapshot the spaceId AT SUBMIT TIME. If the user switches Genie
      // rooms while we're polling, the closure still writes results back to
      // the original space's localStorage slot, and only flips THAT space's
      // running flag off when done.
      const askingSpaceId = spaceId;

      sessions.startTurn(trimmed);
      setQuestion("");
      markRunning(askingSpaceId, true);
      // Force re-anchor: a newly submitted question SHOULD pull the view to
      // the bottom, even if the user had scrolled up reading prior content.
      stuckRef.current = true;
      setStuckToBottom(true);

      try {
        let cid = conversationId; // null = no Genie convo id yet → start fresh
        let firstMessage: GenieMessage;

        if (!cid) {
          const startRes = await fetch(
            `/api/genie/spaces/${encodeURIComponent(askingSpaceId)}/conversations`,
            {
              method: "POST",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify({ content: trimmed }),
            },
          );
          if (!startRes.ok) {
            const body = await startRes.json().catch(() => ({}));
            throw new Error(body?.error || `Start conversation failed (${startRes.status})`);
          }
          const start = (await startRes.json()) as GenieStartConversationResponse;
          cid = start.conversation.id;
          sessions.setActiveGenieId(cid); // swap pending-<uuid> → real cid
          firstMessage = start.message;
        } else {
          // Follow-up → POST onto the existing conversation.
          const res = await fetch(
            `/api/genie/spaces/${encodeURIComponent(askingSpaceId)}/conversations/${encodeURIComponent(
              cid,
            )}/messages`,
            {
              method: "POST",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify({ content: trimmed }),
            },
          );
          if (!res.ok) {
            const body = await res.json().catch(() => ({}));
            throw new Error(body?.error || `Send message failed (${res.status})`);
          }
          firstMessage = (await res.json()) as GenieMessage;
        }

        patchLastTurn({ message: firstMessage });
        const final = await pollUntilDone(cid, firstMessage.id);
        if (final && final.status === "COMPLETED") {
          await fetchAttachmentResults(final);
        }
      } catch (e) {
        patchLastTurn({ error: e instanceof Error ? e.message : String(e) });
      } finally {
        markRunning(askingSpaceId, false);
      }
    },
    [running, conversationId, spaceId, sessions, patchLastTurn, pollUntilDone, fetchAttachmentResults, markRunning],
  );

  const newConversation = useCallback(() => {
    if (running) return;
    sessions.newConversation();
    stuckRef.current = true;
    setStuckToBottom(true);
  }, [running, sessions]);

  const onKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if ((e.metaKey || e.ctrlKey) && e.key === "Enter") {
      e.preventDefault();
      ask(question);
    }
  };

  useImperativeHandle(ref, () => ({ ask }), [ask]);

  // Show the "Jump to latest" affordance when the user has scrolled up
  // off the bottom and there is something to jump back to.
  const showJumpToLatest = !stuckToBottom && turns.length > 0;
  const hasConversation = turns.length > 0;

  return (
    <div className="h-full flex flex-col bg-slate-50 min-h-0 relative">
      {/* Header — conversation status + history picker + "New" affordance */}
      <div className="shrink-0 px-4 py-2 border-b border-slate-200 bg-white flex items-center gap-2">
        <div className="text-[11px] uppercase tracking-wide text-slate-400 font-medium">
          Conversation
        </div>
        <div className="text-[12px] text-slate-700 truncate min-w-0 flex-1">
          {hasConversation
            ? sessions.active?.title || `${turns.length} turn${turns.length === 1 ? "" : "s"}`
            : "New"}
        </div>
        <ConversationsPicker
          conversations={sessions.conversations}
          activeId={sessions.activeId}
          disabled={running}
          onSwitch={(id) => {
            sessions.switchTo(id);
            stuckRef.current = true;
            setStuckToBottom(true);
          }}
          onDelete={(id) => sessions.deleteConversation(id)}
        />
        <button
          type="button"
          onClick={newConversation}
          disabled={running || !hasConversation}
          className="inline-flex items-center gap-1 px-2 py-1 rounded text-[11.5px] font-medium text-slate-600 hover:text-[color:var(--brand-topbar)] hover:bg-blue-50 disabled:opacity-40 disabled:hover:bg-transparent disabled:hover:text-slate-600 disabled:cursor-not-allowed"
          title="Start a new conversation in this space"
        >
          <Plus className="h-3.5 w-3.5" />
          New
        </button>
        {onToggleInternals ? (
          <button
            type="button"
            onClick={onToggleInternals}
            className="inline-flex items-center justify-center h-7 w-7 rounded hover:bg-slate-100 text-slate-500 hover:text-slate-800"
            title={internalsVisible ? "Hide space internals" : "Show space internals"}
            aria-pressed={internalsVisible}
          >
            {internalsVisible ? (
              <PanelRightClose className="h-4 w-4" />
            ) : (
              <PanelRightOpen className="h-4 w-4" />
            )}
          </button>
        ) : null}
      </div>

      {/* Conversation scroll area */}
      <div ref={scrollContainerRef} className="flex-1 min-h-0 overflow-auto">
        {hasConversation ? (
          <div className="px-4 py-4 space-y-6">
            {turns.map((turn, idx) => (
              <TurnView
                key={turn.id}
                turn={turn}
                isLast={idx === turns.length - 1}
                running={running && idx === turns.length - 1}
              />
            ))}

            <div ref={bottomRef} />
          </div>
        ) : (
          <div className="h-full flex items-center justify-center px-8 text-center text-[12.5px] text-slate-400 italic">
            Ask a question of this space to see Genie's reasoning, SQL,
            results, and follow-up suggestions.
          </div>
        )}
      </div>

      {/* "Jump to latest" — only shown when the user has scrolled up so
          auto-scroll has paused. Click to re-anchor and resume. */}
      {showJumpToLatest ? (
        <button
          type="button"
          onClick={() => scrollToBottom("smooth")}
          className="absolute left-1/2 -translate-x-1/2 bottom-[88px] z-10 inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full bg-white text-[12px] font-medium text-slate-700 shadow-md border border-slate-200 hover:bg-slate-50"
          title="Scroll to latest"
        >
          {running ? (
            <Loader2 className="h-3 w-3 animate-spin text-[color:var(--brand-topbar)]" />
          ) : null}
          Jump to latest
          <ChevronRight className="h-3 w-3 rotate-90" />
        </button>
      ) : null}

      {/* Input — sticky at the bottom */}
      <div className="border-t border-slate-200 bg-white px-4 py-3 shrink-0">
        <div className="flex items-end gap-2">
          <textarea
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            onKeyDown={onKeyDown}
            placeholder="Ask the space a question…   ⌘+Enter to send"
            rows={2}
            className="flex-1 px-3 py-2 text-[13px] border border-slate-200 rounded-md font-sans resize-none focus:outline-none focus:ring-2 focus:ring-[color:var(--brand-topbar)]/30 focus:border-[color:var(--brand-topbar)]"
            disabled={running}
          />
          <button
            type="button"
            onClick={() => ask(question)}
            disabled={running || !question.trim()}
            className="inline-flex items-center gap-1.5 px-3 py-2 rounded text-[12.5px] font-medium text-white bg-[color:var(--brand-topbar)] hover:opacity-90 disabled:opacity-60"
          >
            {running ? (
              <>
                <Loader2 className="h-3.5 w-3.5 animate-spin" />
                Asking
              </>
            ) : (
              <>
                <Send className="h-3.5 w-3.5" />
                Ask
              </>
            )}
          </button>
        </div>
      </div>
    </div>
  );
});

/* ── one turn in the thread ───────────────────────────────────────── */

function TurnView({
  turn,
  isLast,
  running,
}: {
  turn: Turn;
  isLast: boolean;
  running: boolean;
}) {
  const status = turn.message?.status;
  const attachments = turn.message?.attachments ?? [];

  // Status pill is keyed off the panel's `running` flag (true while the ask
  // Promise is in flight). Don't read `message.status` for visibility —
  // Genie sometimes lingers on ASKING_AI even after attachments are fully
  // populated, and we don't want a stuck pill after the answer is done.
  // The status value still drives the pill's *label* (when running).
  const showStatusPill = isLast && running;

  return (
    <div className="space-y-3">
      <UserBubble question={turn.question} />

      {showStatusPill && status ? <StatusPill status={status} /> : null}

      {attachments.map((a, idx) => {
        const aid = a.attachment_id ?? `${turn.id}-${idx}`;
        const result = a.attachment_id ? turn.attachmentResults[a.attachment_id] : undefined;
        // Pre-render placeholders for the reasoning + SQL boxes while
        // this turn is still working, so the layout doesn't pop as
        // content fills in across polls.
        const isLoading = isLast && running;
        return <AttachmentBlock key={aid} attachment={a} result={result} isLoading={isLoading} />;
      })}

      {status === "COMPLETED" && attachments.length === 0 ? (
        <Notice tone="neutral">
          Genie completed but returned no attachments. It may have asked for
          clarification — try rephrasing the question.
        </Notice>
      ) : null}

      {turn.error ? <Notice tone="error">{turn.error}</Notice> : null}
      {/* Genie sometimes returns an empty `error: {}` object even on success.
          Only surface a notice when there's actually a message or code. */}
      {turn.message?.error?.message || turn.message?.error?.error_code ? (
        <Notice tone="error">
          {turn.message.error?.message || turn.message.error?.error_code}
        </Notice>
      ) : null}
    </div>
  );
}


/* ── per-attachment block ─────────────────────────────────────────── */

function AttachmentBlock({
  attachment,
  result,
  isLoading,
}: {
  attachment: GenieAttachment;
  result?: GenieQueryResult;
  /** True while the parent turn is still polling. Drives placeholder
   *  visibility for the Reasoning / SQL expanders so they don't pop in
   *  later. */
  isLoading: boolean;
}) {
  const text = attachment.text?.content;
  const sql = attachment.query?.query;
  const description = attachment.query?.description;
  const thoughts = attachment.query?.thoughts;
  const isTrusted = !!attachment.query?.parameters;
  const suggested = attachment.suggested_questions?.questions;
  const isQueryAttachment = !!attachment.query;

  // Suggested-question chips can arrive as their own attachment (no query)
  if (suggested && suggested.length > 0) {
    return <SuggestedFollowups items={suggested} />;
  }

  // Reasoning and SQL boxes are pre-rendered as placeholders for any
  // query attachment while the turn is loading, so the layout footprint
  // is stable and content fills in behind closed expanders rather than
  // inserting new rows.
  const showReasoning = (thoughts && thoughts.length > 0) || (isQueryAttachment && isLoading);
  const showSql = !!sql || (isQueryAttachment && isLoading);

  return (
    <div className="space-y-2">
      {/* Plain text response (clarifications / chat text). Genie returns
          Markdown — bold, lists, headings — render it as such. */}
      {text ? (
        <div className="px-4 py-3 bg-white border border-slate-200 rounded-md text-[13px] text-slate-800 shadow-sm">
          <MarkdownBody source={text} />
        </div>
      ) : null}

      {/* Natural-language description Genie wrote about what it did.
          Only the CERTIFIED badge is shown — generated answers are the
          default state and don't need a label. */}
      {description ? (
        <div className="px-4 py-3 bg-white border border-slate-200 rounded-md text-[13px] text-slate-800 leading-snug shadow-sm">
          {isTrusted ? (
            <div className="inline-flex items-center gap-1 mb-2 text-[10px] uppercase tracking-wide font-semibold text-emerald-700 bg-emerald-50 border border-emerald-200 rounded px-1.5 py-0.5">
              <ShieldCheck className="h-3 w-3" />
              Certified answer
            </div>
          ) : null}
          <MarkdownBody source={description} />
        </div>
      ) : null}

      {/* Reasoning steps — pre-rendered placeholder if still loading. */}
      {showReasoning ? (
        <ThoughtsExpander thoughts={thoughts ?? []} loading={isLoading && (!thoughts || thoughts.length === 0)} />
      ) : null}

      {/* SQL — pre-rendered placeholder if still loading. */}
      {showSql ? <SqlExpander sql={sql ?? ""} loading={isLoading && !sql} /> : null}

      {/* Results — always visible when present */}
      {result?.statement_response ? <ResultView result={result} /> : null}
    </div>
  );
}

/** Genie returns Markdown in the `text` and `description` fields. Render
 *  with GFM (tables + task lists) and small typographic overrides so it
 *  blends with the chat panel instead of looking like a doc page. */
function MarkdownBody({ source }: { source: string }) {
  return (
    <div className="genie-md text-[13px] leading-snug text-slate-800">
      <ReactMarkdown
        remarkPlugins={[remarkGfm]}
        components={{
          p: (props) => <p className="my-1.5 first:mt-0 last:mb-0" {...props} />,
          ul: (props) => <ul className="my-1.5 ml-4 list-disc space-y-0.5" {...props} />,
          ol: (props) => <ol className="my-1.5 ml-5 list-decimal space-y-0.5" {...props} />,
          li: (props) => <li className="" {...props} />,
          strong: (props) => <strong className="font-semibold text-slate-900" {...props} />,
          em: (props) => <em className="italic text-slate-700" {...props} />,
          code: (props) => (
            <code
              className="px-1 py-0.5 rounded bg-slate-100 font-mono text-[11.5px] text-slate-700"
              {...props}
            />
          ),
          a: (props) => (
            <a className="text-[color:var(--brand-topbar)] hover:underline" target="_blank" rel="noreferrer noopener" {...props} />
          ),
          h1: (props) => <h3 className="mt-2 mb-1 text-[14px] font-semibold text-slate-900" {...props} />,
          h2: (props) => <h4 className="mt-2 mb-1 text-[13px] font-semibold text-slate-900" {...props} />,
          h3: (props) => <h5 className="mt-1.5 mb-0.5 text-[12.5px] font-semibold text-slate-900" {...props} />,
          table: (props) => (
            <div className="my-1.5 overflow-x-auto">
              <table className="text-[12px] border-collapse" {...props} />
            </div>
          ),
          th: (props) => <th className="px-2 py-1 border border-slate-200 bg-slate-50 text-left font-semibold" {...props} />,
          td: (props) => <td className="px-2 py-1 border border-slate-200" {...props} />,
        }}
      >
        {source}
      </ReactMarkdown>
    </div>
  );
}

/* ── collapsible expanders ────────────────────────────────────────── */

function ThoughtsExpander({ thoughts, loading = false }: { thoughts: GenieThought[]; loading?: boolean }) {
  const [open, setOpen] = useState(false);
  return (
    <details
      className="bg-white border border-slate-200 rounded-md overflow-hidden shadow-sm"
      open={open}
      onToggle={(e) => setOpen((e.target as HTMLDetailsElement).open)}
    >
      <summary className="flex items-center gap-1.5 px-3 py-2 cursor-pointer hover:bg-slate-50 text-[11.5px] text-slate-600 select-none">
        <ChevronRight
          className={`h-3.5 w-3.5 text-slate-400 transition-transform ${open ? "rotate-90" : ""}`}
        />
        <Brain className="h-3.5 w-3.5 text-slate-500" />
        <span className="uppercase tracking-wide font-medium">Reasoning</span>
        {loading ? (
          <span className="ml-auto inline-flex items-center gap-1 text-[10.5px] text-slate-400 normal-case tracking-normal font-normal">
            <Loader2 className="h-3 w-3 animate-spin" />
            generating…
          </span>
        ) : null}
      </summary>
      <div className="px-4 py-2 border-t border-slate-100 space-y-2">
        {thoughts.length > 0 ? (
          thoughts.map((t, i) => (
            <div key={i}>
              <div className="text-[10px] uppercase tracking-wide text-slate-400 font-semibold">
                {(t.thought_type ?? "thought").replace(/^THOUGHT_TYPE_/, "").replace(/_/g, " ").toLowerCase()}
              </div>
              <div className="text-[12px] text-slate-700 whitespace-pre-wrap">{t.content}</div>
            </div>
          ))
        ) : (
          <div className="text-[11.5px] text-slate-400 italic">Waiting on Genie's reasoning…</div>
        )}
      </div>
    </details>
  );
}

/** Pretty-print Genie's single-line SQL. Genie returns the query verbatim
 *  as one line which is hard to read; sql-formatter's `spark` dialect
 *  matches Databricks SQL closely enough (CTEs, MEASURE(), backticks all
 *  format cleanly). Falls back to the raw string on parse failure. */
function prettifySql(sql: string): string {
  try {
    return formatSql(sql, {
      language: "spark",
      keywordCase: "upper",
      tabWidth: 2,
      linesBetweenQueries: 1,
    });
  } catch {
    return sql;
  }
}

function SqlExpander({ sql, loading = false }: { sql: string; loading?: boolean }) {
  const [open, setOpen] = useState(false);
  const formatted = sql ? prettifySql(sql) : "";
  return (
    <details
      className="bg-white border border-slate-200 rounded-md overflow-hidden shadow-sm"
      open={open}
      onToggle={(e) => setOpen((e.target as HTMLDetailsElement).open)}
    >
      <summary className="flex items-center gap-1.5 px-3 py-2 cursor-pointer hover:bg-slate-50 text-[11.5px] text-slate-600 select-none">
        <ChevronRight
          className={`h-3.5 w-3.5 text-slate-400 transition-transform ${open ? "rotate-90" : ""}`}
        />
        <Code2 className="h-3.5 w-3.5 text-slate-500" />
        <span className="uppercase tracking-wide font-medium">SQL</span>
        {loading ? (
          <span className="ml-auto inline-flex items-center gap-1 text-[10.5px] text-slate-400 normal-case tracking-normal font-normal">
            <Loader2 className="h-3 w-3 animate-spin" />
            generating…
          </span>
        ) : null}
      </summary>
      {formatted ? (
        <pre className="px-4 py-3 bg-slate-50 border-t border-slate-100 text-[11.5px] font-mono whitespace-pre overflow-x-auto text-slate-700 leading-relaxed">
          {formatted}
        </pre>
      ) : (
        <div className="px-4 py-3 bg-slate-50 border-t border-slate-100 text-[11.5px] text-slate-400 italic">
          Waiting on Genie's generated SQL…
        </div>
      )}
    </details>
  );
}

/* ── suggested follow-ups ────────────────────────────────────────── */

function SuggestedFollowups({
  items,
}: {
  items: NonNullable<NonNullable<GenieAttachment["suggested_questions"]>["questions"]>;
}) {
  const labels = items
    .map((q) => (typeof q === "string" ? q : q?.content ?? ""))
    .filter((s) => s.length > 0);
  if (labels.length === 0) return null;
  return (
    <div className="pt-1">
      <div className="text-[10.5px] uppercase tracking-wide text-slate-400 font-medium mb-1.5">
        Suggested follow-ups
      </div>
      <div className="flex flex-wrap gap-1.5">
        {labels.map((label, i) => (
          <span
            key={i}
            className="inline-flex items-center px-2.5 py-1 rounded-full border border-slate-200 bg-white text-[11.5px] text-slate-700"
          >
            {label}
          </span>
        ))}
      </div>
    </div>
  );
}

/* ── pieces ──────────────────────────────────────────────────────── */

function UserBubble({ question }: { question: string }) {
  return (
    <div className="flex justify-end">
      <div className="max-w-[85%] px-3 py-2 rounded-2xl rounded-br-sm bg-[color:var(--brand-topbar)] text-white text-[13px] leading-snug shadow-sm">
        {question}
      </div>
    </div>
  );
}

function StatusPill({ status }: { status: GenieMessageStatus }) {
  const isDone = status === "COMPLETED";
  const isErr = status === "FAILED" || status === "CANCELLED";
  const isRunning = !isDone && !isErr;
  if (isDone) {
    return (
      <div className="inline-flex items-center gap-1.5 px-2 py-0.5 text-[11px] font-medium text-emerald-700">
        <CheckCircle2 className="h-3 w-3" />
        {STATUS_LABEL[status]}
      </div>
    );
  }
  return (
    <div
      className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full border text-[11.5px] font-medium ${
        isErr
          ? "bg-red-50 border-red-200 text-red-800"
          : "bg-blue-50 border-blue-200 text-blue-800"
      }`}
    >
      {isRunning ? <Loader2 className="h-3 w-3 animate-spin" /> : null}
      {isErr ? <AlertCircle className="h-3 w-3" /> : null}
      {STATUS_LABEL[status]}
    </div>
  );
}

function Notice({
  tone,
  children,
}: {
  tone: "neutral" | "error";
  children: React.ReactNode;
}) {
  const klass =
    tone === "error"
      ? "bg-red-50 border-red-200 text-red-700"
      : "bg-white border-slate-200 text-slate-600";
  return (
    <div className={`flex items-start gap-2 px-3 py-2 border rounded-md text-[12.5px] ${klass}`}>
      {tone === "error" ? <AlertCircle className="h-3.5 w-3.5 mt-0.5 shrink-0" /> : null}
      <span className="whitespace-pre-wrap break-words">{children}</span>
    </div>
  );
}

function ResultView({ result }: { result: GenieQueryResult }) {
  const manifest = result.statement_response?.manifest;
  const cols = manifest?.schema?.columns ?? [];
  const rows = result.statement_response?.result?.data_array ?? [];
  if (cols.length === 0) {
    return (
      <Notice tone="neutral">Statement completed but no result rows were returned.</Notice>
    );
  }
  const total = manifest?.total_row_count ?? rows.length;

  // Rules-based chart inference. Returns null on shapes we can't render
  // confidently — we'll wire the LLM fallback later for those cases.
  const colsForInference = cols.map((c) => ({
    name: c.name,
    type: c.type_text ?? c.type_name ?? "",
  }));
  const chartSpec = useMemo(() => inferChart(colsForInference, rows.length), [colsForInference, rows.length]);
  const records = useMemo(
    () => (chartSpec ? rowsToRecords(colsForInference, rows) : []),
    [chartSpec, colsForInference, rows],
  );

  // Default to Chart when we have a confident pick; otherwise Table.
  const [view, setView] = useState<"chart" | "table">(chartSpec ? "chart" : "table");

  return (
    <div className="border border-slate-200 rounded-md overflow-hidden bg-white shadow-sm">
      <div className="px-3 py-1.5 bg-slate-50 border-b border-slate-200 flex items-center justify-between gap-2">
        <div className="text-[11px] uppercase tracking-wide text-slate-500 font-medium">
          Result
        </div>
        <div className="flex items-center gap-2">
          {chartSpec ? (
            <div className="inline-flex rounded-md border border-slate-200 bg-white overflow-hidden">
              <button
                type="button"
                onClick={() => setView("chart")}
                className={`inline-flex items-center gap-1 px-2 py-0.5 text-[10.5px] font-medium ${
                  view === "chart"
                    ? "bg-[color:var(--brand-topbar)] text-white"
                    : "text-slate-600 hover:text-slate-900 hover:bg-slate-50"
                }`}
                title="Show chart"
              >
                <BarChart3 className="h-3 w-3" />
                Chart
              </button>
              <button
                type="button"
                onClick={() => setView("table")}
                className={`inline-flex items-center gap-1 px-2 py-0.5 text-[10.5px] font-medium border-l border-slate-200 ${
                  view === "table"
                    ? "bg-[color:var(--brand-topbar)] text-white"
                    : "text-slate-600 hover:text-slate-900 hover:bg-slate-50"
                }`}
                title="Show table"
              >
                <TableIcon className="h-3 w-3" />
                Table
              </button>
            </div>
          ) : null}
          <div className="text-[11px] text-slate-500">
            <span className="font-semibold text-slate-700">{total.toLocaleString()}</span>{" "}
            {total === 1 ? "row" : "rows"}
            {manifest?.truncated ? " · truncated" : ""}
          </div>
        </div>
      </div>
      {chartSpec && view === "chart" ? (
        <div className="max-h-64 overflow-auto">
          <GenieResultChart spec={chartSpec} columns={colsForInference} records={records} />
        </div>
      ) : (
        <div className="max-h-64 overflow-auto">
          <table className="w-full text-[12px]">
            <thead className="sticky top-0 bg-slate-50 border-b border-slate-200 z-10">
              <tr>
                {cols.map((c) => (
                  <th
                    key={c.name}
                    className="px-3 py-1.5 text-left font-semibold text-slate-700 align-top whitespace-nowrap"
                  >
                    <div>{c.name}</div>
                    <div className="text-[10px] font-mono font-normal text-slate-400 uppercase tracking-wide">
                      {c.type_text ?? c.type_name ?? ""}
                    </div>
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {rows.map((row, ri) => (
                <tr key={ri} className="border-t border-slate-100 hover:bg-slate-50">
                  {cols.map((c, ci) => {
                    const v = (row as unknown[])[ci];
                    const isNumber = typeof v === "number";
                    const display = v == null ? "—" : String(v);
                    return (
                      <td
                        key={ci}
                        className={`px-3 py-1 align-top text-slate-700 ${isNumber ? "text-right font-mono" : ""}`}
                      >
                        {v == null ? <span className="text-slate-300">{display}</span> : display}
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

/* ── conversations picker (dropdown of past threads for this space) ──── */

function ConversationsPicker({
  conversations,
  activeId,
  disabled,
  onSwitch,
  onDelete,
}: {
  conversations: StoredConversation[];
  activeId: string | null;
  disabled: boolean;
  onSwitch: (id: string) => void;
  onDelete: (id: string) => void;
}) {
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);

  // Close on outside click / Escape.
  useEffect(() => {
    if (!open) return;
    const onDoc = (e: MouseEvent) => {
      if (!ref.current?.contains(e.target as Node)) setOpen(false);
    };
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setOpen(false);
    };
    document.addEventListener("mousedown", onDoc);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("mousedown", onDoc);
      document.removeEventListener("keydown", onKey);
    };
  }, [open]);

  if (conversations.length === 0) return null;

  return (
    <div className="relative" ref={ref}>
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        disabled={disabled}
        className="inline-flex items-center gap-1 px-2 py-1 rounded text-[11.5px] font-medium text-slate-600 hover:text-[color:var(--brand-topbar)] hover:bg-blue-50 disabled:opacity-40 disabled:hover:bg-transparent disabled:hover:text-slate-600 disabled:cursor-not-allowed"
        title="Past conversations in this space"
      >
        <History className="h-3.5 w-3.5" />
        History
        <span className="ml-0.5 inline-flex items-center justify-center h-4 min-w-4 px-1 rounded-full text-[10px] font-semibold leading-none bg-slate-200 text-slate-600">
          {conversations.length}
        </span>
      </button>
      {open ? (
        <div className="absolute right-0 mt-1 w-80 max-h-96 overflow-auto bg-white border border-slate-200 rounded-md shadow-lg z-20">
          <div className="px-3 py-2 border-b border-slate-100 text-[10.5px] uppercase tracking-wide text-slate-400 font-semibold">
            Past conversations
          </div>
          <ul className="py-1">
            {conversations.map((c) => {
              const isActive = c.id === activeId;
              return (
                <li key={c.id} className="px-1">
                  <div
                    className={`group flex items-start gap-2 px-2 py-1.5 rounded ${
                      isActive ? "bg-blue-50" : "hover:bg-slate-50"
                    }`}
                  >
                    <button
                      type="button"
                      onClick={() => {
                        onSwitch(c.id);
                        setOpen(false);
                      }}
                      className="flex-1 min-w-0 text-left"
                    >
                      <div
                        className={`text-[12.5px] truncate ${
                          isActive ? "font-medium text-[color:var(--brand-topbar)]" : "text-slate-800"
                        }`}
                      >
                        {c.title}
                      </div>
                      <div className="mt-0.5 text-[10.5px] text-slate-400">
                        {c.turns.length} turn{c.turns.length === 1 ? "" : "s"} ·{" "}
                        {new Date(c.updatedAt).toLocaleDateString(undefined, {
                          month: "short",
                          day: "numeric",
                        })}
                      </div>
                    </button>
                    <button
                      type="button"
                      onClick={(e) => {
                        e.stopPropagation();
                        onDelete(c.id);
                      }}
                      className="opacity-0 group-hover:opacity-100 p-1 rounded text-slate-400 hover:text-red-600 hover:bg-red-50"
                      title="Delete conversation"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </div>
                </li>
              );
            })}
          </ul>
        </div>
      ) : null}
    </div>
  );
}
