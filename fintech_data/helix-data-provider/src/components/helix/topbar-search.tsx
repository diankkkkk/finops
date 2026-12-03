"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { ArrowRight, BookOpen, Building2, Database, Search, Sparkles } from "lucide-react";
import type { LucideIcon } from "lucide-react";
import { loadSearchIndex, rankSearch, type SearchHit } from "@/lib/search-index";
import { WhyDatabricks } from "@/components/helix/why-databricks";

/**
 * Universal-search input in the topbar. Loads the search index on first
 * focus, ranks hits client-side (~110 items), routes on click / Enter.
 * Keyboard nav: ↑ / ↓ to move, Enter to open, Esc to close.
 */
export function TopbarSearch() {
  const router = useRouter();
  const [open, setOpen] = useState(false);
  const [q, setQ] = useState("");
  const [index, setIndex] = useState<SearchHit[] | null>(null);
  const [loading, setLoading] = useState(false);
  const [selected, setSelected] = useState(0);
  const [aiHits, setAiHits] = useState<SearchHit[]>([]);
  const [aiLoading, setAiLoading] = useState(false);
  const inputRef = useRef<HTMLInputElement>(null);
  const wrapRef = useRef<HTMLDivElement>(null);

  // Lazy-load the index on first focus.
  const ensureLoaded = async () => {
    if (index || loading) return;
    setLoading(true);
    try {
      const idx = await loadSearchIndex();
      setIndex(idx);
    } finally {
      setLoading(false);
    }
  };

  const hits = useMemo(() => (index ? rankSearch(index, q, 10) : []), [index, q]);

  // Reset selection when results change.
  useEffect(() => {
    setSelected(0);
  }, [q]);

  // AI search (Databricks AI Search — hybrid + reranker over search_corpus_idx).
  // The instant in-memory matches above cover exact names per keystroke; this
  // debounced call adds semantic matches the keyword index can't find. Gated on
  // length>=3 + 500ms idle because the reranker adds ~1.5s — not per keystroke.
  useEffect(() => {
    const term = q.trim();
    if (term.length < 3) {
      setAiHits([]);
      setAiLoading(false);
      return;
    }
    let cancelled = false;
    setAiLoading(true);
    const timer = setTimeout(async () => {
      try {
        const res = await fetch("/api/search/", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ query: term, numResults: 6 }),
        });
        if (!res.ok) throw new Error(String(res.status));
        const data = (await res.json()) as {
          results?: { kind: SearchHit["kind"]; primary: string; subtitle: string; href: string }[];
        };
        if (cancelled) return;
        // Drop anything the instant index already surfaced (dedup by href).
        const seen = new Set(hits.map((h) => h.href));
        setAiHits(
          (data.results ?? [])
            .filter((r) => r.href && !seen.has(r.href))
            .map((r) => ({ kind: r.kind, primary: r.primary, aliases: [], subtitle: r.subtitle, href: r.href })),
        );
      } catch {
        if (!cancelled) setAiHits([]);
      } finally {
        if (!cancelled) setAiLoading(false);
      }
    }, 500);
    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, [q, hits]);

  // Click-outside to close.
  useEffect(() => {
    if (!open) return;
    const onDown = (e: MouseEvent) => {
      if (wrapRef.current && !wrapRef.current.contains(e.target as Node)) setOpen(false);
    };
    window.addEventListener("mousedown", onDown);
    return () => window.removeEventListener("mousedown", onDown);
  }, [open]);

  const onKeyDown = (e: React.KeyboardEvent<HTMLInputElement>) => {
    if (e.key === "Escape") {
      setOpen(false);
      inputRef.current?.blur();
      return;
    }
    if (hits.length === 0) return;
    if (e.key === "ArrowDown") {
      e.preventDefault();
      setSelected((s) => Math.min(s + 1, hits.length - 1));
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      setSelected((s) => Math.max(s - 1, 0));
    } else if (e.key === "Enter") {
      e.preventDefault();
      const hit = hits[selected];
      if (hit) {
        router.push(hit.href);
        setOpen(false);
        setQ("");
        inputRef.current?.blur();
      }
    }
  };

  const onClickHit = (hit: SearchHit) => {
    router.push(hit.href);
    setOpen(false);
    setQ("");
    inputRef.current?.blur();
  };

  return (
    <div ref={wrapRef} className="relative w-[min(640px,40vw)] min-w-[320px]">
      <div className="relative flex items-center bg-white rounded-full h-9 shadow-sm ring-1 ring-white/20 focus-within:ring-2 focus-within:ring-white transition">
        <Search className="absolute left-3.5 top-1/2 -translate-y-1/2 h-4 w-4 text-slate-500 pointer-events-none" />
        <input
          ref={inputRef}
          type="text"
          value={q}
          onChange={(e) => {
            setQ(e.target.value);
            if (!open) setOpen(true);
          }}
          onFocus={() => {
            setOpen(true);
            ensureLoaded();
          }}
          onKeyDown={onKeyDown}
          placeholder="Search companies, research, products, models…"
          className="flex-1 min-w-0 pl-10 pr-2 h-full text-sm bg-transparent text-slate-800 placeholder:text-slate-400 focus:outline-none rounded-full"
        />
        {/* AI Search is powered by Databricks AI Search (hybrid + reranker).
            Rendered as a normal flex child — NOT an absolute/translate wrapper —
            so no `transform` ancestor traps the modal's `position: fixed`. */}
        <div className="pr-2 shrink-0">
          <WhyDatabricks sectionId="search" variant="compact" />
        </div>
      </div>

      {open && (
        <div className="absolute top-full left-0 right-0 mt-2 bg-white border border-slate-200 rounded-md shadow-lg z-30 overflow-hidden text-slate-900">
          {loading && (
            <div className="px-3 py-3 text-[12px] text-slate-500 inline-flex items-center gap-1.5">
              <Sparkles className="h-3.5 w-3.5 text-[color:var(--brand-topbar)] animate-pulse" />
              Loading index…
            </div>
          )}

          {!loading && !q.trim() && (
            <div className="px-3 py-3 text-[12px] text-slate-500">
              Type a ticker (e.g., <span className="font-mono">AAPL</span>), a product name, or a research title.
            </div>
          )}

          {!loading && q.trim() && hits.length === 0 && aiHits.length === 0 && !aiLoading && (
            <div className="px-3 py-3 text-[12px] text-slate-500">No matches for &ldquo;{q}&rdquo;.</div>
          )}

          {!loading && hits.length > 0 && (
            <ul role="listbox" className="max-h-[70vh] overflow-y-auto">
              {hits.map((hit, i) => (
                <li key={`${hit.kind}-${hit.primary}-${i}`}>
                  <button
                    type="button"
                    role="option"
                    aria-selected={i === selected}
                    onMouseEnter={() => setSelected(i)}
                    onClick={() => onClickHit(hit)}
                    className={`w-full flex items-center gap-3 px-3 py-2 text-left ${
                      i === selected ? "bg-blue-50" : "hover:bg-slate-50"
                    }`}
                  >
                    <HitIcon kind={hit.kind} />
                    <div className="flex-1 min-w-0">
                      <div className="text-[12.5px] font-medium text-slate-900 truncate">{hit.primary}</div>
                      <div className="text-[10.5px] text-slate-500 truncate">{hit.subtitle}</div>
                    </div>
                    <span className="text-[9.5px] uppercase tracking-wide font-semibold text-slate-500 shrink-0">
                      {kindLabel(hit.kind)}
                    </span>
                    <ArrowRight className="h-3 w-3 text-slate-400 shrink-0" />
                  </button>
                </li>
              ))}
            </ul>
          )}

          {/* AI search tier — Databricks AI Search (hybrid + reranker). Adds
              semantic matches the instant keyword index can't find. */}
          {q.trim().length >= 3 && (aiLoading || aiHits.length > 0) && (
            <div className="border-t border-slate-100">
              <div className="px-3 pt-2 pb-1 text-[10px] uppercase tracking-wide font-semibold text-slate-400 flex items-center gap-1.5">
                <Sparkles className="h-3 w-3 text-[color:var(--brand-topbar)]" />
                AI search
                {aiLoading && <span className="normal-case font-normal text-slate-400">· searching…</span>}
              </div>
              {aiHits.length > 0 && (
                <ul>
                  {aiHits.map((hit, i) => (
                    <li key={`ai-${hit.kind}-${hit.href}-${i}`}>
                      <button
                        type="button"
                        onClick={() => onClickHit(hit)}
                        className="w-full flex items-center gap-3 px-3 py-2 text-left hover:bg-slate-50"
                      >
                        <HitIcon kind={hit.kind} />
                        <div className="flex-1 min-w-0">
                          <div className="text-[12.5px] font-medium text-slate-900 truncate">{hit.primary}</div>
                          <div className="text-[10.5px] text-slate-500 truncate">{hit.subtitle}</div>
                        </div>
                        <span className="text-[9.5px] uppercase tracking-wide font-semibold text-slate-500 shrink-0">
                          {kindLabel(hit.kind)}
                        </span>
                        <ArrowRight className="h-3 w-3 text-slate-400 shrink-0" />
                      </button>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          )}

          <div className="border-t border-slate-100 px-3 py-1.5 text-[10px] text-slate-500 flex items-center gap-3">
            <span><span className="font-mono">↑↓</span> navigate</span>
            <span><span className="font-mono">Enter</span> open</span>
            <span><span className="font-mono">Esc</span> close</span>
          </div>
        </div>
      )}
    </div>
  );
}

const KIND_ICON: Record<SearchHit["kind"], { icon: LucideIcon; color: string }> = {
  company:  { icon: Building2, color: "#334155" },
  product:  { icon: Database,  color: "#334155" },
  model:    { icon: Sparkles,  color: "#334155" },
  research: { icon: BookOpen,  color: "#334155" },
};

function HitIcon({ kind }: { kind: SearchHit["kind"] }) {
  const { icon: Icon, color } = KIND_ICON[kind];
  return (
    <div
      className="h-7 w-7 rounded inline-flex items-center justify-center text-white shrink-0"
      style={{ background: color }}
    >
      <Icon className="h-3.5 w-3.5" />
    </div>
  );
}

function kindLabel(kind: SearchHit["kind"]): string {
  switch (kind) {
    case "company":
      return "Company";
    case "product":
      return "Product";
    case "model":
      return "Model";
    case "research":
      return "Research";
  }
}
