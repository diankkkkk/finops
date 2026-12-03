/**
 * Floating "Ask Genie" chat dock — launcher pill bottom-right, opens a
 * popup (full-screen sheet on phones). When the current page registered
 * starters (usePageAssistant) they show as chips on open. This popup is the ONLY chat surface: the "Chats" view
 * inside it lists saved conversations (switch / delete / new chat).
 *
 * Data answers: the agent's `query_data` tool output renders as a Genie
 * result card (chart / table / SQL) inside the message (MessageBubble).
 * Page-aware starters come from `usePageAssistant` (chat/pageContext.ts).
 *
 * Template concern: this is the "assistant is always one click away" entry
 * point. Pages can call `dockController.open()` / `openAndSend(prompt)` /
 * `newAndSend(prompt)` from anywhere to surface the assistant in context
 * (see HomeView journey cards + OperationsView "Ask the assistant" banner).
 *
 * One persistent conversation per user (kind='demo_dock'), resolved via
 * /api/dock-conversation. Survives reload, scoped by user email. When the
 * user navigates to `/c/:id` and back, the dock adopts that conversation.
 *
 * The "Suggested next" chip above the input walks the configured
 * `assistantScript` (`config/app.json`): first step is always available,
 * subsequent steps unlock once the last assistant message contains any of
 * the `triggerAfter` substrings. Only the next chip is rendered — this is
 * a demo-rail, not a full tree.
 *
 * Peer of `ChatView`. The send-a-turn engine lives in `useChatTurn` and is
 * identical between the two — only layout + which conversation they point
 * at differs.
 */
import { useCallback, useEffect, useMemo, useRef, useState, type FormEvent } from 'react';
import { ArrowRight, ArrowUp, ChevronLeft, History, ListTree, Maximize2, Minimize2, MessagesSquare, PenSquare, Sparkles, Square, Trash2, X } from 'lucide-react';
import { useCurrentPageAssistant } from './pageContext';
import { Spinner } from '@databricks/appkit-ui/react';
import {
  fetchDockConversation,
  useSession,
} from '@/lib/api';
import { dataMutated } from '@/lib/events';
import { withContext } from './hiddenContext';
import { dockController } from './dockController';
import { conversationStore, useConversationList } from '@/lib/conversations';
import { ThinkingPanel } from './ThinkingPanel';
import { MessageBubble, type DisplayMessage } from './MessageBubble';
import { pickSuggestions, pickStarters } from './script';
import { SuggestedNext } from './SuggestedNext';
import { usePersona } from '@/lib/persona';
import { useChatTurn } from './useChatTurn';
import { useShowTechDetails } from '@/lib/adminPrefs';

// localStorage key — remembers the conversation the user is actively
// using IN THE DOCK so navigation between pages doesn't lose it. Cleared
// when the user explicitly closes the dock with the X button. Per-tab is
// fine; sessionStorage would lose it across reloads of the same tab,
// which is the opposite of what we want.
const DOCK_CONV_STORAGE_KEY = 'app:dock:active-conversation-id';
// User-chosen popup size (drag the top-left corner / edges, or maximize).
const DOCK_SIZE_KEY = 'app:dock:size';
const DEFAULT_SIZE = { w: 440, h: 760 };
const MIN_W = 360;
const MIN_H = 420;
const clampSize = (w: number, h: number) => ({
  w: Math.round(Math.min(Math.max(w, MIN_W), window.innerWidth - 16)),
  h: Math.round(Math.min(Math.max(h, MIN_H), window.innerHeight - 16)),
});
function readSize() {
  try {
    const v = JSON.parse(window.localStorage.getItem(DOCK_SIZE_KEY) ?? 'null') as { w?: number; h?: number } | null;
    if (v?.w && v?.h) return { w: v.w, h: v.h };
  } catch { /* no-op */ }
  return DEFAULT_SIZE;
}

export function ChatDock() {

  // me + config come from the SessionProvider — fetched ONCE at the
  // app root and reused everywhere. No per-component fetches here.
  const { me, config } = useSession();
  const [open, setOpen] = useState(false);
  // Show the current page's starter chips above the input (set by the
  // page-header "Ask about this" button; cleared after the next send).
  const [showPageStarters, setShowPageStarters] = useState(false);
  // 'history' = the saved-chats list inside the popup.
  const [view, setView] = useState<'chat' | 'history'>('chat');
  // Agent step details (tool calls, args) are hidden by default — toggled
  // from the header for people who want to see how the answer was built.
  const [showSteps, setShowSteps] = useState(false);
  const showTech = useShowTechDetails();
  const [size, setSize] = useState(readSize);
  const [maximized, setMaximized] = useState(false);
  const dragRef = useRef<{ x: number; y: number; w: number; h: number; mode: 'corner' | 'left' | 'top' } | null>(null);
  const startResize = (mode: 'corner' | 'left' | 'top') => (e: React.PointerEvent) => {
    e.preventDefault();
    e.stopPropagation();
    setMaximized(false);
    dragRef.current = { x: e.clientX, y: e.clientY, w: size.w, h: size.h, mode };
    const move = (ev: PointerEvent) => {
      const d = dragRef.current;
      if (!d) return;
      const w = d.mode === 'top' ? d.w : d.w + (d.x - ev.clientX);
      const h = d.mode === 'left' ? d.h : d.h + (d.y - ev.clientY);
      setSize(clampSize(w, h));
    };
    const up = () => {
      dragRef.current = null;
      window.removeEventListener('pointermove', move);
      window.removeEventListener('pointerup', up);
      document.body.style.userSelect = '';
      setSize((cur) => {
        try { window.localStorage.setItem(DOCK_SIZE_KEY, JSON.stringify(cur)); } catch { /* no-op */ }
        return cur;
      });
    };
    document.body.style.userSelect = 'none';
    window.addEventListener('pointermove', move);
    window.addEventListener('pointerup', up);
  };
  const { list: convoList } = useConversationList();
  const page = useCurrentPageAssistant();
  useEffect(() => {
    dockController.setOpenState(open);
  }, [open]);
  const [conversationId, setConversationId] = useState<string | null>(null);
  const [messages, setMessages] = useState<DisplayMessage[]>([]);
  const [input, setInput] = useState('');
  // Loading flags — keep the UI honest about what's happening:
  //   • `loading`     → fetching an existing conversation's history
  //   • `creatingNew` → POST /api/conversations is in flight
  // Both render a Spinner so the user never sees "weird empty state".
  const [loading, setLoading] = useState(false);
  const [creatingNew, setCreatingNew] = useState(false);
  const scrollRef = useRef<HTMLDivElement>(null);
  // "Stuck to bottom" — autoscroll on new messages, but only while the user
  // hasn't scrolled up. Flips back on once they scroll back to the bottom.
  // Same pattern as ThinkingPanel.
  const stickToBottomRef = useRef(true);
  // Forward-ref to the chat-turn `stop()` so `startNewConversation` can
  // abort any in-flight stream BEFORE clearing UI state (otherwise the
  // old turn keeps writing to setMessages of the new conversation).
  // The actual fn is set right after useChatTurn() runs below.
  const turnStopRef = useRef<(() => void) | null>(null);
  const pendingAutoSend = useRef<string | null>(null);
  // Bumped every time dockController fires send/new. The auto-send effect
  // depends on this so a click while the dock is ALREADY open + idle
  // (deps `open`/`conversationId`/`streaming` all unchanged) still triggers
  // the send. Without this, the banner click on an already-open dock would
  // queue the prompt into `pendingAutoSend` but never consume it.
  const [autoSendNonce, setAutoSendNonce] = useState(0);

  // Fetch a conversation's history and swap it into the dock. History is
  // set BEFORE conversationId so the pending-auto-send effect doesn't race
  // against the fetch. Sets `loading` so the messages area shows a spinner
  // while the request is in flight (avoids briefly rendering "Ask me
  // anything" empty state during the swap).
  const loadConversation = useCallback(async (id: string): Promise<void> => {
    setLoading(true);
    try {
      const res = await fetch(`/api/conversations/${id}`);
      if (res.ok) {
        const detail = (await res.json()) as { messages: DisplayMessage[] };
        setMessages(
          (detail.messages ?? []).map((m) => ({
            ...m,
            traceId: m.traceId ?? null,
            thinking: m.thinking ?? [],
            error: m.error ?? null,
          })),
        );
        setConversationId(id);
        // Reset to sticky on a fresh load so the new conversation lands at
        // the bottom (state-of-the-art chat scroll behavior).
        stickToBottomRef.current = true;
        return;
      }
      // 404 (or other non-OK): the cached id points to a row that no
      // longer exists — e.g. the DB was wiped or the row was deleted
      // between sessions. Do NOT adopt this id; that would cause every
      // chat turn to FK-violate on insert into app.messages. Drop the
      // cache and fall back to the demo_dock conversation so the dock
      // has a valid row to write into.
      console.warn(`[dock] conversation ${id} not found (HTTP ${res.status}) — clearing cache and re-resolving dock conversation`);
      try { window.localStorage.removeItem(DOCK_CONV_STORAGE_KEY); } catch { /* no-op */ }
      setMessages([]);
      try {
        const convo = await fetchDockConversation();
        setConversationId(convo.id);
        stickToBottomRef.current = true;
      } catch (e) {
        console.error('[dock] fallback to demo_dock failed', e);
        // Leave conversationId null — the first user send will create one
        // via the explicit startNewConversation path.
      }
    } catch (e) {
      console.error('[dock] load conversation failed', e);
    } finally {
      setLoading(false);
    }
  }, []);

  // Create a brand-new conversation, clear the dock, adopt in place. Always
  // creates a fresh row — the `creatingNew` flag drives a spinner so even
  // if the POST is slow the user sees feedback instead of a frozen button.
  //
  // RACE NOTE: while the POST is in flight, `conversationId` is null AND
  // `open` is true, which would otherwise trigger the "first open / restore"
  // effect below. That effect would read the stale localStorage id and
  // overwrite our state with the OLD conversation just before the new id
  // arrives. Two protections:
  //   1. We clear localStorage immediately so the restore effect can't pick
  //      up a stale id, even if it fires during the POST.
  //   2. The restore effect explicitly skips while `creatingNew` is true.
  const startNewConversation = useCallback(
    async (title = 'New conversation'): Promise<string | null> => {
      // Abort any in-flight stream FIRST. If a previous turn is still
      // streaming, its reader keeps writing to setMessages — we'd see
      // "first message arrives then stops" because the stale stream is
      // overwriting the new conversation's empty state. Aborting also
      // lets the auto-send effect fire (it waits for streaming=false).
      turnStopRef.current?.();
      setCreatingNew(true);
      // Clear immediately — both UI state AND the restore-pointer — so
      // nothing can resurrect the previous conversation while we wait.
      try {
        window.localStorage.removeItem(DOCK_CONV_STORAGE_KEY);
      } catch { /* private mode / storage disabled — no-op */ }
      setMessages([]);
      setConversationId(null);
      stickToBottomRef.current = true;
      try {
        const convo = await conversationStore.create(title);
        setConversationId(convo.id);
        try {
          window.localStorage.setItem(DOCK_CONV_STORAGE_KEY, convo.id);
        } catch { /* private mode / storage disabled — no-op */ }
        return convo.id;
      } catch (e) {
        console.error('[dock] new conversation failed', e);
        return null;
      } finally {
        setCreatingNew(false);
      }
    },
    [],
  );

  // First open → resolve which conversation to show. Priority order:
  //   1. localStorage (the user was just chatting before a navigation)
  //   2. /api/dock-conversation (the persistent demo_dock fallback)
  // This is what makes "open dock → navigate → reopen dock" feel
  // continuous rather than dropping back to the demo_dock conversation.
  //
  // Skip while `creatingNew` is true — see the RACE NOTE on
  // startNewConversation. Otherwise this effect would race against the
  // POST and adopt the stale localStorage id.
  useEffect(() => {
    if (!open || conversationId || creatingNew) return;
    void (async () => {
      const stored = (() => {
        try {
          return window.localStorage.getItem(DOCK_CONV_STORAGE_KEY);
        } catch { return null; }
      })();
      if (stored) {
        await loadConversation(stored);
        return;
      }
      try {
        const convo = await fetchDockConversation();
        await loadConversation(convo.id);
      } catch (e) {
        console.error('[dock] fetch demo_dock failed', e);
      }
    })();
  }, [open, conversationId, creatingNew, loadConversation]);

  // Persist the active conversation id whenever it changes while the dock
  // is open — survives route changes (the dock unmounts on `/c/:id`) and
  // tab reloads. We DON'T persist when the dock is closed because closing
  // is the user's "I'm done" signal.
  useEffect(() => {
    if (!conversationId) return;
    try {
      window.localStorage.setItem(DOCK_CONV_STORAGE_KEY, conversationId);
    } catch { /* no-op */ }
  }, [conversationId]);

  // External controller: open / openAndSend / newAndSend from any page.
  useEffect(() => {
    return dockController.subscribe((req) => {
      if (req.action === 'toggle') {
        setOpen((o) => !o);
        return;
      }
      setOpen(true);
      setView('chat');
      if (req.action === 'openConversation') {
        turnStopRef.current?.();
        void loadConversation(req.id);
        return;
      }
      if (req.action === 'askAbout') {
        setShowPageStarters(true);
        return;
      }
      if (req.action === 'send') {
        pendingAutoSend.current = withContext(req.prompt, req.context);
        setAutoSendNonce((n) => n + 1);
      } else if (req.action === 'new') {
        pendingAutoSend.current = withContext(req.prompt, req.context);
        setAutoSendNonce((n) => n + 1);
        const title =
          req.prompt.slice(0, 48) + (req.prompt.length > 48 ? '…' : '');
        void startNewConversation(title);
      }
    });
  }, [startNewConversation, loadConversation]);

  // Closing just hides the popup — the current chat stays selected and is
  // still there on the next open (switch or start chats from the Chats view).
  const closeDock = useCallback(() => setOpen(false), []);

  const openChat = useCallback(
    (id: string) => {
      setView('chat');
      if (id === conversationId) return;
      turnStopRef.current?.();
      setMessages([]);
      void loadConversation(id);
    },
    [conversationId, loadConversation],
  );

  const deleteChat = useCallback(
    async (id: string) => {
      await conversationStore.remove(id);
      if (id === conversationId) {
        try { window.localStorage.removeItem(DOCK_CONV_STORAGE_KEY); } catch { /* no-op */ }
        void startNewConversation(); // land on a fresh chat
      }
    },
    [conversationId, startNewConversation],
  );

  // Use the shared send-turn engine. Handlers wire messages into local state.
  const turn = useChatTurn({
    conversationId,
    handlers: {
      appendUser: (content) =>
        setMessages((ms) => [...ms, { role: 'user', content }]),
      appendAssistant: () =>
        setMessages((ms) => [...ms, { role: 'assistant', content: '' }]),
      updateLast: (content) =>
        setMessages((ms) => {
          const last = ms[ms.length - 1];
          if (last?.role !== 'assistant') return ms;
          return [...ms.slice(0, -1), { ...last, content }];
        }),
      patchLast: (patch) =>
        setMessages((ms) => {
          const last = ms[ms.length - 1];
          if (last?.role !== 'assistant') return ms;
          return [...ms.slice(0, -1), { ...last, ...patch }];
        }),
      getMessages: () => messages,
      // After the stream ends, refetch to pick up server-assigned IDs
      // (needed for feedback) + persisted thinking trail.
      //
      // Belt-and-braces against the [DONE]-vs-persist race: only adopt the
      // refetched list if it's at least as long as the optimistic state AND
      // its last message is an assistant with content. Otherwise the server
      // hasn't persisted our turn yet — keep the optimistic bubble so the
      // user doesn't see their answer disappear. The race itself is fixed
      // server-side (persist BEFORE [DONE] — see chat-stream/index.ts),
      // but this guards against any future regression of that ordering.
      onTurnEnd: async () => {
        if (!conversationId) return;
        try {
          const res = await fetch(`/api/conversations/${conversationId}`);
          if (res.ok) {
            const detail = (await res.json()) as { messages: DisplayMessage[] };
            const incoming = detail.messages ?? [];
            const incomingLast = incoming[incoming.length - 1];
            setMessages((current) => {
              const lostContent =
                incoming.length < current.length ||
                incomingLast?.role !== 'assistant' ||
                !(incomingLast.content?.trim()?.length ?? 0);
              if (lostContent) {
                console.warn(
                  '[dock] refetch missing the just-streamed assistant — keeping optimistic state',
                  { current: current.length, incoming: incoming.length },
                );
                return current;
              }
              return incoming.map((m) => ({
                ...m,
                traceId: m.traceId ?? null,
                thinking: m.thinking ?? [],
                error: m.error ?? null,
              }));
            });
          }
        } catch {
          /* keep optimistic state */
        }
        dataMutated.emit();
        // Server auto-titles the chat from its first question.
        void conversationStore.reloadList().catch(() => {});
      },
    },
  });

  // Expose `turn.stop` to startNewConversation via a ref — see comment at
  // turnStopRef declaration. Updates every render (cheap, just a ref write).
  turnStopRef.current = turn.stop;

  // Consume pending auto-send once the conversation is ready AND no
  // previous turn is still streaming. Without the streaming check we'd
  // silently lose the prompt: useChatTurn.send returns early when
  // streaming is true (it can't run two turns concurrently), but the
  // effect would still null out pendingAutoSend.current — the chip click
  // would just disappear. Re-running on `streaming` flipping to false
  // means the queued prompt fires the moment the previous turn ends.
  useEffect(() => {
    if (!open || !conversationId || !pendingAutoSend.current) return;
    if (turn.streaming) return; // wait for in-flight turn to finish
    const prompt = pendingAutoSend.current;
    pendingAutoSend.current = null;
    void turn.send(prompt);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, conversationId, turn.streaming, autoSendNonce]);

  // Autoscroll on new messages / streaming tokens — but ONLY if the user
  // hasn't scrolled up. Once they scroll up they break the stick; once
  // they scroll back to the bottom it re-engages. State-of-the-art chat
  // scroll: Slack / iMessage / ChatGPT all do this.
  useEffect(() => {
    if (!stickToBottomRef.current) return;
    const el = scrollRef.current;
    if (!el) return;
    requestAnimationFrame(() => {
      el.scrollTop = el.scrollHeight;
    });
  }, [messages, turn.streaming, loading]);

  function onMessagesScroll(e: React.UIEvent<HTMLDivElement>) {
    const el = e.currentTarget;
    // 40px tolerance — "close enough to the bottom" still counts as stuck.
    const nearBottom = el.scrollHeight - el.scrollTop - el.clientHeight < 40;
    stickToBottomRef.current = nearBottom;
  }

  function onSubmit(e: FormEvent) {
    e.preventDefault();
    // Sending always means the user is engaged with the latest reply →
    // re-stick to bottom so the response streams into view.
    stickToBottomRef.current = true;
    setShowPageStarters(false);
    void turn.send(input);
    setInput('');
  }

  const sendPick = (p: string) => {
    stickToBottomRef.current = true;
    setShowPageStarters(false);
    void turn.send(p);
  };

  const { persona } = usePersona();
  const demoRail = config?.assistantDemoRail ?? false;
  const suggestions = useMemo(
    () => pickSuggestions({ script: config?.assistantScript ?? [], demoRail, messages }),
    [config, demoRail, messages],
  );
  const starters = useMemo(
    () =>
      page?.starters.length
        ? page.starters.map((q) => ({ label: q, prompt: q }))
        : pickStarters({
            script: config?.assistantScript ?? [],
            demoRail,
            starters: config?.assistantStarters ?? null,
            persona,
          }),
    [config, demoRail, persona, page],
  );

  const activeTitle = convoList.find((c) => c.id === conversationId)?.title;
  // Hide never-used chats (still titled 'New conversation') except the open one.
  const savedChats = convoList.filter(
    (c) => c.id === conversationId || !['New conversation', 'Assistant'].includes(c.title),
  );

  return (
    <>
      {/* Shared thinking panel — top-right, above the dock */}
      {open && showTech && showSteps && !turn.thinkingClosed && (
        <ThinkingPanel
          events={turn.thinkingEvents}
          streaming={turn.streaming}
          completed={turn.thinkingCompleted}
          onClose={() => turn.setThinkingClosed(true)}
        />
      )}


      {!open && (
        <button
          onClick={() => {
            setOpen(true);
            setShowPageStarters(!!page?.starters.length);
          }}
          data-chat-dock
          className="fixed bottom-4 right-4 sm:bottom-6 sm:right-6 z-[60] inline-flex items-center gap-2 sm:gap-3 rounded-full px-4 sm:px-6 py-3 sm:py-3.5 text-sm sm:text-base font-semibold shadow-lg hover:shadow-xl hover:scale-105 active:scale-100 transition-all duration-200"
          style={{
            background: 'var(--dock-gradient)',
            color: 'var(--primary-foreground)',
          }}
        >
          <Sparkles className="size-5 animate-sparkle" />
          Ask Genie
        </button>
      )}

      {open && (
        // Mobile: full-screen sheet. Tablet/desktop: fixed 440×760 popup
        // flush against the bottom-right corner.
        // z-[60]: above the finding drawer (Radix Sheet, z-50) so actions
        // sent from the drawer are visible. data-chat-dock lets the drawer
        // ignore clicks inside the dock instead of closing.
        <aside
          data-chat-dock
          className="fixed inset-0 sm:inset-auto sm:bottom-0 sm:right-0 z-[60] sm:w-[var(--dock-w)] sm:h-[var(--dock-h)] sm:max-h-[calc(100vh-16px)] sm:max-w-[calc(100vw-16px)] sm:rounded-tl-2xl border-0 sm:border-l sm:border-t border-border bg-card shadow-2xl flex flex-col overflow-hidden"
          style={
            {
              '--dock-w': maximized ? 'calc(100vw - 16px)' : `${size.w}px`,
              '--dock-h': maximized ? 'calc(100vh - 16px)' : `${size.h}px`,
            } as React.CSSProperties
          }
        >
          {/* Resize handles (desktop): top-left corner, left edge, top edge. */}
          <div onPointerDown={startResize('left')} className="hidden sm:block absolute left-0 top-4 bottom-0 w-1.5 cursor-ew-resize z-10 hover:bg-[var(--primary)]/30" aria-hidden />
          <div onPointerDown={startResize('top')} className="hidden sm:block absolute top-0 left-4 right-0 h-1.5 cursor-ns-resize z-10 hover:bg-[var(--primary)]/30" aria-hidden />
          <div
            onPointerDown={startResize('corner')}
            className="hidden sm:flex absolute left-0 top-0 size-4 cursor-nwse-resize z-20 items-start justify-start"
            title="Drag to resize"
            aria-label="Resize chat"
          >
            <span className="m-0.5 size-2 border-l-2 border-t-2 rounded-tl-sm opacity-70" style={{ borderColor: 'var(--primary-foreground)' }} />
          </div>
          {/* Header — clicking anywhere on it (outside the action buttons)
              collapses the dock. Same behavior as the X button.
              On mobile the dock is full-screen, so we add a prominent
              "Back" chevron on the LEFT to make the close affordance
              obvious (the small X top-right is easy to miss on a phone). */}
          <div
            onClick={closeDock}
            className="px-3 sm:px-4 py-3 border-b border-border flex items-center justify-between cursor-pointer select-none"
            style={{ background: 'var(--primary)', color: 'var(--primary-foreground)' }}
            role="button"
            aria-label="Collapse Ask Genie"
            title="Click to collapse"
          >
            <div className="flex items-center gap-1.5 sm:gap-2 text-sm font-semibold">
              {/* Phone-only Back chevron. stopPropagation isn't needed —
                  clicking it ALSO collapses the dock (same handler), the
                  chevron just makes it look like a "back" action. */}
              <button
                type="button"
                onClick={closeDock}
                className="sm:hidden -ml-1 p-1 rounded hover:bg-[var(--on-primary-hover)] transition-colors"
                aria-label="Back"
                title="Back"
              >
                <ChevronLeft className="size-5" strokeWidth={2.5} />
              </button>
              <Sparkles className="size-4 hidden sm:inline" />
              Ask Genie
              {view === 'history' ? (
                <span className="font-normal opacity-80">· Chats</span>
              ) : page ? (
                <span className="font-normal opacity-80 truncate max-w-[200px]">· {page.label}</span>
              ) : null}
            </div>
            {/* stopPropagation so clicking the inner buttons doesn't also
                trigger the header's collapse handler. */}
            <div className="flex items-center gap-1" onClick={(e) => e.stopPropagation()}>
              {showTech && <button
                onClick={() => {
                  setShowSteps((v) => !v);
                  turn.setThinkingClosed(false);
                }}
                className={`hidden sm:inline-flex p-1.5 rounded hover:bg-[var(--on-primary-hover)] transition-colors ${showSteps ? 'bg-[var(--on-primary-hover)]' : ''}`}
                title={showSteps ? 'Hide agent steps' : 'Show agent steps'}
                aria-label={showSteps ? 'Hide agent steps' : 'Show agent steps'}
              >
                <ListTree className="size-4" />
              </button>}
              <button
                onClick={() => setMaximized((m) => !m)}
                className="hidden sm:inline-flex p-1.5 rounded hover:bg-[var(--on-primary-hover)] transition-colors"
                title={maximized ? 'Restore size' : 'Expand'}
                aria-label={maximized ? 'Restore size' : 'Expand'}
              >
                {maximized ? <Minimize2 className="size-4" /> : <Maximize2 className="size-4" />}
              </button>
              <button
                onClick={() => setView((v) => (v === 'history' ? 'chat' : 'history'))}
                className={`inline-flex items-center gap-1 px-2 py-1 rounded text-xs font-medium hover:bg-[var(--on-primary-hover)] transition-colors ${view === 'history' ? 'bg-[var(--on-primary-hover)]' : ''}`}
                title="Your chats"
                aria-label="Your chats"
              >
                <History className="size-4" /> Chats
              </button>
              <button
                onClick={() => {
                  setView('chat');
                  void startNewConversation();
                }}
                // Disabled while a turn is streaming OR a previous "new"
                // POST hasn't returned yet — prevents double-creates.
                disabled={turn.streaming || creatingNew}
                className="p-1.5 rounded hover:bg-[var(--on-primary-hover)] transition-colors disabled:opacity-40"
                title="New chat"
                aria-label="New chat"
              >
                {creatingNew ? <Spinner /> : <PenSquare className="size-4" />}
              </button>
              <button
                onClick={closeDock}
                className="p-1.5 rounded hover:bg-[var(--on-primary-hover)] transition-colors"
                aria-label="Close"
              >
                <X className="size-4" />
              </button>
            </div>
          </div>

          {view === 'history' && (
            <ChatList
              chats={savedChats}
              activeId={conversationId}
              onOpen={openChat}
              onDelete={(id) => void deleteChat(id)}
              onNew={() => {
                setView('chat');
                void startNewConversation();
              }}
            />
          )}

          {view === 'chat' && conversationId && messages.length > 0 && (
            <div className="px-3 py-1 border-b border-border bg-card flex items-center gap-1.5 text-[11px] text-muted-foreground">
              <button
                onClick={() => setView('history')}
                className="flex-1 min-w-0 inline-flex items-center gap-1.5 text-left hover:text-foreground py-0.5"
                title="Switch chat"
              >
                <MessagesSquare className="size-3 shrink-0" />
                <span className="truncate">
                  {activeTitle && !['New conversation', 'Assistant'].includes(activeTitle) ? activeTitle : 'This chat'}
                </span>
              </button>
              <button
                onClick={() => void deleteChat(conversationId)}
                disabled={turn.streaming}
                className="shrink-0 inline-flex items-center gap-1 rounded px-1.5 py-0.5 hover:text-destructive hover:bg-muted disabled:opacity-40 transition-colors"
                title="Delete this chat"
                aria-label="Delete this chat"
              >
                <Trash2 className="size-3" /> Delete
              </button>
            </div>
          )}

          {view === 'chat' && (<>
          {/* Messages */}
          <div
            ref={scrollRef}
            onScroll={onMessagesScroll}
            className="flex-1 overflow-y-auto px-4 py-4 space-y-3 bg-background"
          >
            {/* Conversation switch in flight — show a spinner so the user
                never sees a stale-then-empty flash. */}
            {loading && messages.length === 0 && (
              <div className="h-full flex items-center justify-center">
                <Spinner />
              </div>
            )}
            {/* `pendingAutoSend.current` guard: if a banner click queued a
                prompt that hasn't been consumed yet, suppress the empty
                state so we don't briefly flash the "default first question"
                between loadConversation finishing and the auto-send effect
                running. */}
            {!loading && messages.length === 0 && !turn.streaming && !creatingNew && !pendingAutoSend.current && (
              <EmptyState
                starters={starters}
                onPick={sendPick}
              />
            )}
            {messages.map((m, i) => {
              const isStreamingLast =
                turn.streaming &&
                i === messages.length - 1 &&
                m.role === 'assistant';
              return (
                <MessageBubble
                  key={m.id ?? i}
                  message={m}
                  variant="compact"
                  streaming={isStreamingLast}
                  workspaceUrl={me?.workspaceUrl ?? ''}
                  // The agent's traces land in `agentMlflowExperimentId`
                  // (the experiment we auto-create at server boot from
                  // `agentMlflowExperimentPath`). Fall back to the
                  // hardcoded `mlflowExperimentId` for setups that pin a
                  // legacy experiment via config.
                  experimentId={
                    config?.agentMlflowExperimentId ??
                    config?.mlflowExperimentId ??
                    null
                  }
                />
              );
            })}
          </div>

          {/* "Ask about this" — the current page's starters */}
          {showPageStarters && page && page.starters.length > 0 && !turn.streaming && messages.length > 0 && (
            <div className="px-4 py-2 border-t border-border bg-muted/30 space-y-1.5">
              <div className="text-[10px] font-semibold uppercase tracking-[0.12em] text-muted-foreground">
                About {page.label}
              </div>
              <div className="flex flex-wrap gap-1.5">
                {page.starters.map((q) => (
                  <button
                    key={q}
                    onClick={() => sendPick(q)}
                    className="rounded-full border border-border bg-card px-2.5 py-1 text-[11px] font-medium hover:border-foreground/30 transition-colors text-left"
                  >
                    {q}
                  </button>
                ))}
              </div>
            </div>
          )}

          {/* Suggested-next chips above the input (agent follow-ups) */}
          {!showPageStarters && suggestions.length > 0 && !turn.streaming && messages.length > 0 && (
            <div className="px-4 py-2 border-t border-border bg-muted/30">
              <SuggestedNext
                items={suggestions}
                variant="dock"
                onPick={sendPick}
              />
            </div>
          )}

          {/* Input */}
          <form
            onSubmit={onSubmit}
            className="border-t border-border px-3 py-2.5 bg-card flex items-end gap-2"
          >
            <input
              value={input}
              onChange={(e) => setInput(e.target.value)}
              placeholder={turn.streaming ? 'Working…' : page ? `Ask about ${page.label}…` : 'Ask anything'}
              disabled={turn.streaming}
              className="flex-1 rounded-md border border-border bg-background px-3 py-1.5 text-sm outline-none focus:border-foreground/40"
            />
            {turn.streaming ? (
              <button
                type="button"
                onClick={turn.stop}
                className="inline-flex items-center justify-center size-8 rounded-md bg-destructive text-destructive-foreground hover:opacity-90 transition-opacity"
                aria-label="Stop"
                title="Stop"
              >
                <Square className="size-3.5 fill-current" />
              </button>
            ) : (
              <button
                type="submit"
                disabled={!input.trim()}
                className="inline-flex items-center justify-center size-8 rounded-md bg-foreground text-background disabled:opacity-30 hover:opacity-90 transition-opacity"
                aria-label="Send"
              >
                <ArrowUp className="size-4" />
              </button>
            )}
          </form>
          </>)}
        </aside>
      )}
    </>
  );
}

// ---------------------------------------------------------------------------

function EmptyState({
  starters,
  onPick,
}: {
  starters: Array<{ label: string; prompt: string }>;
  onPick: (prompt: string) => void;
}) {
  return (
    <div className="h-full flex flex-col items-center justify-center gap-3 text-center px-4">
      <div className="size-12 rounded-full bg-muted flex items-center justify-center">
        <Sparkles className="size-5 text-muted-foreground" />
      </div>
      <div>
        <div className="font-semibold text-sm">Ask me anything</div>
        <div className="text-xs text-muted-foreground mt-0.5">
          Data questions come back with a chart and table; I can also draft and apply fixes.
        </div>
      </div>
      <div className="mt-2 flex flex-col items-center gap-1.5 max-w-full">
        {starters.map((st) => (
          <button
            key={st.prompt}
            onClick={() => onPick(st.prompt)}
            className="max-w-full rounded-full border border-border bg-card px-3 py-1.5 text-xs font-medium hover:border-foreground/30 transition-colors inline-flex items-center gap-1.5"
          >
            <span className="truncate">{st.label}</span>
            <ArrowRight className="size-3 shrink-0" />
          </button>
        ))}
      </div>
    </div>
  );
}

// ---------------------------------------------------------------------------

function ago(iso: string): string {
  const m = Math.max(0, Math.round((Date.now() - new Date(iso).getTime()) / 60000));
  if (m < 1) return 'just now';
  if (m < 60) return `${m}m ago`;
  const h = Math.round(m / 60);
  if (h < 24) return `${h}h ago`;
  return `${Math.round(h / 24)}d ago`;
}

function ChatList({
  chats,
  activeId,
  onOpen,
  onDelete,
  onNew,
}: {
  chats: Array<{ id: string; title: string; updatedAt: string }>;
  activeId: string | null;
  onOpen: (id: string) => void;
  onDelete: (id: string) => void;
  onNew: () => void;
}) {
  return (
    <div className="flex-1 overflow-y-auto bg-background">
      <div className="p-3 border-b border-border">
        <button
          onClick={onNew}
          className="w-full inline-flex items-center justify-center gap-2 rounded-md border border-border bg-card px-3 py-2 text-sm font-medium hover:border-foreground/40 transition-colors"
        >
          <PenSquare className="size-4" /> New chat
        </button>
      </div>
      {chats.length === 0 ? (
        <div className="p-6 text-center text-xs text-muted-foreground">No saved chats yet.</div>
      ) : (
        <ul className="divide-y divide-border">
          {chats.map((c) => {
            const active = c.id === activeId;
            const label = ['New conversation', 'Assistant'].includes(c.title) ? 'New chat' : c.title;
            return (
              <li key={c.id} className="group/chat relative">
                <button
                  onClick={() => onOpen(c.id)}
                  className={`w-full text-left px-4 py-2.5 pr-10 hover:bg-muted/50 transition-colors ${active ? 'bg-muted/60' : ''}`}
                >
                  <div className="flex items-center gap-2">
                    <MessagesSquare className="size-3.5 shrink-0 text-muted-foreground" />
                    <span className={`text-sm truncate ${active ? 'font-semibold' : ''}`}>{label}</span>
                  </div>
                  <div className="text-[10px] text-muted-foreground pl-5.5 mt-0.5">
                    {active ? 'Current chat · ' : ''}
                    {ago(c.updatedAt)}
                  </div>
                </button>
                <button
                  onClick={() => onDelete(c.id)}
                  className="absolute right-2 top-1/2 -translate-y-1/2 p-1.5 rounded text-muted-foreground hover:text-destructive hover:bg-muted transition-colors"
                  aria-label="Delete chat"
                  title="Delete chat"
                >
                  <Trash2 className="size-3.5" />
                </button>
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
}
