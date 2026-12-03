"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { usePathname } from "next/navigation";
import Link from "next/link";
import {
  Check,
  ChevronLeft,
  ChevronRight,
  History,
  Plus,
  Send,
  Sparkles,
  Square,
  Trash2,
  X,
} from "lucide-react";
import ReactMarkdown from "react-markdown";
import { BrandedText } from "@/components/helix/branded-text";
import { usePageActions, type PageAction } from "@/components/helix/page-actions";
import remarkGfm from "remark-gfm";
import { resolveGrounding, type Grounding, type GroundingSource } from "@/lib/ai-grounding";
import { useBrand } from "@/components/helix/brand-context";
import {
  clearAllConversations,
  createConversation,
  deleteConversation,
  ensureActiveConversation,
  getActiveConversationId,
  loadConversations,
  loadMessages,
  saveMessages,
  setActiveConversationId,
  type ConversationMeta,
  type StoredMessage,
} from "@/lib/ai-conversations";
import { usePersona } from "@/components/helix/persona-context";
import { useIsMobile } from "@/hooks/use-mobile";
import { personaDisplayName, personaInitials, personaToneHint, type Persona } from "@/lib/personas";
import { WhyDatabricks } from "@/components/helix/why-databricks";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";

type Message = StoredMessage & {
  /** Persona id active when the message was sent. Drives the
   *  "switched to <persona>" divider in the thread. */
  personaAt?: string;
};

const STORAGE_KEY = "helix-ai-dock-collapsed";

/**
 * Persistent right-side AI dock — the Helix ambient companion.
 *
 * Lives inside HelixShell, so it's present on every routed page. Resolves
 * its grounding from the current pathname (lib/ai-grounding.resolveGrounding)
 * and re-anchors as the user navigates. Has two visual states:
 *
 *   - expanded  (~420px) — full chat + suggested prompts + chip strip
 *   - collapsed (~44px rail) — vertical "Helix AI" label + sparkle icon
 *
 * Collapse preference + chat thread persist in localStorage so the
 * companion feels continuous across page navigations and reloads.
 */
export function AskHelixDock() {
  const pathname = usePathname() ?? "/";
  const { persona } = usePersona();
  const { brand } = useBrand();
  // Persona is part of grounding inputs so the dock re-anchors when the
  // demo presenter switches identity via the Demo Setup menu — suggested
  // prompts swap, the MAS sees the new persona context, and the chip
  // strip reflects the active subscriber's voice.
  const grounding = useMemo(
    () => resolveGrounding(pathname, persona, brand.name),
    [pathname, persona, brand.name],
  );

  // Phase 2.5 — read the active page's action manifest. The LLM sees
  // these as a tool catalog; emitted action blocks dispatch via this hook.
  const { actions: pageActions, dispatch: dispatchPageAction } = usePageActions();

  const [collapsed, setCollapsed] = useState(false);
  const [hydrated, setHydrated] = useState(false);
  const [conversations, setConversations] = useState<ConversationMeta[]>([]);
  const [activeId, setActiveId] = useState<string | null>(null);
  const [messages, setMessages] = useState<Message[]>([]);
  const [input, setInput] = useState("");
  // Per-conversation streaming. Each conversation can have at most one turn
  // in flight; multiple conversations can stream concurrently (ChatGPT-style).
  // `streamingIds` drives the UI; `inflightRef` holds each turn's
  // AbortController keyed by conversation id so Stop / delete can target the
  // right one. `streaming` (below) is the derived flag for the ACTIVE
  // conversation — the only one the open dock is rendering.
  const [streamingIds, setStreamingIds] = useState<Set<string>>(() => new Set());
  const inflightRef = useRef<Map<string, AbortController>>(new Map());
  // Live mirror of activeId for the async send loop: lets a still-streaming
  // turn know whether its conversation is the one currently on screen (so it
  // only writes to React state when visible) without being a hook dependency.
  const activeIdRef = useRef<string | null>(null);
  const threadRef = useRef<HTMLDivElement>(null);

  const streaming = activeId != null && streamingIds.has(activeId);

  const markStreaming = useCallback((id: string, on: boolean) => {
    setStreamingIds((prev) => {
      if (on === prev.has(id)) return prev;
      const next = new Set(prev);
      if (on) next.add(id);
      else next.delete(id);
      return next;
    });
  }, []);

  // Hydrate persisted state on mount: collapse pref + active conversation +
  // its messages. Migrates the legacy single-thread key on first run.
  useEffect(() => {
    try {
      const c = localStorage.getItem(STORAGE_KEY);
      if (c === "1") setCollapsed(true);
    } catch {}
    const id = ensureActiveConversation();
    setActiveId(id);
    setConversations(loadConversations());
    setMessages(loadMessages(id));
    setHydrated(true);
  }, []);

  // Persist collapse pref.
  useEffect(() => {
    if (!hydrated) return;
    try {
      localStorage.setItem(STORAGE_KEY, collapsed ? "1" : "0");
    } catch {}
  }, [collapsed, hydrated]);

  // Persist messages of the active conversation.
  useEffect(() => {
    if (!hydrated || !activeId) return;
    saveMessages(activeId, messages);
    setConversations(loadConversations());
  }, [messages, activeId, hydrated]);

  // Keep the ref in sync so the async send loop can tell, at any moment,
  // whether its conversation is the one currently on screen.
  useEffect(() => {
    activeIdRef.current = activeId;
  }, [activeId]);

  // Auto-scroll on new content.
  useEffect(() => {
    const el = threadRef.current;
    if (!el) return;
    el.scrollTop = el.scrollHeight;
  }, [messages, streaming, collapsed]);

  // NOTE: navigation no longer aborts an in-flight turn. With per-conversation
  // streaming, a turn keeps running against the conversation (and page) it
  // started on, its answer is committed back to that thread, and the send
  // guard is now per-conversation — so the old "abort on pathname change so
  // the next click isn't dropped" workaround is unnecessary and would only
  // throw away an answer the user is waiting on. Each message keeps its own
  // `groundedAt`, so history stays accurate even after navigating away.

  const send = useCallback(
    async (question: string, atGrounding: Grounding) => {
      const q = question.trim();
      // Pin the conversation this turn belongs to. The user may switch the
      // dock to another conversation while this turn streams; all writes
      // below target this ORIGIN conversation, not whatever is active when
      // the request settles. The in-flight guard is per-conversation: a
      // second turn is blocked only within the SAME conversation — other
      // conversations stream concurrently.
      const turnConvId = activeId;
      if (!q || !turnConvId || inflightRef.current.has(turnConvId)) return;
      const turnStart = Date.now();
      const userMsg: Message = {
        id: `u-${turnStart}`,
        role: "user",
        content: q,
        groundedAt: atGrounding.id,
        groundedAtName: atGrounding.name,
        personaAt: persona.id,
        createdAt: turnStart,
      };
      const assistantId = `a-${turnStart}`;
      const assistantMsg: Message = {
        id: assistantId,
        role: "assistant",
        content: "",
        groundedAt: atGrounding.id,
        groundedAtName: atGrounding.name,
        personaAt: persona.id,
        createdAt: turnStart,
      };
      setMessages((prev) => [...prev, userMsg, assistantMsg]);
      setInput("");
      markStreaming(turnConvId, true);

      const controller = new AbortController();
      inflightRef.current.set(turnConvId, controller);

      // Render a streamed update for THIS turn. If its conversation is on
      // screen, update React state (the persist effect mirrors it to
      // localStorage). If the user has switched away, write progress straight
      // to the origin conversation's store so switching back shows the latest
      // content — and live tokens re-attach because the assistant message id
      // matches what loadMessages() returns.
      const renderTurn = (content: string) => {
        if (turnConvId === activeIdRef.current) {
          setMessages((prev) =>
            prev.map((m) => (m.id === assistantId ? { ...m, content } : m)),
          );
        } else {
          saveMessages(turnConvId, [
            ...messages,
            userMsg,
            { ...assistantMsg, content },
          ]);
        }
      };

      let finalAssistantContent = "";
      let turnError: string | null = null;

      try {
        const res = await fetch("/api/ai/product-qa/", {
          method: "POST",
          signal: controller.signal,
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            grounding: {
              kind: atGrounding.kind,
              name: atGrounding.name,
              description: atGrounding.description,
              identifier: atGrounding.identifier,
              context: atGrounding.context,
            },
            messages: [...messages, userMsg].map((m) => ({ role: m.role, content: m.content })),
            // Active page's action manifest — the LLM sees this as a tool
            // catalog and may emit one or more fenced ```action JSON``` blocks.
            // Includes isActive (so LLM avoids no-op proposals) and argsSchema
            // (for parametric actions where the LLM authors values).
            actions: pageActions.map((a) => ({
              id: a.id,
              label: a.label,
              description: a.description,
              isActive: a.isActive,
              argsSchema: a.argsSchema,
            })),
            // Brand name so the LLM uses the current company label
            // (Bloomberg, S&P, etc. — whatever the presenter set via the
            // Demo Setup gear), not the hardcoded "Helix".
            brand: brand.name,
          }),
        });
        if (!res.ok || !res.body) {
          const txt = await res.text().catch(() => `HTTP ${res.status}`);
          turnError = txt;
          finalAssistantContent = `Sorry — I couldn't answer that (${txt}).`;
          setMessages((prev) =>
            prev.map((m) => (m.id === assistantId ? { ...m, content: finalAssistantContent } : m)),
          );
          return;
        }
        const reader = res.body.getReader();
        const decoder = new TextDecoder();
        let acc = "";
        while (true) {
          const { value, done } = await reader.read();
          if (done) break;
          acc += decoder.decode(value, { stream: true });
          renderTurn(acc);
          // Defensive in-stream cutoff: once we have a complete action
          // fence + meaningful trailing prose (>40 chars past the fence
          // close), abort the network stream. The LLM occasionally
          // ignores the "Stop after the fence" rule and keeps narrating
          // outcomes; without this, `streaming` stays true while the
          // post-fence prose is generated and downloaded (and then
          // discarded by the truncation below). The user sees the Stop
          // button stuck active for several seconds after the pill
          // renders. Aborting forces the finally block to fire and the
          // dock to flip out of streaming state immediately.
          const fenceScan = [...acc.matchAll(/```action[\s\S]*?```/g)];
          if (fenceScan.length > 0) {
            const last = fenceScan[fenceScan.length - 1];
            const closeAt = (last.index ?? 0) + last[0].length;
            const trailing = acc.slice(closeAt);
            if (trailing.length > 40) {
              controller.abort();
              break;
            }
          }
        }
        // Post-stream: cap at the close of the LAST completed action fence.
        // The LLM sometimes narrates "Applied! Here's the result..." after
        // the action block even though the system prompt forbids it. We
        // trim that tail so the user sees: copy → pills → end. Supports
        // multiple chained fences (apply + save in one turn).
        const fences = [...acc.matchAll(/```action[\s\S]*?```/g)];
        if (fences.length > 0) {
          const last = fences[fences.length - 1];
          const cutAt = (last.index ?? 0) + last[0].length;
          acc = acc.slice(0, cutAt);
          renderTurn(acc);
        }
        finalAssistantContent = acc;
        // Phase 2.5 — action blocks are proposed in the chat, NOT
        // auto-fired. The ActionPill component (rendered by the markdown
        // renderer for ```action``` blocks) shows Apply / Dismiss buttons;
        // the human is the final approver.
      } catch (err) {
        if ((err as Error).name !== "AbortError") {
          const msg = err instanceof Error ? err.message : String(err);
          turnError = msg;
          finalAssistantContent = finalAssistantContent || `Sorry — something went wrong: ${msg}`;
          setMessages((prev) =>
            prev.map((m) =>
              m.id === assistantId
                ? { ...m, content: m.content || finalAssistantContent }
                : m,
            ),
          );
        }
      } finally {
        markStreaming(turnConvId, false);
        inflightRef.current.delete(turnConvId);

        // Durably commit the completed turn to its ORIGIN conversation's
        // local store. The streaming setMessages writes are keyed by
        // assistantId, so if the user switched the dock to another
        // conversation mid-stream those writes no-op against the other
        // thread's state and the answer would be lost. Writing it here keeps
        // the answer intact when the user switches back. (Idempotent when the
        // user never left — the persist effect already saved the same turn.)
        if (turnConvId && finalAssistantContent) {
          const turnMessages = [
            ...messages,
            userMsg,
            { ...assistantMsg, content: finalAssistantContent },
          ];
          saveMessages(turnConvId, turnMessages);
          setConversations(loadConversations());
        }

        // Fire-and-forget persist to Lakebase. localStorage is the fast UI
        // cache; Lakebase makes the conversation durable + visible to the
        // governance dashboard. If Lakebase isn't configured the endpoint
        // returns 204 and this no-ops.
        const convoId = turnConvId;
        if (convoId && finalAssistantContent) {
          const turnEnd = Date.now();
          const title =
            messages.length === 0 ? q.slice(0, 120).replace(/\s+/g, " ").trim() : undefined;
          void fetch("/api/chat/append", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
              conversation_id: convoId,
              persona_id: persona.id,
              title,
              messages: [
                {
                  role: "user",
                  content: q,
                  pathname,
                },
                {
                  role: "assistant",
                  content: finalAssistantContent,
                  pathname,
                  latency_ms: turnEnd - turnStart,
                  error: turnError,
                },
              ],
            }),
          }).catch(() => {
            // swallow — Lakebase persistence is best-effort.
          });
        }
      }
    },
    // pageActions + brand MUST be in deps. Without pageActions, send()
    // captures a stale empty array on first render — the POST body
    // ends up with `actions: []`, the API routes to the MAS supervisor
    // (not the action-aware FM endpoint), and the response comes back
    // as analyst prose with no action proposal.
    [messages, persona, pathname, activeId, pageActions, brand, markStreaming],
  );

  // Stop only the ACTIVE conversation's in-flight turn — other conversations
  // keep streaming. finally still fires (AbortError is swallowed) so the
  // partial answer is committed to its thread.
  const stop = useCallback(() => {
    const id = activeIdRef.current;
    if (id) inflightRef.current.get(id)?.abort();
  }, []);

  // Listen for `helix:ask` events — an agent tile or any in-app surface can
  // dispatch one to open the dock with a pre-filled question. If
  // `detail.autoSend` is true the question fires immediately; otherwise it
  // just lands in the input for the subscriber to review and send.
  useEffect(() => {
    function onAsk(e: Event) {
      const detail = (e as CustomEvent<{ question?: string; autoSend?: boolean }>).detail || {};
      const q = (detail.question ?? "").trim();
      if (!q) return;
      setCollapsed(false);
      setInput(q);
      if (detail.autoSend) {
        window.setTimeout(() => send(q, grounding), 0);
      }
    }
    window.addEventListener("helix:ask", onAsk as EventListener);
    return () => window.removeEventListener("helix:ask", onAsk as EventListener);
  }, [grounding, send]);

  /** Start a brand-new conversation, preserving the current one in history. */
  const newConversation = useCallback(() => {
    // Already on a blank conversation? Don't spawn another empty draft — just
    // stay put (matches ChatGPT's "New chat" when the current chat is empty).
    // This is what keeps duplicate "New conversation" rows from piling up.
    if (messages.length === 0) return;
    // Don't abort an in-flight turn — it belongs to the previous conversation
    // and its finally block commits the finished answer back to that thread,
    // so starting a fresh conversation no longer truncates the answer you were
    // waiting on.
    const conv = createConversation();
    setActiveId(conv.id);
    setMessages([]);
    setConversations(loadConversations());
  }, [messages.length]);

  /** Switch to a previously persisted conversation. */
  const switchConversation = useCallback(
    (id: string) => {
      if (id === activeId) return;
      // Switching the view never aborts anything. The previous conversation's
      // turn (if any) keeps streaming in the background and commits its answer
      // to that thread; the one we're switching to may also be mid-stream, in
      // which case live tokens re-attach via the matching assistant id.
      setActiveConversationId(id);
      setActiveId(id);
      setMessages(loadMessages(id));
    },
    [activeId],
  );

  /** Delete a conversation; if active, switch to next-most-recent or fresh. */
  const removeConversation = useCallback(
    (id: string) => {
      // If the deleted conversation has a turn in flight, abort it and clear
      // its streaming state — there's no thread left to commit an answer to.
      inflightRef.current.get(id)?.abort();
      inflightRef.current.delete(id);
      markStreaming(id, false);
      deleteConversation(id);
      const list = loadConversations();
      setConversations(list);
      if (id === activeId) {
        const nextId = getActiveConversationId();
        if (nextId) {
          setActiveId(nextId);
          setMessages(loadMessages(nextId));
        } else {
          const conv = createConversation();
          setActiveId(conv.id);
          setMessages([]);
          setConversations(loadConversations());
        }
      }
    },
    [activeId, markStreaming],
  );

  /** Wipe every conversation and start fresh. Aborts any in-flight turns. */
  const clearAll = useCallback(() => {
    for (const c of inflightRef.current.values()) c.abort();
    inflightRef.current.clear();
    setStreamingIds(new Set());
    clearAllConversations();
    const conv = createConversation();
    setActiveId(conv.id);
    setMessages([]);
    setConversations(loadConversations());
  }, []);

  const isMobile = useIsMobile();
  const [mobileOpen, setMobileOpen] = useState(false);

  // Body shared by the desktop side-panel and the mobile full-screen sheet.
  // Only ONE renders per environment (the isMobile branch early-returns), so
  // `threadRef` is attached to a single element. `onClose` collapses/closes
  // whichever surface it's rendered in.
  const dockBody = (onClose: () => void) => (
    <>
      <DockHeader
        grounding={grounding}
        persona={persona}
        conversations={conversations}
        activeId={activeId}
        streamingIds={streamingIds}
        onCollapse={onClose}
        onNewConversation={newConversation}
        onSwitchConversation={switchConversation}
        onDeleteConversation={removeConversation}
        onClearAllConversations={clearAll}
        onPickPrompt={(p) => send(p, grounding)}
      />

      <div
        ref={threadRef}
        className="flex-1 min-h-0 overflow-y-auto px-4 py-4 space-y-3"
      >
        {messages.length === 0 ? (
          <EmptyState
            grounding={grounding}
            persona={persona}
            onPick={(p) => send(p, grounding)}
          />
        ) : (
          <Thread
            messages={messages}
            streaming={streaming}
            grounding={grounding}
            persona={persona}
          />
        )}
      </div>

      <div className="border-t border-slate-200 bg-white px-3 py-3">
        <form
          onSubmit={(e) => {
            e.preventDefault();
            send(input, grounding);
          }}
          className="flex items-end gap-2"
        >
          <textarea
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey) {
                e.preventDefault();
                send(input, grounding);
              }
            }}
            rows={1}
            placeholder={`Ask about ${grounding.name}…`}
            className="flex-1 resize-none rounded-md border border-slate-300 bg-white px-3 py-2 text-[13px] text-slate-900 placeholder-slate-400 focus:outline-none focus:ring-2 focus:ring-[color:var(--brand-topbar)]/20 focus:border-[color:var(--brand-topbar)]"
          />
          {streaming ? (
            <button
              type="button"
              onClick={stop}
              className="inline-flex items-center gap-1 px-3 py-2 rounded-md text-[13px] font-medium border border-slate-300 bg-white text-slate-700 hover:bg-slate-50"
            >
              <Square className="h-3.5 w-3.5" />
              Stop
            </button>
          ) : (
            <button
              type="submit"
              disabled={!input.trim()}
              className="inline-flex items-center gap-1 px-3 py-2 rounded-md text-[13px] font-medium text-white disabled:opacity-50 hover:opacity-90"
              style={{ background: "var(--brand-topbar)" }}
            >
              <Send className="h-3.5 w-3.5" />
              Send
            </button>
          )}
        </form>
        <div className="mt-1.5 text-[10.5px] text-slate-500 leading-snug">
          Powered by a Databricks Multi-Agent Supervisor over 4 Genie spaces + 1 Knowledge
          Assistant, on Claude Sonnet. OBO-authenticated via the workspace.
        </div>
      </div>
    </>
  );

  // Mobile (narrow viewport): a floating button opens a full-screen sheet.
  // The desktop rail + side panel below are `hidden md:flex`; this branch only
  // runs on mobile, so the desktop dock is completely untouched.
  if (isMobile) {
    return (
      <>
        {!mobileOpen && (
          <button
            type="button"
            onClick={() => setMobileOpen(true)}
            aria-label={`Open ${brand.name} AI`}
            className="md:hidden fixed right-4 z-[9970] inline-flex items-center gap-2 h-12 pl-4 pr-5 rounded-full shadow-lg text-white"
            style={{ background: "var(--brand-topbar)", bottom: "calc(env(safe-area-inset-bottom) + 1rem)" }}
          >
            <Sparkles className="h-5 w-5" />
            <span className="text-[13px] font-semibold">{brand.name} AI</span>
          </button>
        )}
        {mobileOpen && (
          <div className="md:hidden fixed inset-0 z-[9970] flex flex-col bg-slate-100">
            {dockBody(() => setMobileOpen(false))}
          </div>
        )}
      </>
    );
  }

  if (collapsed) {
    return (
      // Entire rail is one clickable button — click anywhere to expand.
      <aside
        role="button"
        tabIndex={0}
        aria-label={`Expand ${brand.name} AI`}
        title={`${brand.name} AI — ${personaToneHint(persona)}`}
        onClick={() => setCollapsed(false)}
        onKeyDown={(e) => {
          if (e.key === "Enter" || e.key === " ") {
            e.preventDefault();
            setCollapsed(false);
          }
        }}
        className="hidden md:flex w-11 shrink-0 flex-col items-center bg-slate-100 border-l-2 border-[color:var(--brand-topbar)]/25 cursor-pointer hover:bg-white/60 transition-colors focus:outline-none focus:ring-2 focus:ring-[color:var(--brand-topbar)]/40 focus:ring-inset"
      >
        <div className="w-full py-3 flex flex-col items-center gap-2 text-slate-700">
          <ChevronLeft className="h-4 w-4" />
          <Sparkles className="h-4 w-4 text-[color:var(--brand-topbar)]" />
        </div>
        <div
          className="flex-1 flex items-center justify-center select-none"
          style={{ writingMode: "vertical-rl", transform: "rotate(180deg)" }}
        >
          <span className="text-[11px] font-semibold tracking-wider text-[color:var(--brand-topbar)] uppercase whitespace-nowrap">
            {brand.name} AI
          </span>
        </div>
      </aside>
    );
  }

  return (
    <aside className="hidden md:flex w-[400px] xl:w-[440px] shrink-0 flex-col bg-slate-100 border-l-2 border-[color:var(--brand-topbar)]/25 min-h-0">
      {dockBody(() => setCollapsed(true))}
    </aside>
  );
}

function DockHeader({
  grounding,
  persona,
  conversations,
  activeId,
  streamingIds,
  onCollapse,
  onNewConversation,
  onSwitchConversation,
  onDeleteConversation,
  onClearAllConversations,
  onPickPrompt,
}: {
  grounding: Grounding;
  persona: Persona;
  conversations: ConversationMeta[];
  activeId: string | null;
  streamingIds: Set<string>;
  onCollapse: () => void;
  onNewConversation: () => void;
  onSwitchConversation: (id: string) => void;
  onDeleteConversation: (id: string) => void;
  onClearAllConversations: () => void;
  onPickPrompt: (prompt: string) => void;
}) {
  const { brand } = useBrand();
  return (
    <div className="border-b border-slate-200 bg-white">
      {/* Top row — brand + actions. */}
      <div className="px-4 pt-3 pb-2">
        <div className="flex items-center justify-between gap-2">
          <div className="flex items-center gap-2 min-w-0">
            <Sparkles className="h-4 w-4 text-[color:var(--brand-topbar)] shrink-0" />
            <div className="text-[14px] font-semibold text-slate-900 truncate">
              {brand.name} AI
            </div>
          </div>
          <div className="flex items-center gap-1 shrink-0">
            <WhyDatabricks sectionId="ai-dock" variant="compact" />
            <button
              type="button"
              onClick={onNewConversation}
              title="New conversation"
              aria-label="New conversation"
              className="p-1 rounded text-slate-500 hover:text-slate-800 hover:bg-slate-100"
            >
              <Plus className="h-3.5 w-3.5" />
            </button>
            <ConversationHistoryButton
              conversations={conversations}
              activeId={activeId}
              streamingIds={streamingIds}
              onSwitch={onSwitchConversation}
              onDelete={onDeleteConversation}
              onClearAll={onClearAllConversations}
            />
            <button
              type="button"
              onClick={onCollapse}
              aria-label={`Collapse ${brand.name} AI`}
              className="p-1 rounded text-slate-500 hover:text-slate-800 hover:bg-slate-100"
            >
              <ChevronRight className="h-4 w-4" />
            </button>
          </div>
        </div>

        <div className="mt-1.5 flex items-center gap-1.5 text-[11.5px] leading-snug min-w-0">
          <span
            className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-blue-50 border border-blue-200 text-[color:var(--brand-topbar)] font-semibold uppercase tracking-wide text-[10px]"
            title="The page context the dock is grounded on right now"
          >
            Now on
          </span>
          <span className="font-medium text-slate-800 truncate">{grounding.name}</span>
        </div>
      </div>

      {/* Persona ribbon — always tells the user who the AI is currently
          tailoring for, with the supporting context (role/org + tone). No
          avatar dot here — the topbar monogram is the canonical persona
          indicator. Persona's avatar color tints the surface so a switch
          visibly shifts the ribbon. The grounding-source chips live inside
          this ribbon so persona + page + sources read as one "what's
          shaping this conversation" block. */}
      <div
        className="px-4 py-2 border-t border-slate-100"
        style={{ background: `${persona.avatarColor}0F` }}
      >
        <div className="flex items-center gap-1.5 min-w-0">
          <span className="text-[10.5px] uppercase tracking-wide font-semibold text-slate-500 shrink-0">
            Tailored for
          </span>
          <span className="text-[12px] font-semibold text-slate-900 truncate">
            {personaDisplayName(persona)}
          </span>
          <span
            className={`text-[9px] font-semibold uppercase tracking-wide px-1.5 py-[1px] rounded-full border shrink-0 ${
              persona.tier === "Enterprise"
                ? "bg-violet-50 text-violet-700 border-violet-200"
                : persona.tier === "Standard"
                  ? "bg-blue-50 text-[color:var(--brand-topbar)] border-blue-200"
                  : "bg-amber-50 text-amber-700 border-amber-200"
            }`}
          >
            {persona.tier}
          </span>
        </div>
        <div className="text-[10.5px] text-slate-600 leading-snug truncate">
          {persona.role} · {persona.org}
        </div>
        <div className="text-[10.5px] text-slate-500 italic leading-snug truncate">
          {personaToneHint(persona)}
        </div>
        <div className="mt-1.5 flex flex-wrap gap-1">
          {grounding.suggestedPrompts.length > 0 && (
            <SourceChip
              source={{ label: "Ask", prompts: grounding.suggestedPrompts }}
              onPick={onPickPrompt}
            />
          )}
          <ActionsChip />
          {grounding.sources.map((s) => (
            <SourceChip key={s.label} source={s} onPick={onPickPrompt} />
          ))}
        </div>
      </div>
    </div>
  );
}

/**
 * History dropdown — recent conversations grouped by recency. Click to
 * switch; trash icon on hover to delete. The active conversation is
 * highlighted.
 */
function ConversationHistoryButton({
  conversations,
  activeId,
  streamingIds,
  onSwitch,
  onDelete,
  onClearAll,
}: {
  conversations: ConversationMeta[];
  activeId: string | null;
  streamingIds: Set<string>;
  onSwitch: (id: string) => void;
  onDelete: (id: string) => void;
  onClearAll: () => void;
}) {
  const [open, setOpen] = useState(false);
  const [confirmClear, setConfirmClear] = useState(false);
  // Relative timestamps ("just now", "5m ago") are computed at render. While
  // the dropdown sits open, re-render every 30s so they tick over on their own
  // instead of going stale until the next interaction. Only runs while open.
  const [, setTick] = useState(0);
  useEffect(() => {
    if (!open) return;
    const t = setInterval(() => setTick((n) => n + 1), 30_000);
    return () => clearInterval(t);
  }, [open]);
  // Reset the clear-all confirm whenever the popover closes.
  useEffect(() => {
    if (!open) setConfirmClear(false);
  }, [open]);

  // Only list conversations that actually have messages. A freshly-started
  // conversation is a blank draft (the active thread) and shouldn't appear as
  // an empty "New conversation" row until the user has asked something — that
  // way the list is just real, titled conversations and the highlighted
  // "Current" one is unambiguous.
  const visible = useMemo(
    () => conversations.filter((c) => c.messageCount > 0),
    [conversations],
  );
  const grouped = useMemo(() => groupConversations(visible), [visible]);
  const total = visible.length;
  return (
    <Popover open={open} onOpenChange={setOpen}>
      <PopoverTrigger asChild>
        <button
          type="button"
          title={`${total} conversation${total === 1 ? "" : "s"}`}
          aria-label="Conversation history"
          className="p-1 rounded text-slate-500 hover:text-slate-800 hover:bg-slate-100"
        >
          <History className="h-3.5 w-3.5" />
        </button>
      </PopoverTrigger>
      <PopoverContent align="end" side="bottom" sideOffset={6} className="w-80 p-0">
        <div className="flex items-center justify-between gap-2 px-3 py-2 border-b border-slate-200">
          <span className="text-[11px] uppercase tracking-wide font-semibold text-slate-500">
            Recent conversations
          </span>
          {total > 0 &&
            (confirmClear ? (
              <span className="flex items-center gap-2 text-[11px]">
                <button
                  type="button"
                  onClick={() => {
                    onClearAll();
                    setConfirmClear(false);
                  }}
                  className="font-semibold text-rose-600 hover:text-rose-700"
                >
                  Clear all?
                </button>
                <button
                  type="button"
                  onClick={() => setConfirmClear(false)}
                  className="text-slate-400 hover:text-slate-600"
                >
                  Cancel
                </button>
              </span>
            ) : (
              <button
                type="button"
                onClick={() => setConfirmClear(true)}
                className="inline-flex items-center gap-1 text-[11px] font-medium text-slate-400 hover:text-rose-600"
              >
                <Trash2 className="h-3 w-3" />
                Clear all
              </button>
            ))}
        </div>
        <div className="max-h-80 overflow-y-auto">
          {total === 0 && (
            <div className="px-3 py-4 text-[12px] text-slate-500 italic">
              No conversations yet — start one in the input below.
            </div>
          )}
          {grouped.map((group) => (
            <div key={group.label}>
              <div className="px-3 pt-2 pb-1 text-[10.5px] uppercase tracking-wider font-semibold text-slate-400">
                {group.label}
              </div>
              {group.items.map((c) => (
                <div
                  key={c.id}
                  aria-current={c.id === activeId ? "true" : undefined}
                  className={`group flex items-center gap-2 px-3 py-1.5 cursor-pointer border-l-2 ${
                    c.id === activeId
                      ? "border-[color:var(--brand-topbar)] bg-blue-50"
                      : "border-transparent hover:bg-slate-50"
                  }`}
                  onClick={() => onSwitch(c.id)}
                >
                  <div className="flex-1 min-w-0">
                    <div
                      className={`flex items-center gap-1.5 text-[12.5px] truncate ${
                        c.id === activeId ? "font-semibold text-[color:var(--brand-topbar)]" : "text-slate-800"
                      }`}
                    >
                      {streamingIds.has(c.id) && (
                        <span
                          className="h-1.5 w-1.5 rounded-full bg-[color:var(--brand-topbar)] animate-pulse shrink-0"
                          title="Generating…"
                        />
                      )}
                      <span className="truncate">{c.title || "New conversation"}</span>
                    </div>
                    <div className="text-[10.5px] text-slate-500">
                      {streamingIds.has(c.id)
                        ? "Generating…"
                        : `${c.messageCount} message${c.messageCount === 1 ? "" : "s"} · ${relativeTime(c.updatedAt)}`}
                    </div>
                  </div>
                  <button
                    type="button"
                    onClick={(e) => {
                      e.stopPropagation();
                      onDelete(c.id);
                    }}
                    title="Delete conversation"
                    aria-label="Delete conversation"
                    className="opacity-0 group-hover:opacity-100 p-1 rounded text-slate-400 hover:text-rose-600 hover:bg-rose-50"
                  >
                    <Trash2 className="h-3 w-3" />
                  </button>
                </div>
              ))}
            </div>
          ))}
        </div>
      </PopoverContent>
    </Popover>
  );
}

function groupConversations(list: ConversationMeta[]): { label: string; items: ConversationMeta[] }[] {
  const now = Date.now();
  const dayMs = 86_400_000;
  const buckets: Record<string, ConversationMeta[]> = {
    Today: [],
    Yesterday: [],
    "Last 7 days": [],
    Older: [],
  };
  for (const c of list) {
    const age = now - c.updatedAt;
    if (age < dayMs) buckets.Today.push(c);
    else if (age < 2 * dayMs) buckets.Yesterday.push(c);
    else if (age < 7 * dayMs) buckets["Last 7 days"].push(c);
    else buckets.Older.push(c);
  }
  return Object.entries(buckets)
    .filter(([, items]) => items.length > 0)
    .map(([label, items]) => ({ label, items }));
}

function relativeTime(t: number): string {
  const diff = Date.now() - t;
  const min = Math.floor(diff / 60_000);
  if (min < 1) return "just now";
  if (min < 60) return `${min}m ago`;
  const hr = Math.floor(min / 60);
  if (hr < 24) return `${hr}h ago`;
  const days = Math.floor(hr / 24);
  if (days < 7) return `${days}d ago`;
  return new Date(t).toLocaleDateString();
}

/**
 * "Actions" chip in the persona ribbon — same shape as SourceChip but
 * surfaces the active page's registered page-actions. Clicking an item
 * dispatches the handler directly (no LLM round-trip). Quiet entry
 * point for demoing page-driven actions without making them the
 * obvious primary surface.
 */
function ActionsChip() {
  const { actions, dispatch } = usePageActions();
  const visible = actions.filter((a) => a.showAsChip !== false);
  if (visible.length === 0) return null;
  return (
    <Popover>
      <PopoverTrigger asChild>
        <button
          type="button"
          className="inline-flex items-center gap-1 px-1.5 py-0.5 rounded text-[10.5px] font-medium text-violet-700 bg-white border border-violet-200 hover:border-violet-500 hover:bg-violet-50/60 transition-colors"
        >
          <Sparkles className="h-2.5 w-2.5" />
          Actions
        </button>
      </PopoverTrigger>
      <PopoverContent align="start" side="bottom" sideOffset={6} className="w-72 p-2 space-y-1">
        <div className="px-2 py-1 text-[10.5px] uppercase tracking-wide font-semibold text-violet-700">
          Quick actions on this page
        </div>
        {visible.map((a) => (
          <button
            key={a.id}
            type="button"
            onClick={() => dispatch(a.id)}
            title={a.description}
            className="w-full text-left px-2 py-1.5 rounded text-[11.5px] text-slate-800 hover:bg-violet-50 hover:text-violet-900 transition-colors leading-snug"
          >
            <div className="font-medium">{a.chipLabel ?? a.label}</div>
            {a.description && (
              <div className="text-[10.5px] text-slate-500 mt-0.5 line-clamp-2">{a.description}</div>
            )}
          </button>
        ))}
      </PopoverContent>
    </Popover>
  );
}

/**
 * One "Grounded in" chip. If the source has prompts attached, the chip is
 * a clickable popover that surfaces them — click a prompt and it fires
 * straight into the chat. If no prompts, it stays a passive badge.
 */
function SourceChip({
  source,
  onPick,
}: {
  source: GroundingSource;
  onPick: (prompt: string) => void;
}) {
  if (!source.prompts.length) {
    return (
      <span className="inline-flex items-center px-1.5 py-0.5 rounded text-[10.5px] font-medium text-slate-700 bg-slate-100 border border-slate-200">
        {source.label}
      </span>
    );
  }
  return (
    <Popover>
      <PopoverTrigger asChild>
        <button
          type="button"
          className="inline-flex items-center px-1.5 py-0.5 rounded text-[10.5px] font-medium text-slate-700 bg-white border border-slate-300 hover:border-[color:var(--brand-topbar)] hover:text-[color:var(--brand-topbar)] hover:bg-blue-50/60 transition-colors"
        >
          {source.label}
        </button>
      </PopoverTrigger>
      <PopoverContent
        align="start"
        side="bottom"
        sideOffset={6}
        className="w-72 p-2 space-y-1"
      >
        <div className="px-2 py-1 text-[10.5px] uppercase tracking-wide font-semibold text-slate-500">
          Try asking
        </div>
        {source.prompts.map((p) => (
          <PromptPopoverItem key={p} prompt={p} onPick={onPick} />
        ))}
      </PopoverContent>
    </Popover>
  );
}

function PromptPopoverItem({
  prompt,
  onPick,
}: {
  prompt: string;
  onPick: (p: string) => void;
}) {
  // Wrap in PopoverClose so clicking a prompt both fires the chat AND
  // closes the popover (Radix handles the close via the closest <PopoverClose>).
  return (
    <button
      type="button"
      onClick={() => onPick(prompt)}
      className="w-full text-left px-2.5 py-1.5 rounded text-[12.5px] text-slate-800 hover:bg-blue-50/60 hover:text-[color:var(--brand-topbar)] transition-colors leading-snug"
    >
      {prompt}
    </button>
  );
}

function EmptyState({
  grounding,
  persona,
  onPick,
}: {
  grounding: Grounding;
  persona: Persona;
  onPick: (p: string) => void;
}) {
  return (
    <div className="space-y-3">
      <div className="bg-white border border-slate-200 rounded-md p-3">
        <div className="text-[12.5px] text-slate-700 leading-relaxed">
          {grounding.description}
        </div>
        {/* Persona-specific tone preview. Sets the user's expectation about
            HOW the AI will respond before they send a single message. */}
        <div className="mt-2 pt-2 border-t border-slate-100 flex items-start gap-1.5">
          <span
            className="h-1.5 w-1.5 rounded-full shrink-0 mt-1.5"
            style={{ background: persona.avatarColor }}
            aria-hidden
          />
          <div className="text-[11px] text-slate-600 leading-snug">
            <span className="font-medium text-slate-700">How I&apos;ll respond for {persona.firstName}:</span>{" "}
            {personaToneHint(persona)}.
          </div>
        </div>
      </div>

      <div className="space-y-1.5">
        <div className="text-[10.5px] uppercase tracking-wide font-semibold text-slate-500 px-1">
          Suggested for {persona.firstName}
        </div>
        {grounding.suggestedPrompts.map((p) => (
          <button
            key={p}
            type="button"
            onClick={() => onPick(p)}
            className="w-full text-left px-3 py-2 rounded-md border border-slate-200 bg-white hover:border-[color:var(--brand-topbar)] hover:bg-blue-50/40 text-[12.5px] text-slate-800 transition-colors leading-snug"
          >
            {p}
          </button>
        ))}
      </div>
    </div>
  );
}

function Thread({
  messages,
  streaming,
  grounding,
  persona,
}: {
  messages: Message[];
  streaming: boolean;
  grounding: Grounding;
  persona: Persona;
}) {
  // Two divider types:
  //   - route switch ("now on <Page>")     when groundedAt changes
  //   - persona switch ("tailored for <X>") when personaAt changes
  // Both fire on user-role messages so they land at the natural turn boundary.
  return (
    <>
      {messages.map((m, i) => {
        const prev = messages[i - 1];
        const showRouteDivider =
          m.role === "user" &&
          prev &&
          prev.groundedAt &&
          m.groundedAt &&
          prev.groundedAt !== m.groundedAt;
        const showPersonaDivider =
          m.role === "user" &&
          prev &&
          prev.personaAt &&
          m.personaAt &&
          prev.personaAt !== m.personaAt;
        return (
          <div key={m.id}>
            {showPersonaDivider && (
              <div className="my-3 flex items-center gap-2 text-[10.5px] uppercase tracking-wide font-semibold">
                <div className="flex-1 border-t border-slate-200" />
                <span className="inline-flex items-center gap-1.5 text-slate-600">
                  <span
                    className="h-2 w-2 rounded-full"
                    style={{ background: persona.avatarColor }}
                  />
                  tailored for {personaDisplayName(persona)}
                </span>
                <div className="flex-1 border-t border-slate-200" />
              </div>
            )}
            {showRouteDivider && (
              <div className="my-3 flex items-center gap-2 text-[10.5px] uppercase tracking-wide font-semibold text-slate-500">
                <div className="flex-1 border-t border-slate-200" />
                <span>now on {m.groundedAtName ?? grounding.name}</span>
                <div className="flex-1 border-t border-slate-200" />
              </div>
            )}
            <MessageBubble message={m} streaming={streaming} />
          </div>
        );
      })}
    </>
  );
}

/** Render the LLM-authored args object as a readable spec row so the user
 *  can review exactly what an `Apply` click will do. We label fields with
 *  the page's argsSchema descriptions when available; otherwise the raw
 *  field name. */
function ProposedArgsList({
  args,
  schema,
}: {
  args: Record<string, unknown>;
  schema?: { fields: { name: string; description?: string; type: string }[] };
}) {
  const entries = Object.entries(args);
  if (entries.length === 0) return null;
  const lookup: Record<string, { description?: string }> = {};
  schema?.fields.forEach((f) => {
    lookup[f.name] = { description: f.description };
  });
  return (
    <div className="mb-2.5 rounded border border-violet-200/70 bg-white/60 px-2.5 py-1.5">
      <div className="text-[10px] uppercase tracking-wide font-semibold text-violet-700/70 mb-1">
        Proposed values
      </div>
      <ul className="space-y-0.5">
        {entries.map(([k, v]) => {
          const label = lookup[k]?.description || k;
          return (
            <li key={k} className="text-[11px] text-violet-900 leading-snug">
              <span className="font-medium">{label}</span>{" "}
              <span className="text-violet-700">·</span>{" "}
              <span className="font-mono text-[10.5px] text-violet-800">{formatArgValue(v)}</span>
            </li>
          );
        })}
      </ul>
    </div>
  );
}

function formatArgValue(v: unknown): string {
  if (Array.isArray(v)) return v.map((x) => formatArgValue(x)).join(", ");
  if (v == null) return "null";
  if (typeof v === "string") return `"${v}"`;
  return String(v);
}

/** Interactive proposal pill rendered for ```action {"id":"...", "args":{...}} ```
 *  blocks in assistant messages. The LLM proposes the action; the human
 *  clicks Apply to fire it. After applying (or dismissing) the pill
 *  collapses to its terminal state. */
function ActionPill({ rawJson }: { rawJson: string }) {
  const { actions, dispatch } = usePageActions();
  const [state, setState] = useState<"proposed" | "applied" | "dismissed">("proposed");
  // Parse the action body. Memoized so we don't re-parse on every render.
  const parsed = useMemo(() => {
    try {
      return JSON.parse(rawJson.trim()) as { id?: string; args?: Record<string, unknown> };
    } catch {
      return {};
    }
  }, [rawJson]);
  const action: PageAction | undefined = actions.find((a) => a.id === parsed.id);
  const args = parsed.args ?? {};
  const hasArgs = Object.keys(args).length > 0;

  // If the id doesn't resolve (page changed since the LLM saw the
  // catalog, or the LLM hallucinated an id), don't render anything —
  // the surrounding chat copy stands on its own.
  if (!action) {
    return (
      <span className="inline-flex items-center gap-1.5 text-[11px] font-medium px-2 py-0.5 rounded-full border border-slate-200 bg-slate-50 text-slate-500 my-1">
        Action no longer available
      </span>
    );
  }

  if (state === "applied") {
    return (
      <span className="inline-flex items-center gap-1.5 text-[11px] font-semibold px-2 py-0.5 rounded-full border border-emerald-200 bg-emerald-50 text-emerald-700 my-1">
        <Check className="h-2.5 w-2.5" />
        Applied · {action.label}
      </span>
    );
  }
  if (state === "dismissed") {
    return (
      <span className="inline-flex items-center gap-1.5 text-[11px] font-medium px-2 py-0.5 rounded-full border border-slate-200 bg-slate-50 text-slate-500 my-1">
        Dismissed · {action.label}
      </span>
    );
  }

  // proposed state — title row + (optional) args spec + button row.
  return (
    <div className="rounded-md border border-violet-200 bg-violet-50/70 px-3 py-2.5 my-1.5">
      <div className="flex items-start gap-1.5 text-[12px] font-medium text-violet-900 mb-2.5">
        <Sparkles className="h-3 w-3 text-violet-700 shrink-0 mt-0.5" />
        <span className="leading-snug">Proposed action: {action.label}</span>
      </div>
      {action.description && (
        <div className="text-[11px] text-violet-800/80 mb-2.5 leading-snug">
          {action.description}
        </div>
      )}
      {hasArgs && <ProposedArgsList args={args} schema={action.argsSchema} />}
      <div className="flex items-center gap-2">
        <button
          type="button"
          onClick={() => {
            dispatch(action.id, hasArgs ? args : undefined);
            setState("applied");
          }}
          className="inline-flex items-center justify-center gap-1.5 px-3 py-1.5 rounded text-[12px] font-semibold bg-[color:var(--brand-topbar)] text-white hover:opacity-90"
        >
          <Check className="h-3 w-3" />
          Apply
        </button>
        <button
          type="button"
          onClick={() => setState("dismissed")}
          className="inline-flex items-center justify-center gap-1.5 px-3 py-1.5 rounded text-[12px] font-medium text-slate-700 bg-white border border-slate-200 hover:bg-slate-50"
        >
          <X className="h-3 w-3" />
          Dismiss
        </button>
      </div>
    </div>
  );
}

const MARKDOWN_COMPONENTS = {
  p: ({ children }: { children?: React.ReactNode }) => (
    <p className="text-[12.5px] leading-relaxed text-slate-800 mb-2 last:mb-0">{children}</p>
  ),
  ul: ({ children }: { children?: React.ReactNode }) => (
    <ul className="list-disc pl-5 space-y-1 mb-2 text-[12.5px] text-slate-800 marker:text-slate-400">
      {children}
    </ul>
  ),
  ol: ({ children }: { children?: React.ReactNode }) => (
    <ol className="list-decimal pl-5 space-y-1 mb-2 text-[12.5px] text-slate-800">{children}</ol>
  ),
  li: ({ children }: { children?: React.ReactNode }) => (
    <li className="leading-relaxed">{children}</li>
  ),
  strong: ({ children }: { children?: React.ReactNode }) => (
    <strong className="font-semibold text-slate-900">{children}</strong>
  ),
  // Internal hrefs use Next.js Link so route changes stay in-SPA — the dock's
  // pathname-driven grounding swaps automatically when the user clicks.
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
      <a
        href={href}
        target="_blank"
        rel="noreferrer"
        className="text-[color:var(--brand-topbar)] underline decoration-[color:var(--brand-topbar)]/40 hover:decoration-[color:var(--brand-topbar)]"
      >
        {children}
      </a>
    );
  },
  code: ({ className, children }: { className?: string; children?: React.ReactNode }) => {
    // Action blocks render as an interactive ActionPill — propose-and-
    // confirm. The LLM emits the action; the human clicks Apply.
    if (className === "language-action") {
      return <ActionPill rawJson={String(children ?? "")} />;
    }
    const isBlock = className?.includes("language-");
    if (isBlock) {
      return (
        <code className="block font-mono text-[11px] text-slate-100 whitespace-pre overflow-x-auto">
          {children}
        </code>
      );
    }
    return (
      <code className="font-mono text-[11px] bg-slate-100 text-slate-800 px-1 py-0.5 rounded">
        {children}
      </code>
    );
  },
  pre: ({ children }: { children?: React.ReactNode }) => {
    // Detect action blocks (the code child has className "language-action")
    // and skip the dark pre wrapper — let the code renderer above handle
    // the pill display.
    const inner = Array.isArray(children) ? children[0] : children;
    const innerProps =
      inner && typeof inner === "object" && "props" in inner
        ? (inner as { props?: { className?: string } }).props
        : undefined;
    if (innerProps?.className === "language-action") {
      return <>{children}</>;
    }
    return <pre className="my-2 bg-slate-900 rounded p-3 overflow-x-auto">{children}</pre>;
  },
  // GFM tables — the MAS often renders schema / metric grids as tables. The
  // dock is narrow (~400px) so we render them compact with horizontal scroll
  // for overflow.
  table: ({ children }: { children?: React.ReactNode }) => (
    <div className="my-2 -mx-1 overflow-x-auto">
      <table className="text-[11.5px] border-collapse w-full">
        {children}
      </table>
    </div>
  ),
  thead: ({ children }: { children?: React.ReactNode }) => (
    <thead className="bg-slate-50">{children}</thead>
  ),
  tbody: ({ children }: { children?: React.ReactNode }) => <tbody>{children}</tbody>,
  tr: ({ children }: { children?: React.ReactNode }) => (
    <tr className="border-b border-slate-200 last:border-0">{children}</tr>
  ),
  th: ({ children }: { children?: React.ReactNode }) => (
    <th className="px-2 py-1 text-left text-[10px] uppercase tracking-wide font-semibold text-slate-500 align-top whitespace-nowrap">
      {children}
    </th>
  ),
  td: ({ children }: { children?: React.ReactNode }) => (
    <td className="px-2 py-1 align-top text-slate-800 leading-snug">{children}</td>
  ),
} as const;

function MessageBubble({ message, streaming }: { message: Message; streaming: boolean }) {
  const isUser = message.role === "user";
  const isStreamingThis = streaming && !isUser && message.content === "";
  const components = useMemo(() => MARKDOWN_COMPONENTS, []);

  if (isUser) {
    return (
      <div className="flex justify-end">
        <div
          className="max-w-[88%] rounded-lg px-3 py-2 text-[12.5px] leading-relaxed text-white"
          style={{ background: "var(--brand-topbar)" }}
        >
          {message.content}
        </div>
      </div>
    );
  }

  // Extract ALL fenced ```action``` blocks so each renders as its own pill
  // at the BOTTOM of the bubble, in document order. Chained actions
  // (apply + save) produce two pills the user reviews in sequence.
  const fenceRe = /```action\s*([\s\S]*?)\s*```/g;
  const actionBlocks: string[] = [];
  let stripped = message.content;
  const matches = [...message.content.matchAll(fenceRe)];
  matches.forEach((m) => {
    if (m[1]) actionBlocks.push(m[1]);
  });
  if (matches.length > 0) {
    stripped = message.content.replace(fenceRe, "").trim();
  }
  const contentWithoutAction = stripped;

  return (
    <div className="flex justify-start">
      <div className="max-w-[94%] rounded-lg px-3 py-2.5 bg-white border border-slate-200 shadow-sm">
        {isStreamingThis ? (
          <div className="flex items-center gap-1.5 py-1">
            <span className="h-1.5 w-1.5 rounded-full bg-slate-400 animate-pulse" />
            <span className="h-1.5 w-1.5 rounded-full bg-slate-400 animate-pulse [animation-delay:120ms]" />
            <span className="h-1.5 w-1.5 rounded-full bg-slate-400 animate-pulse [animation-delay:240ms]" />
          </div>
        ) : (
          <>
            {contentWithoutAction && (
              <ReactMarkdown remarkPlugins={[remarkGfm]} components={components}>
                {contentWithoutAction}
              </ReactMarkdown>
            )}
            {actionBlocks.length > 0 && (
              <div className="mt-2 pt-2 border-t border-slate-100 space-y-2">
                {actionBlocks.map((json, i) => (
                  <ActionPill key={i} rawJson={json} />
                ))}
              </div>
            )}
          </>
        )}
      </div>
    </div>
  );
}
