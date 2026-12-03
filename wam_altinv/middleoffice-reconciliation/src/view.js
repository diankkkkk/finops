// Global recon-view selector + fetch interceptor.
//
// The app has two datasets behind one UI:
//   • "live" — the streaming schema (trickles in as the pipeline reconciles)
//   • "eod"  — a FROZEN end-of-day snapshot (complete, stable, instant)
// The backend chooses the schema per request from a ?view= query param. Rather
// than thread that param through every fetch() in every component, we install a
// one-time wrapper around window.fetch that appends ?view=<current> to every
// same-origin /data/ request. Components keep calling fetch('/data/...') unchanged.

let _view = 'live'

export function getView() { return _view }
export function setView(v) { _view = v === 'eod' ? 'eod' : 'live' }

let _installed = false
export function installViewFetch() {
  if (_installed || typeof window === 'undefined') return
  _installed = true
  const orig = window.fetch.bind(window)
  window.fetch = (input, init) => {
    try {
      // Only touch our own data API; leave everything else exactly as-is.
      const url = typeof input === 'string' ? input : (input && input.url) || ''
      if (url.startsWith('/data/')) {
        const u = new URL(url, window.location.origin)
        // Explicit ?view= on the call wins (none do today); otherwise inject.
        if (!u.searchParams.has('view')) u.searchParams.set('view', _view)
        const newUrl = u.pathname + u.search
        return orig(typeof input === 'string' ? newUrl : { ...input, url: newUrl }, init)
      }
    } catch { /* fall through to the untouched fetch */ }
    return orig(input, init)
  }
}
