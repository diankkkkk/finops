"use client";

import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from "react";

/**
 * PageActionsContext — Phase 2 primitive.
 *
 * Pages register typed action handlers that the AI dock can surface and
 * dispatch. Two consumer paths:
 *
 *   1. Dock renders "Quick actions" chips for the registered actions
 *      (MVP). Clicking a chip fires the handler directly. Zero LLM
 *      involvement.
 *
 *   2. (Phase 2.5) Dock POSTs the action manifest to the MAS as a tool
 *      catalog. LLM emits a fenced ```action JSON block when the user's
 *      prompt matches one of the actions. Dock parses the block from
 *      the streamed response and dispatches via this context.
 *
 * Pages opt in. Pages with no actions stay read-only — the dock just
 * answers questions.
 */

/** Field in a parametric action's argsSchema. The LLM authors values for
 *  each field; the page consumes them in `run(args)`. */
export type PageActionArgField = {
  name: string;
  type: "number" | "string" | "boolean" | "string[]";
  description?: string;
  required?: boolean;
  /** Optional enum-style allowed values for short string fields. */
  enum?: string[];
};

export type PageActionArgsSchema = {
  fields: PageActionArgField[];
};

export type PageAction = {
  /** Stable id (also doubles as the tool name in the LLM manifest). */
  id: string;
  /** Short label shown on chips and in the LLM tool catalog. */
  label: string;
  /** One-line description shown in the LLM tool catalog. */
  description?: string;
  /** Quick-action chip copy. Defaults to `label`. */
  chipLabel?: string;
  /** Whether to surface this as a chip in the dock. Default true. */
  showAsChip?: boolean;
  /** Whether the action's target state is already the page's current
   *  state. The LLM sees this in the manifest and avoids proposing
   *  actions that would be no-ops. Pages compute this inline from their
   *  own state on every render. Only meaningful for canned (zero-arg)
   *  actions — parametric actions don't have a single "active" state. */
  isActive?: boolean;
  /** For parametric actions: schema describing the args the LLM may
   *  author. Omit for canned (zero-arg) actions. */
  argsSchema?: PageActionArgsSchema;
  /** The handler the page registers. The dock invokes this with the
   *  LLM-authored args (or no args, for canned actions) when the user
   *  clicks Apply. */
  run: (args?: Record<string, unknown>) => void;
};

type Ctx = {
  /** All actions registered for the active page. */
  actions: PageAction[];
  /** Page calls this once on mount with its current action set. The
   *  returned function clears the registration on unmount. */
  register: (actions: PageAction[]) => () => void;
  /** Dock calls this when the user clicks Apply on an action pill (or a
   *  chip). For parametric actions, the LLM-authored args are passed
   *  through. */
  dispatch: (id: string, args?: Record<string, unknown>) => void;
};

const PageActionsContext = createContext<Ctx | null>(null);

export function PageActionsProvider({ children }: { children: ReactNode }) {
  const [actions, setActions] = useState<PageAction[]>([]);
  const registeredRef = useRef<PageAction[]>([]);

  const register = useCallback((next: PageAction[]) => {
    registeredRef.current = next;
    setActions(next);
    return () => {
      // Only clear if we're still the active registration; another page
      // may have already re-registered before this unmount fires.
      if (registeredRef.current === next) {
        registeredRef.current = [];
        setActions([]);
      }
    };
  }, []);

  const dispatch = useCallback(
    (id: string, args?: Record<string, unknown>) => {
      const action = actions.find((a) => a.id === id);
      if (!action) return;
      try {
        action.run(args);
      } catch (err) {
        // Demo-grade error swallow; in production we'd surface via toast.
        // eslint-disable-next-line no-console
        console.error("PageAction failed:", id, err);
      }
    },
    [actions],
  );

  const value = useMemo(() => ({ actions, register, dispatch }), [actions, register, dispatch]);

  return <PageActionsContext.Provider value={value}>{children}</PageActionsContext.Provider>;
}

/** Page-side hook: call once with the page's action list. Re-registers
 *  whenever the action list changes (referentially). */
export function useRegisterPageActions(actions: PageAction[]): void {
  const ctx = useContext(PageActionsContext);
  // Stringify-compare so callers can rebuild the array on each render
  // without thrashing the registration. Includes isActive + argsSchema
  // shape so the manifest sent to the LLM stays in sync with current
  // page state.
  const key = actions
    .map(
      (a) =>
        `${a.id}:${a.label}:${a.chipLabel ?? ""}:${a.showAsChip ?? true}:` +
        `${a.isActive ?? false}:${a.argsSchema ? JSON.stringify(a.argsSchema) : ""}`,
    )
    .join("|");
  useEffect(() => {
    if (!ctx) return;
    return ctx.register(actions);
    // We intentionally key on the stringified shape, not the array
    // reference — handlers get re-bound every render but the action
    // set is stable. The handlers themselves close over current state
    // via the page's own scope.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key]);
}

/** Dock-side hook: read the active page's actions + a dispatcher. */
export function usePageActions(): Ctx {
  const ctx = useContext(PageActionsContext);
  if (!ctx) {
    throw new Error("usePageActions must be used inside PageActionsProvider");
  }
  return ctx;
}
