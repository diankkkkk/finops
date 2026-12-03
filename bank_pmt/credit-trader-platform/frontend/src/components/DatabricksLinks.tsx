import { useEffect, useState } from "react";
import { api, DatabricksLink } from "../api";

/**
 * "Open in Databricks" affordance — deep-links from the app into the
 * underlying Databricks assets (model-serving endpoint, Lakebase instance).
 * Links are resolved at runtime from the workspace host, so they repoint
 * wherever the demo is deployed. Renders nothing if no links resolve.
 */
export function DatabricksLinks() {
  const [links, setLinks] = useState<DatabricksLink[]>([]);

  useEffect(() => {
    let cancelled = false;
    api
      .databricksLinks()
      .then((r) => {
        if (!cancelled) setLinks(r.links);
      })
      .catch(() => {
        if (!cancelled) setLinks([]);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  if (links.length === 0) return null;

  return (
    <details className="relative">
      <summary className="list-none [&::-webkit-details-marker]:hidden cursor-pointer inline-flex items-center gap-1.5 rounded-full border border-terminal-border bg-terminal-card/60 px-3 py-1.5 text-xs font-semibold text-gray-300 hover:text-white transition-colors">
        <span>Open in Databricks</span>
        <svg
          className="w-3 h-3 opacity-70"
          viewBox="0 0 20 20"
          fill="currentColor"
          aria-hidden="true"
        >
          <path
            fillRule="evenodd"
            d="M5.23 7.21a.75.75 0 011.06.02L10 11.17l3.71-3.94a.75.75 0 111.08 1.04l-4.25 4.5a.75.75 0 01-1.08 0l-4.25-4.5a.75.75 0 01.02-1.06z"
            clipRule="evenodd"
          />
        </svg>
      </summary>

      <div className="absolute right-0 mt-2 w-72 rounded-lg border border-terminal-border bg-terminal-card shadow-xl z-40 p-1">
        <div className="px-3 py-1.5 text-[10px] uppercase tracking-widest text-gray-500">
          Underlying assets
        </div>
        {links.map((l) => (
          <a
            key={l.url}
            href={l.url}
            target="_blank"
            rel="noopener noreferrer"
            className="flex items-center justify-between gap-2 rounded-md px-3 py-2 hover:bg-white/5 transition-colors"
          >
            <span className="min-w-0">
              <span className="block text-xs font-medium text-gray-100">
                {l.label}
              </span>
              <span className="block text-[10px] text-gray-500 font-mono truncate">
                {l.detail}
              </span>
            </span>
            <svg
              className="w-3.5 h-3.5 shrink-0 text-gray-500"
              viewBox="0 0 20 20"
              fill="none"
              stroke="currentColor"
              strokeWidth="1.6"
              aria-hidden="true"
            >
              <path
                strokeLinecap="round"
                strokeLinejoin="round"
                d="M7 4h9v9M16 4L8 12M6 7v7a1 1 0 001 1h7"
              />
            </svg>
          </a>
        ))}
      </div>
    </details>
  );
}
