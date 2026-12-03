/** Shared primitives. The three states (loading / empty / error) are components rather than ad-hoc
 *  JSX so that no surface can quietly skip one (NFR-02).
 */
import type { ReactNode } from "react";
import { Cacheable } from "../api";

export function Card({ title, lede, right, children }: {
  title?: string; lede?: string; right?: ReactNode; children: ReactNode;
}) {
  return (
    <section className="card">
      {(title || right) && (
        <header style={{ display: "flex", alignItems: "flex-start", gap: 12 }}>
          <div style={{ flex: 1 }}>
            {title && <h2>{title}</h2>}
            {lede && <p className="lede">{lede}</p>}
          </div>
          {right}
        </header>
      )}
      {children}
    </section>
  );
}

export function Loading({ rows = 4, label = "Querying…" }: { rows?: number; label?: string }) {
  return (
    <div aria-busy="true" aria-live="polite">
      <div className="small muted" style={{ marginBottom: 10 }}>{label}</div>
      {Array.from({ length: rows }).map((_, i) => (
        <div key={i} className="skeleton" style={{ marginBottom: 8, width: `${92 - i * 9}%` }} />
      ))}
    </div>
  );
}

export function ErrorState({ error, onRetry }: { error: string; onRetry?: () => void }) {
  return (
    <div className="state err" role="alert">
      <strong>This surface could not load.</strong>
      <div className="mono small" style={{ marginTop: 8, whiteSpace: "pre-wrap" }}>{error}</div>
      <p className="small" style={{ marginTop: 10, marginBottom: 0 }}>
        The rest of the page is unaffected — a failed call never blanks the app.
      </p>
      {onRetry && (
        <button className="ghost" style={{ marginTop: 10 }} onClick={onRetry}>Retry</button>
      )}
    </div>
  );
}

export function Empty({ what }: { what: string }) {
  return <div className="state">No {what} yet.</div>;
}

/** A cached value is always labelled as cached, with its age. Never presented as live (NFR-03). */
export function CacheBadge({ data }: { data: Cacheable | null }) {
  if (!data?.cached) return null;
  const age = data.cached_age_seconds;
  return (
    <span className="pill neutral" title="Served from the backend cache, not re-queried just now.">
      cached{age !== undefined ? ` ${age}s ago` : ""}
    </span>
  );
}

export { SqlDetails as Sql } from "./Sql";

/** Reusable note for anything modeled, allocated or estimated rather than measured (NFR-07). */
export function ScopeNote({ children }: { children: ReactNode }) {
  return (
    <p className="small muted" style={{ marginTop: 12, marginBottom: 0, fontStyle: "italic" }}>
      {children}
    </p>
  );
}
