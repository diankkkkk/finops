"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { ArrowRight, BookOpen, Building2, Database, Search, Sparkles, X } from "lucide-react";
import type { LucideIcon } from "lucide-react";
import { loadSearchIndex, rankSearch, type SearchHit } from "@/lib/search-index";

/**
 * Mobile search — a search icon (md:hidden) in the topbar that opens a
 * full-screen overlay. Reuses the same instant in-memory index (rankSearch)
 * plus the AI Search tier (/api/search, hybrid + reranker) as the desktop
 * topbar search. md:hidden throughout, so desktop is unaffected.
 */
const KIND_ICON: Record<SearchHit["kind"], LucideIcon> = {
  company: Building2,
  product: Database,
  model: Sparkles,
  research: BookOpen,
};

function kindLabel(kind: SearchHit["kind"]): string {
  return kind.charAt(0).toUpperCase() + kind.slice(1);
}

function ResultRow({ hit, onGo }: { hit: SearchHit; onGo: (href: string) => void }) {
  const Icon = KIND_ICON[hit.kind];
  return (
    <li>
      <button
        type="button"
        onClick={() => onGo(hit.href)}
        className="w-full flex items-center gap-3 px-4 py-3 text-left active:bg-slate-50"
      >
        <div className="h-8 w-8 rounded bg-slate-100 inline-flex items-center justify-center text-slate-500 shrink-0">
          <Icon className="h-4 w-4" />
        </div>
        <div className="flex-1 min-w-0">
          <div className="text-[14px] font-medium text-slate-900 truncate">{hit.primary}</div>
          <div className="text-[11px] text-slate-500 truncate">{hit.subtitle}</div>
        </div>
        <span className="text-[9.5px] uppercase tracking-wide font-semibold text-slate-400 shrink-0">
          {kindLabel(hit.kind)}
        </span>
        <ArrowRight className="h-3.5 w-3.5 text-slate-300 shrink-0" />
      </button>
    </li>
  );
}

export function MobileSearch() {
  const router = useRouter();
  const [open, setOpen] = useState(false);
  const [q, setQ] = useState("");
  const [index, setIndex] = useState<SearchHit[] | null>(null);
  const [aiHits, setAiHits] = useState<SearchHit[]>([]);
  const [aiLoading, setAiLoading] = useState(false);
  const inputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    if (!open) return;
    if (!index) loadSearchIndex().then(setIndex).catch(() => {});
    const prev = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    const t = window.setTimeout(() => inputRef.current?.focus(), 60);
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setOpen(false);
    };
    window.addEventListener("keydown", onKey);
    return () => {
      document.body.style.overflow = prev;
      window.clearTimeout(t);
      window.removeEventListener("keydown", onKey);
    };
  }, [open, index]);

  const hits = useMemo(() => (index ? rankSearch(index, q, 12) : []), [index, q]);

  // AI Search tier — debounced, like the desktop topbar.
  useEffect(() => {
    const term = q.trim();
    if (term.length < 3) {
      setAiHits([]);
      setAiLoading(false);
      return;
    }
    let cancelled = false;
    setAiLoading(true);
    const timer = window.setTimeout(async () => {
      try {
        const res = await fetch("/api/search/", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ query: term, numResults: 8 }),
        });
        if (!res.ok) throw new Error(String(res.status));
        const data = (await res.json()) as {
          results?: { kind: SearchHit["kind"]; primary: string; subtitle: string; href: string }[];
        };
        if (cancelled) return;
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
      window.clearTimeout(timer);
    };
  }, [q, hits]);

  const go = (href: string) => {
    router.push(href);
    setOpen(false);
    setQ("");
  };

  return (
    <>
      <button
        type="button"
        onClick={() => setOpen(true)}
        aria-label="Search"
        className="md:hidden h-9 w-9 inline-flex items-center justify-center rounded-full hover:bg-white/10"
      >
        <Search className="h-5 w-5" />
      </button>

      {open && (
        <div
          className="md:hidden fixed inset-0 z-[9990] bg-white flex flex-col text-slate-900"
          style={{ paddingTop: "env(safe-area-inset-top)" }}
        >
          <div className="flex items-center gap-2 px-3 h-14 border-b border-slate-200 shrink-0">
            <Search className="h-4 w-4 text-slate-400 shrink-0" />
            <input
              ref={inputRef}
              value={q}
              onChange={(e) => setQ(e.target.value)}
              placeholder="Search companies, research, products…"
              className="flex-1 h-full text-[15px] bg-transparent placeholder:text-slate-400 focus:outline-none"
            />
            <button
              type="button"
              onClick={() => setOpen(false)}
              aria-label="Close search"
              className="h-9 w-9 inline-flex items-center justify-center rounded text-slate-500 hover:bg-slate-100"
            >
              <X className="h-5 w-5" />
            </button>
          </div>

          <div className="flex-1 overflow-y-auto">
            {!q.trim() && (
              <div className="px-4 py-4 text-[13px] text-slate-500">
                Type a ticker (e.g. AAPL), a product name, or a research title.
              </div>
            )}
            {q.trim() && hits.length === 0 && aiHits.length === 0 && !aiLoading && (
              <div className="px-4 py-4 text-[13px] text-slate-500">No matches for &ldquo;{q}&rdquo;.</div>
            )}
            {hits.length > 0 && (
              <ul className="divide-y divide-slate-100">
                {hits.map((h, i) => (
                  <ResultRow key={`${h.kind}-${h.href}-${i}`} hit={h} onGo={go} />
                ))}
              </ul>
            )}
            {q.trim().length >= 3 && (aiLoading || aiHits.length > 0) && (
              <div className="border-t border-slate-100">
                <div className="px-4 pt-3 pb-1 text-[10.5px] uppercase tracking-wide font-semibold text-slate-400 flex items-center gap-1.5">
                  <Sparkles className="h-3 w-3 text-[color:var(--brand-topbar)]" />
                  AI search
                  {aiLoading && <span className="normal-case font-normal text-slate-400">· searching…</span>}
                </div>
                {aiHits.length > 0 && (
                  <ul className="divide-y divide-slate-100">
                    {aiHits.map((h, i) => (
                      <ResultRow key={`ai-${h.kind}-${h.href}-${i}`} hit={h} onGo={go} />
                    ))}
                  </ul>
                )}
              </div>
            )}
          </div>
        </div>
      )}
    </>
  );
}
