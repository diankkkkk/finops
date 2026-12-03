// Theme handling — light/dark with system-preference default and localStorage persistence.
// The pre-paint inline script in index.html applies a stored choice before first paint
// (no flash); this module keeps React in sync and persists explicit user choices.
export type Theme = "light" | "dark"
const KEY = "ai-spend-theme"

export function systemPrefersDark(): boolean {
  try { return window.matchMedia?.("(prefers-color-scheme: dark)").matches ?? false } catch { return false }
}

export function storedTheme(): Theme | null {
  try {
    const v = localStorage.getItem(KEY)
    return v === "light" || v === "dark" ? v : null
  } catch { return null }
}

/** The theme to render right now: explicit choice if any, else the OS preference. */
export function effectiveTheme(): Theme {
  return storedTheme() ?? (systemPrefersDark() ? "dark" : "light")
}

/** Paint the theme (no persistence) — sets the attribute the CSS keys off. */
export function applyTheme(t: Theme): void {
  const root = document.documentElement
  root.setAttribute("data-theme", t)
  root.style.colorScheme = t
  const meta = document.querySelector('meta[name="theme-color"]')
  if (meta) meta.setAttribute("content", t === "dark" ? "#0f151c" : "#ffffff")
}

/** Persist an explicit user choice and paint it. */
export function setTheme(t: Theme): void {
  try { localStorage.setItem(KEY, t) } catch { /* private mode / blocked storage */ }
  applyTheme(t)
}
