/**
 * Conversation storage for the Helix AI dock.
 *
 * Schema mirrors what we'll put in Lakebase Postgres later:
 *   conversations (id, title, created_at, updated_at, message_count, ...)
 *   messages      (id, conversation_id, role, content, grounded_at, created_at)
 *
 * For now the backend is localStorage. Swapping to Lakebase is a matter of
 * replacing this module with a thin client over /api/ai/conversations
 * (same function signatures, just async fetch calls). No dock code change
 * needed.
 *
 * Keys:
 *   helix-ai-conversations          → JSON array of ConversationMeta
 *   helix-ai-conversation-<id>      → JSON array of StoredMessage
 *   helix-ai-active-conversation    → string id of the active conversation
 *
 * Migration: if the legacy single-thread key `helix-ai-dock-thread` is
 * present on first load, its messages are folded into a new conversation
 * titled "Earlier conversation" and the legacy key is deleted.
 */

export type ConversationRole = "user" | "assistant";

export type StoredMessage = {
  id: string;
  role: ConversationRole;
  content: string;
  /** Page id the assistant was grounded on at the time of this turn. */
  groundedAt?: string;
  /** Friendly grounding name (e.g., "Equities Screener") captured at
   *  message time so the "now on X" divider stays accurate after the
   *  user navigates away. Without this, the divider always reads the
   *  current page, retconning history. */
  groundedAtName?: string;
  createdAt: number;
};

export type ConversationMeta = {
  id: string;
  title: string;
  createdAt: number;
  updatedAt: number;
  messageCount: number;
};

const LIST_KEY = "helix-ai-conversations";
const ACTIVE_KEY = "helix-ai-active-conversation";
const MESSAGES_PREFIX = "helix-ai-conversation-";
const LEGACY_THREAD_KEY = "helix-ai-dock-thread";

const MAX_PERSISTED_MESSAGES = 200;
const TITLE_MAX = 48;

function isBrowser() {
  return typeof window !== "undefined" && typeof localStorage !== "undefined";
}

function readJson<T>(key: string, fallback: T): T {
  if (!isBrowser()) return fallback;
  try {
    const raw = localStorage.getItem(key);
    if (!raw) return fallback;
    return JSON.parse(raw) as T;
  } catch {
    return fallback;
  }
}

function writeJson(key: string, value: unknown): void {
  if (!isBrowser()) return;
  try {
    localStorage.setItem(key, JSON.stringify(value));
  } catch {
    // Quota exceeded / SSR / private mode — silently ignore. The dock will
    // still work for the current session; it just won't persist.
  }
}

function newId(): string {
  // nanoid-style 11-char id, no external dep — collision-safe enough for
  // per-browser conversation lists.
  const arr = new Uint8Array(8);
  if (isBrowser() && window.crypto?.getRandomValues) {
    window.crypto.getRandomValues(arr);
  } else {
    for (let i = 0; i < arr.length; i++) arr[i] = Math.floor(Math.random() * 256);
  }
  return Array.from(arr, (b) => b.toString(36).padStart(2, "0")).join("").slice(0, 11);
}

/** Derive a short conversation title from the first user message. */
export function deriveTitle(firstUserMessage: string): string {
  const clean = firstUserMessage.replace(/\s+/g, " ").trim();
  if (clean.length <= TITLE_MAX) return clean;
  return clean.slice(0, TITLE_MAX - 1).trimEnd() + "…";
}

/* ── list operations ─────────────────────────────────────────────── */

export function loadConversations(): ConversationMeta[] {
  return readJson<ConversationMeta[]>(LIST_KEY, []);
}

function saveConversations(list: ConversationMeta[]): void {
  // Newest first.
  const sorted = [...list].sort((a, b) => b.updatedAt - a.updatedAt);
  writeJson(LIST_KEY, sorted);
}

export function getActiveConversationId(): string | null {
  if (!isBrowser()) return null;
  return localStorage.getItem(ACTIVE_KEY);
}

export function setActiveConversationId(id: string | null): void {
  if (!isBrowser()) return;
  if (id == null) localStorage.removeItem(ACTIVE_KEY);
  else localStorage.setItem(ACTIVE_KEY, id);
}

/* ── messages per conversation ───────────────────────────────────── */

export function loadMessages(conversationId: string): StoredMessage[] {
  return readJson<StoredMessage[]>(MESSAGES_PREFIX + conversationId, []);
}

/** Cheap equality for "did this conversation's content actually change?".
 *  Compares length + the last message's id and content — enough to tell a
 *  no-op view-reload from a real new/streamed turn without deep-comparing. */
function sameMessages(a: StoredMessage[], b: StoredMessage[]): boolean {
  if (a.length !== b.length) return false;
  if (a.length === 0) return true;
  const la = a[a.length - 1];
  const lb = b[b.length - 1];
  return la.id === lb.id && la.content === lb.content;
}

export function saveMessages(conversationId: string, messages: StoredMessage[]): void {
  // Bound storage growth.
  const bounded = messages.slice(-MAX_PERSISTED_MESSAGES);
  const prev = readJson<StoredMessage[]>(MESSAGES_PREFIX + conversationId, []);
  writeJson(MESSAGES_PREFIX + conversationId, bounded);

  // Keep the meta entry in sync (updatedAt, messageCount, auto-title from
  // first user message if blank).
  const list = loadConversations();
  const idx = list.findIndex((c) => c.id === conversationId);
  if (idx >= 0) {
    const meta = list[idx];
    const firstUser = bounded.find((m) => m.role === "user");
    // Only derive a real title from the first user message. NEVER persist the
    // "New conversation" placeholder as the stored title: doing so makes
    // meta.title truthy and permanently defeats the `meta.title ||` guard on
    // every later save, freezing the label at "New conversation". Leave it
    // blank until there's a real question; the dock renders the placeholder at
    // display time (`c.title || "New conversation"`).
    const title = meta.title || (firstUser ? deriveTitle(firstUser.content) : "");
    // Only bump updatedAt when the messages actually changed. Loading a
    // conversation to VIEW it re-saves identical content via the dock's
    // persist effect — that must NOT reorder the list. Without this guard,
    // simply selecting a conversation bumps it to the top; with it, selection
    // only moves the highlight and the chronological order stays put.
    const changed = !sameMessages(prev, bounded);
    list[idx] = {
      ...meta,
      title,
      updatedAt: changed ? Date.now() : meta.updatedAt,
      messageCount: bounded.length,
    };
    saveConversations(list);
  }
}

/* ── create / delete ─────────────────────────────────────────────── */

export function createConversation(opts?: { title?: string; activate?: boolean }): ConversationMeta {
  const now = Date.now();
  const meta: ConversationMeta = {
    id: newId(),
    title: opts?.title ?? "",
    createdAt: now,
    updatedAt: now,
    messageCount: 0,
  };
  const list = loadConversations();
  saveConversations([meta, ...list]);
  writeJson(MESSAGES_PREFIX + meta.id, []);
  if (opts?.activate !== false) setActiveConversationId(meta.id);
  return meta;
}

export function deleteConversation(id: string): void {
  const list = loadConversations().filter((c) => c.id !== id);
  saveConversations(list);
  if (isBrowser()) localStorage.removeItem(MESSAGES_PREFIX + id);
  if (getActiveConversationId() === id) {
    setActiveConversationId(list[0]?.id ?? null);
  }
}

/** Wipe every stored conversation: all message blobs, the list, and the
 *  active pointer. The caller is responsible for starting a fresh
 *  conversation afterwards. */
export function clearAllConversations(): void {
  if (!isBrowser()) return;
  for (const c of loadConversations()) {
    localStorage.removeItem(MESSAGES_PREFIX + c.id);
  }
  localStorage.removeItem(LIST_KEY);
  localStorage.removeItem(ACTIVE_KEY);
}

export function renameConversation(id: string, title: string): void {
  const list = loadConversations();
  const idx = list.findIndex((c) => c.id === id);
  if (idx < 0) return;
  list[idx] = { ...list[idx], title: title.trim() || "Untitled", updatedAt: Date.now() };
  saveConversations(list);
}

/* ── migration ───────────────────────────────────────────────────── */

/**
 * Pulls the legacy single-thread key `helix-ai-dock-thread` into a fresh
 * "Earlier conversation" if present. Idempotent — safe to call on every
 * mount; only does work the first time.
 */
export function migrateLegacyThreadIfPresent(): void {
  if (!isBrowser()) return;
  const raw = localStorage.getItem(LEGACY_THREAD_KEY);
  if (!raw) return;

  try {
    const legacy = JSON.parse(raw) as Array<{
      id?: string;
      role?: ConversationRole;
      content?: string;
      groundedAt?: string;
    }>;
    if (Array.isArray(legacy) && legacy.length) {
      const conv = createConversation({ title: "Earlier conversation", activate: false });
      const messages: StoredMessage[] = legacy
        .filter((m) => m && (m.role === "user" || m.role === "assistant") && typeof m.content === "string")
        .map((m, i) => ({
          id: m.id ?? `legacy-${i}`,
          role: m.role as ConversationRole,
          content: m.content as string,
          groundedAt: m.groundedAt,
          createdAt: Date.now() - (legacy.length - i) * 1000,
        }));
      saveMessages(conv.id, messages);
    }
  } catch {
    // ignore corrupt legacy state
  }
  localStorage.removeItem(LEGACY_THREAD_KEY);
}

/**
 * Ensure there is at least one conversation and an active selection.
 * Returns the active conversation id. Idempotent.
 */
export function ensureActiveConversation(): string {
  migrateLegacyThreadIfPresent();
  let active = getActiveConversationId();
  const list = loadConversations();
  if (active && list.some((c) => c.id === active)) return active;
  if (list.length) {
    active = list[0].id;
    setActiveConversationId(active);
    return active;
  }
  const fresh = createConversation();
  return fresh.id;
}
