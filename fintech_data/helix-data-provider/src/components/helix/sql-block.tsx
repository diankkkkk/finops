"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { Check, Copy, Play } from "lucide-react";

export function SqlBlock({
  sql,
  title,
  runnable = true,
}: {
  sql: string;
  title?: string;
  runnable?: boolean;
}) {
  const router = useRouter();
  const [copied, setCopied] = useState(false);

  const handleCopy = async () => {
    try {
      await navigator.clipboard.writeText(sql);
      setCopied(true);
      setTimeout(() => setCopied(false), 1500);
    } catch {
      /* ignore — older browsers without clipboard API */
    }
  };

  const handleRun = () => {
    router.push(`/workbench?sql=${encodeURIComponent(sql)}`);
  };

  return (
    <div className="border border-slate-200 rounded-md overflow-hidden bg-slate-900">
      <div className="px-4 py-2 bg-slate-800 border-b border-slate-700 flex items-center justify-between gap-3">
        <span className="text-[12.5px] font-medium text-slate-200 truncate">
          {title ?? "SQL"}
        </span>
        <div className="flex items-center gap-1 shrink-0">
          {runnable && (
            <button
              type="button"
              onClick={handleRun}
              className="inline-flex items-center gap-1 px-2 py-0.5 rounded text-[11.5px] text-white bg-[color:var(--brand-topbar)] hover:opacity-90"
              title="Open in SQL Workbench"
            >
              <Play className="h-3 w-3" />
              Open in Workbench
            </button>
          )}
          <button
            type="button"
            onClick={handleCopy}
            className="inline-flex items-center gap-1 px-2 py-0.5 rounded text-[11.5px] text-slate-300 hover:text-white hover:bg-slate-700"
          >
            {copied ? (
              <>
                <Check className="h-3 w-3" />
                Copied
              </>
            ) : (
              <>
                <Copy className="h-3 w-3" />
                Copy
              </>
            )}
          </button>
        </div>
      </div>
      <pre className="px-4 py-3 text-[12.5px] leading-relaxed overflow-x-auto text-slate-100 font-mono">
        <code dangerouslySetInnerHTML={{ __html: highlight(sql) }} />
      </pre>
    </div>
  );
}

const KEYWORDS = new Set([
  "SELECT", "FROM", "WHERE", "GROUP", "BY", "ORDER", "JOIN", "LEFT", "RIGHT", "INNER",
  "OUTER", "ON", "AS", "AND", "OR", "NOT", "IN", "IS", "NULL", "WITH", "QUALIFY",
  "LIMIT", "DESC", "ASC", "INTERVAL", "YEAR", "MONTH", "DAY", "OVER", "PARTITION",
  "ROW_NUMBER", "FIRST_VALUE", "LAST_VALUE", "FIRST", "LAST", "SUM", "AVG", "COUNT",
  "MAX", "MIN", "ROUND", "DATE_TRUNC", "CURRENT_DATE", "USING", "ARRAY_AGG",
  "CASE", "WHEN", "THEN", "ELSE", "END", "BETWEEN",
]);

function escape(s: string): string {
  return s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
}

function highlight(sql: string): string {
  const out: string[] = [];
  let i = 0;
  while (i < sql.length) {
    const ch = sql[i];

    if (ch === "-" && sql[i + 1] === "-") {
      const end = sql.indexOf("\n", i);
      const stop = end === -1 ? sql.length : end;
      out.push(`<span style="color:#94a3b8">${escape(sql.slice(i, stop))}</span>`);
      i = stop;
      continue;
    }

    if (ch === "'" || ch === '"') {
      const quote = ch;
      let j = i + 1;
      while (j < sql.length && sql[j] !== quote) {
        if (sql[j] === "\\") j++;
        j++;
      }
      j = Math.min(j + 1, sql.length);
      out.push(`<span style="color:#fbbf24">${escape(sql.slice(i, j))}</span>`);
      i = j;
      continue;
    }

    if (/[0-9]/.test(ch)) {
      let j = i;
      while (j < sql.length && /[0-9.]/.test(sql[j])) j++;
      out.push(`<span style="color:#a5f3fc">${escape(sql.slice(i, j))}</span>`);
      i = j;
      continue;
    }

    if (/[A-Za-z_]/.test(ch)) {
      let j = i;
      while (j < sql.length && /[A-Za-z0-9_]/.test(sql[j])) j++;
      const word = sql.slice(i, j);
      if (KEYWORDS.has(word.toUpperCase())) {
        out.push(`<span style="color:#93c5fd;font-weight:600">${escape(word)}</span>`);
      } else {
        out.push(escape(word));
      }
      i = j;
      continue;
    }

    out.push(escape(ch));
    i++;
  }
  return out.join("");
}
