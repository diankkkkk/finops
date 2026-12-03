/**
 * Admin-page preferences (persisted in localStorage). Technical details —
 * per-message "View trace" links and the "Show agent steps" toggle in the
 * Ask Genie popup — are OFF by default so the demo reads as a business app;
 * turn them on from Admin for technical audiences.
 */
import { useSyncExternalStore } from 'react';

const KEY = 'app:admin:show-tech-details';
const listeners = new Set<() => void>();

function read(): boolean {
  try {
    return window.localStorage.getItem(KEY) === '1';
  } catch {
    return false;
  }
}

export function setShowTechDetails(v: boolean) {
  try {
    window.localStorage.setItem(KEY, v ? '1' : '0');
  } catch { /* no-op */ }
  listeners.forEach((fn) => fn());
}

export function useShowTechDetails(): boolean {
  return useSyncExternalStore(
    (fn) => {
      listeners.add(fn);
      return () => listeners.delete(fn);
    },
    read,
    () => false,
  );
}
