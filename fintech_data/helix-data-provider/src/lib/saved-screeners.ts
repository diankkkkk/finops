/**
 * Saved screeners — demo-grade localStorage persistence for filter
 * sets the user (or the LLM via the `save-screener` page action)
 * names and reruns. In a real Databricks Apps deployment this lands
 * in a UC Delta table; localStorage keeps the demo wholly client-side
 * with no API surface to mock.
 */

export type SavedScreener = {
  id: string;
  name: string;
  description?: string;
  preset: Record<string, unknown>;
  createdAt: string;
};

const STORAGE_KEY = "helix.saved-screeners";

function read(): SavedScreener[] {
  if (typeof window === "undefined") return [];
  try {
    const raw = window.localStorage.getItem(STORAGE_KEY);
    if (!raw) return [];
    const parsed = JSON.parse(raw);
    return Array.isArray(parsed) ? (parsed as SavedScreener[]) : [];
  } catch {
    return [];
  }
}

function write(list: SavedScreener[]) {
  if (typeof window === "undefined") return;
  try {
    window.localStorage.setItem(STORAGE_KEY, JSON.stringify(list));
  } catch {
    /* quota / privacy mode — drop silently */
  }
}

export function listSavedScreeners(): SavedScreener[] {
  return read();
}

export function saveScreener(
  name: string,
  preset: Record<string, unknown>,
  description?: string,
): SavedScreener {
  const cleanName = (name || "").trim() || "Untitled screen";
  const cleanDesc = (description || "").trim();
  const existing = read();
  const entry: SavedScreener = {
    id: `scr-${Date.now()}`,
    name: cleanName,
    description: cleanDesc || undefined,
    preset,
    createdAt: new Date().toISOString(),
  };
  write([entry, ...existing.filter((s) => s.name !== cleanName)]);
  return entry;
}

export function deleteSavedScreener(id: string) {
  write(read().filter((s) => s.id !== id));
}

/** Event name dispatched on `window` after a save so pages that listed
 *  saved screens at first render can re-read. */
export const SAVED_SCREENERS_EVENT = "helix:saved-screeners-changed";

export function emitChange() {
  if (typeof window === "undefined") return;
  window.dispatchEvent(new CustomEvent(SAVED_SCREENERS_EVENT));
}
