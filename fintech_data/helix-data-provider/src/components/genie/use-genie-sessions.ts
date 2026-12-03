"use client";

/**
 * Per-space Genie conversation history with localStorage persistence.
 *
 * Each Genie space owns an independent list of conversations. Switching
 * spaces preserves the previous space's active thread, and reloads keep
 * everything (questions, generated SQL, results, suggested follow-ups).
 *
 * Storage layout (localStorage["helix.genie.history.v1"]):
 *   {
 *     bySpace: { [spaceId]: StoredConversation[] },  // newest first
 *     active:  { [spaceId]: string | null },         // active conversation id
 *   }
 *
 * Conversations get two id phases:
 *   - "pending-<uuid>" before start-conversation resolves
 *   - Genie's conversation_id afterwards
 * The hook flips the id once start-conversation returns, keeping the
 * picker's selection coherent.
 */

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import type { GenieMessage, GenieQueryResult } from "@/lib/databricks-genie";

const STORAGE_KEY = "helix.genie.history.v1";
const MAX_CONVERSATIONS_PER_SPACE = 25;

export type StoredTurn = {
  id: string;
  question: string;
  message: GenieMessage | null;
  attachmentResults: Record<string, GenieQueryResult>;
  error: string | null;
};

export type StoredConversation = {
  /** "pending-<uuid>" before start-conversation resolves; then Genie's conversation_id. */
  id: string;
  spaceId: string;
  title: string;
  createdAt: number;
  updatedAt: number;
  turns: StoredTurn[];
};

type Snapshot = {
  bySpace: Record<string, StoredConversation[]>;
  active: Record<string, string | null>;
};

const EMPTY: Snapshot = { bySpace: {}, active: {} };

function readSnapshot(): Snapshot {
  if (typeof window === "undefined") return EMPTY;
  try {
    const raw = window.localStorage.getItem(STORAGE_KEY);
    if (!raw) return EMPTY;
    const parsed = JSON.parse(raw) as Snapshot;
    if (!parsed || typeof parsed !== "object") return EMPTY;
    return {
      bySpace: parsed.bySpace ?? {},
      active: parsed.active ?? {},
    };
  } catch {
    return EMPTY;
  }
}

function writeSnapshot(s: Snapshot) {
  if (typeof window === "undefined") return;
  try {
    window.localStorage.setItem(STORAGE_KEY, JSON.stringify(s));
  } catch {
    // Storage full / disabled — fall through, state still lives in memory.
  }
}

function makeUuid(): string {
  if (typeof crypto !== "undefined" && "randomUUID" in crypto) {
    return crypto.randomUUID();
  }
  return `${Date.now()}-${Math.random().toString(36).slice(2)}`;
}

function truncate(s: string, n: number): string {
  const trimmed = s.trim().replace(/\s+/g, " ");
  return trimmed.length > n ? trimmed.slice(0, n - 1) + "…" : trimmed;
}

export type UseGenieSessionsReturn = {
  /** Conversations for the active space, newest first. */
  conversations: StoredConversation[];
  /** Active conversation id for the active space (or null = "New"). */
  activeId: string | null;
  /** Active conversation object (resolved from activeId). */
  active: StoredConversation | null;
  /** Genie's conversation_id of the active conversation, when known. */
  genieConversationId: string | null;
  /** Append a turn to the active conversation, creating one if needed.
   *  Returns the conversation's current local id. */
  startTurn: (question: string) => { conversationId: string; turnId: string };
  /** Update the last turn of the active conversation in place. */
  patchLastTurn: (patch: Partial<StoredTurn>) => void;
  /** Swap our pending-<uuid> id for Genie's real conversation_id once
   *  start-conversation returns. No-op if the active conversation already
   *  has a real id. */
  setActiveGenieId: (genieId: string) => void;
  /** Start a new conversation (clears activeId). Next startTurn creates one. */
  newConversation: () => void;
  /** Switch to a different past conversation in this space. */
  switchTo: (conversationId: string) => void;
  /** Remove a conversation. */
  deleteConversation: (conversationId: string) => void;
};

export function useGenieSessions(spaceId: string): UseGenieSessionsReturn {
  // SSR-safe: render EMPTY initially (matches the server's HTML — there's no
  // window/localStorage on the server). After mount, read localStorage and
  // set state. This causes ONE post-hydration render but avoids the
  // hydration-mismatch error that a lazy initializer caused (server "New"
  // vs client "<conversation title>" diverged in the DOM tree).
  const [snapshot, setSnapshot] = useState<Snapshot>(EMPTY);
  const hydratedRef = useRef(false);

  useEffect(() => {
    setSnapshot(readSnapshot());
    hydratedRef.current = true;
  }, []);

  // Persist whenever snapshot changes — but only after hydration, so we
  // don't immediately overwrite localStorage with EMPTY on first render.
  useEffect(() => {
    if (!hydratedRef.current) return;
    writeSnapshot(snapshot);
  }, [snapshot]);

  const conversations = useMemo(
    () => snapshot.bySpace[spaceId] ?? [],
    [snapshot, spaceId],
  );
  const activeId = snapshot.active[spaceId] ?? null;
  const active = useMemo(
    () => (activeId ? conversations.find((c) => c.id === activeId) ?? null : null),
    [conversations, activeId],
  );
  const genieConversationId = active && !active.id.startsWith("pending-") ? active.id : null;

  /* ── mutators ──────────────────────────────────────────────────── */

  const updateSpace = useCallback(
    (
      spaceIdLocal: string,
      patch: (list: StoredConversation[]) => StoredConversation[],
      newActive?: string | null,
    ) => {
      setSnapshot((prev) => {
        const list = prev.bySpace[spaceIdLocal] ?? [];
        const nextList = patch(list).slice(0, MAX_CONVERSATIONS_PER_SPACE);
        const nextBySpace = { ...prev.bySpace, [spaceIdLocal]: nextList };
        const nextActive =
          newActive !== undefined
            ? { ...prev.active, [spaceIdLocal]: newActive }
            : prev.active;
        return { bySpace: nextBySpace, active: nextActive };
      });
    },
    [],
  );

  const startTurn = useCallback(
    (question: string) => {
      const trimmed = question.trim();
      const turnId = makeUuid();
      const now = Date.now();

      let createdConversationId: string | null = null;

      setSnapshot((prev) => {
        const list = prev.bySpace[spaceId] ?? [];
        const currentActiveId = prev.active[spaceId] ?? null;
        const existing = currentActiveId
          ? list.find((c) => c.id === currentActiveId)
          : null;

        if (existing) {
          // Append turn to active conversation, move it to top of list.
          const updatedConvo: StoredConversation = {
            ...existing,
            updatedAt: now,
            turns: [
              ...existing.turns,
              {
                id: turnId,
                question: trimmed,
                message: null,
                attachmentResults: {},
                error: null,
              },
            ],
          };
          const nextList = [
            updatedConvo,
            ...list.filter((c) => c.id !== existing.id),
          ];
          return {
            bySpace: { ...prev.bySpace, [spaceId]: nextList },
            active: prev.active,
          };
        }

        // No active conversation → create one. Use pending-* id until the
        // start-conversation response gives us the real Genie id.
        const newId = `pending-${makeUuid()}`;
        createdConversationId = newId;
        const newConvo: StoredConversation = {
          id: newId,
          spaceId,
          title: truncate(trimmed, 60) || "(empty question)",
          createdAt: now,
          updatedAt: now,
          turns: [
            {
              id: turnId,
              question: trimmed,
              message: null,
              attachmentResults: {},
              error: null,
            },
          ],
        };
        return {
          bySpace: {
            ...prev.bySpace,
            [spaceId]: [newConvo, ...list].slice(0, MAX_CONVERSATIONS_PER_SPACE),
          },
          active: { ...prev.active, [spaceId]: newId },
        };
      });

      // Best-effort: read back conversation id from current activeId after
      // the dispatch; if we just created one we know its id locally.
      const cid = createdConversationId ?? snapshot.active[spaceId] ?? "";
      return { conversationId: cid, turnId };
    },
    [spaceId, snapshot.active],
  );

  const patchLastTurn = useCallback(
    (patch: Partial<StoredTurn>) => {
      // CRITICAL: read the active conversation id from `prev` inside the
      // setter, not from a closure-captured snapshot. After setActiveGenieId
      // swaps `pending-<uuid>` → real conversation_id, a closure-captured
      // active map would point at the old (now-gone) pending id and the
      // mutation would silently no-op.
      setSnapshot((prev) => {
        const cid = prev.active[spaceId];
        if (!cid) return prev;
        const list = prev.bySpace[spaceId] ?? [];
        let touched = false;
        const nextList = list.map((c) => {
          if (c.id !== cid || c.turns.length === 0) return c;
          touched = true;
          const lastIdx = c.turns.length - 1;
          const nextTurns = c.turns.slice();
          nextTurns[lastIdx] = { ...nextTurns[lastIdx], ...patch };
          return { ...c, updatedAt: Date.now(), turns: nextTurns };
        });
        if (!touched) return prev;
        return { ...prev, bySpace: { ...prev.bySpace, [spaceId]: nextList } };
      });
    },
    [spaceId],
  );

  const setActiveGenieId = useCallback(
    (genieId: string) => {
      setSnapshot((prev) => {
        const cid = prev.active[spaceId];
        if (!cid || cid === genieId) return prev;
        const list = prev.bySpace[spaceId] ?? [];
        // If a conversation already exists with this genieId (unlikely
        // collision, but be safe), keep that one.
        if (list.some((c) => c.id === genieId)) {
          return { ...prev, active: { ...prev.active, [spaceId]: genieId } };
        }
        const nextList = list.map((c) =>
          c.id === cid ? { ...c, id: genieId } : c,
        );
        return {
          bySpace: { ...prev.bySpace, [spaceId]: nextList },
          active: { ...prev.active, [spaceId]: genieId },
        };
      });
    },
    [spaceId],
  );

  const newConversation = useCallback(() => {
    updateSpace(spaceId, (list) => list, null);
  }, [spaceId, updateSpace]);

  const switchTo = useCallback(
    (conversationId: string) => {
      updateSpace(spaceId, (list) => list, conversationId);
    },
    [spaceId, updateSpace],
  );

  const deleteConversation = useCallback(
    (conversationId: string) => {
      setSnapshot((prev) => {
        const list = prev.bySpace[spaceId] ?? [];
        const nextList = list.filter((c) => c.id !== conversationId);
        const wasActive = prev.active[spaceId] === conversationId;
        return {
          bySpace: { ...prev.bySpace, [spaceId]: nextList },
          active: { ...prev.active, [spaceId]: wasActive ? null : prev.active[spaceId] },
        };
      });
    },
    [spaceId],
  );

  return {
    conversations,
    activeId,
    active,
    genieConversationId,
    startTurn,
    patchLastTurn,
    setActiveGenieId,
    newConversation,
    switchTo,
    deleteConversation,
  };
}
