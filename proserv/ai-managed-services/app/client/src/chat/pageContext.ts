/**
 * Page-aware assistant context. A page registers what it is about (a label
 * and a few starter questions); the docked assistant shows those starters
 * and the "Ask about this" button opens the dock with them.
 *
 *   usePageAssistant({ label: `Client · ${name}`, starters: [...] });
 */
import { useEffect, useSyncExternalStore } from 'react';

export type PageAssistant = { label: string; starters: string[] };

let current: PageAssistant | null = null;
const listeners = new Set<() => void>();
const emit = () => listeners.forEach((fn) => fn());

export const pageContext = {
  get: () => current,
  set(ctx: PageAssistant | null) {
    current = ctx;
    emit();
  },
  subscribe(fn: () => void) {
    listeners.add(fn);
    return () => {
      listeners.delete(fn);
    };
  },
};

/** Register the current page's assistant context (cleared on unmount). */
export function usePageAssistant(ctx: PageAssistant | null) {
  const key = ctx ? `${ctx.label}|${ctx.starters.join('|')}` : '';
  useEffect(() => {
    pageContext.set(ctx);
    return () => {
      if (pageContext.get()?.label === ctx?.label) pageContext.set(null);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key]);
}

export function useCurrentPageAssistant(): PageAssistant | null {
  return useSyncExternalStore(pageContext.subscribe, pageContext.get, pageContext.get);
}
