// Deployment-resolved links + names from the backend (/data/links): the pipeline URL and
// the tables this deployment's Genie space covers. Both vary per workspace, so they are
// resolved at runtime, never hardcoded. Fetched once per page load and shared.
let pending = null
export function getLinks() {
  if (!pending) {
    pending = fetch('/data/links')
      .then(r => (r.ok ? r.json() : {}))
      .catch(() => ({}))
  }
  return pending
}
