// Persona persistence — cookie + sessionStorage sync (proserve base.html pattern).
const KEY = "aiSpendPersona"
const COOKIE = "selectedPersona"

export function readPersona(defaultId = "cfo"): string {
  const ss = typeof window !== "undefined" ? window.sessionStorage.getItem(KEY) : null
  if (ss) return ss
  const raw = typeof document !== "undefined" ? document.cookie.split(";").map((c) => c.trim()).find((c) => c.startsWith(COOKIE + "=")) : null
  const ck = raw ? decodeURIComponent(raw.split("=")[1]) : null
  return ck || defaultId
}

export function writePersona(id: string) {
  try {
    window.sessionStorage.setItem(KEY, id)
    document.cookie = `${COOKIE}=${encodeURIComponent(id)}; path=/; max-age=${60 * 60 * 24 * 30}; SameSite=Lax`
  } catch {
    /* ignore */
  }
}
