/** Dependency-free SQL syntax highlighter — the SQL counterpart to Yaml.tsx.
 *
 * Token-based (keywords, functions, strings, backtick identifiers, numbers, comments, punctuation),
 * building React nodes rather than dangerouslySetInnerHTML. Also lightly pretty-prints: it puts the
 * major clauses (SELECT / FROM / WHERE / GROUP BY / …) on their own lines so a one-line agent query
 * reads as a formatted block. Used anywhere the app shows underlying SQL.
 */
import type { ReactNode } from "react";

const KEYWORDS = new Set([
  "SELECT", "FROM", "WHERE", "GROUP", "BY", "ORDER", "HAVING", "LIMIT", "OFFSET", "AS", "ON",
  "JOIN", "LEFT", "RIGHT", "INNER", "OUTER", "FULL", "CROSS", "LATERAL", "VIEW", "USING",
  "AND", "OR", "NOT", "NULL", "IS", "IN", "LIKE", "ILIKE", "BETWEEN", "DISTINCT", "ALL", "UNION",
  "CASE", "WHEN", "THEN", "ELSE", "END", "WITH", "ASC", "DESC", "OVER", "PARTITION", "WITHIN",
  "CAST", "INTERVAL", "TRUE", "FALSE",
]);
// Functions get their own color so MEASURE()/ROUND()/SUM() pop as "this is a computation".
const FUNCTIONS = new Set([
  "MEASURE", "SUM", "COUNT", "ROUND", "NULLIF", "COALESCE", "AVG", "MIN", "MAX", "ABS", "STACK",
  "DATE_TRUNC", "YEAR", "QUARTER", "MONTH", "UPPER", "LOWER", "CONCAT", "SPLIT", "SIZE",
]);

// Clauses that start a new line at the left margin. Anchored at ^ (no /g) so .match gives a reliable
// index-0 hit — a global regex with .match drops .index, which silently disabled all formatting.
const CLAUSE_RE = /^(SELECT|FROM|WHERE|GROUP\s+BY|ORDER\s+BY|HAVING|LIMIT|UNION\s+ALL|UNION|LEFT\s+JOIN|RIGHT\s+JOIN|INNER\s+JOIN|JOIN|LATERAL\s+VIEW|ON)\b/i;
const ANDOR_RE = /^(AND|OR)\b/i;

/** Pretty-print with indentation, respecting parenthesis depth:
 *  - major clauses start at the left margin;
 *  - items in a SELECT list (top-level commas) each get their own indented line;
 *  - top-level AND / OR under WHERE break onto indented lines.
 *  Commas and AND/OR INSIDE parentheses (function args, CASE expressions) are left alone. */
function prettyPrint(sql: string): string {
  const s = sql.replace(/\s+/g, " ").trim();

  // 1. Break major clauses onto their own lines (only at paren depth 0).
  const withClauses: string[] = [];
  let depth = 0, buf = "";
  for (let i = 0; i < s.length; i++) {
    const ch = s[i];
    if (ch === "(") depth++;
    if (ch === ")") depth = Math.max(0, depth - 1);
    // Only treat a clause keyword as a break when it sits on a word boundary (prev char is space or
    // start), so "ON" inside a column name or "a.from_date" never trips it.
    if (depth === 0 && (i === 0 || /\s/.test(s[i - 1]))) {
      const m = s.slice(i).match(CLAUSE_RE);
      if (m) {
        if (buf.trim()) { withClauses.push(buf.trim()); buf = ""; }
        withClauses.push("\u0000" + m[0]);   // marker: clause keyword
        i += m[0].length - 1;
        continue;
      }
    }
    buf += ch;
  }
  if (buf.trim()) withClauses.push(buf.trim());

  // 2. Re-join into clause lines, then indent SELECT columns and WHERE conditions.
  const out: string[] = [];
  let current = "";
  const emit = (clauseKw: string, body: string) => {
    const kw = clauseKw.toUpperCase();
    body = body.trim();
    if (kw === "SELECT" && body) {
      out.push("SELECT");
      splitTopLevel(body, ",").forEach((c, i, arr) =>
        out.push("  " + c.trim() + (i < arr.length - 1 ? "," : "")));
    } else if (kw === "WHERE" && body) {
      // split on top-level AND/OR, keep the operator at the start of the continuation line
      const parts = splitTopLevel(body, ANDOR_RE, true);
      out.push("WHERE " + parts[0].trim());
      for (let i = 1; i < parts.length; i += 2) {
        out.push("  " + parts[i].toUpperCase() + " " + (parts[i + 1] ?? "").trim());
      }
    } else {
      out.push(body ? `${clauseKw} ${body}` : clauseKw);
    }
  };

  for (let i = 0; i < withClauses.length; i++) {
    const seg = withClauses[i];
    if (seg.startsWith("\u0000")) {
      if (current) { out.push(current); current = ""; }
      const kw = seg.slice(1);
      const body = (withClauses[i + 1] && !withClauses[i + 1].startsWith("\u0000")) ? withClauses[++i] : "";
      emit(kw, body);
    } else {
      out.push(seg);
    }
  }
  if (current) out.push(current);
  return out.join("\n").trim();
}

/** Split `s` on `sep` only at parenthesis depth 0. If `keepSep`, the separators are returned too. */
function splitTopLevel(s: string, sep: string | RegExp, keepSep = false): string[] {
  const parts: string[] = [];
  let depth = 0, buf = "";
  const isStr = typeof sep === "string";
  for (let i = 0; i < s.length; i++) {
    const ch = s[i];
    if (ch === "(") depth++;
    else if (ch === ")") depth = Math.max(0, depth - 1);
    if (depth === 0) {
      if (isStr && ch === sep) { parts.push(buf); buf = ""; continue; }
      if (!isStr && (i === 0 || /\s/.test(s[i - 1]))) {
        const m = s.slice(i).match(sep as RegExp);   // sep is ^-anchored, so a hit is at index 0
        if (m) {
          parts.push(buf); if (keepSep) parts.push(m[0]);
          buf = ""; i += m[0].length - 1; continue;
        }
      }
    }
    buf += ch;
  }
  parts.push(buf);
  return parts;
}

const TOKEN = /(--[^\n]*|\/\*[\s\S]*?\*\/)|('(?:[^']|'')*')|(`[^`]*`)|(\b\d+(?:\.\d+)?\b)|([A-Za-z_][A-Za-z0-9_.]*)|(\s+)|([^\sA-Za-z0-9_])/g;

function tokenizeLine(line: string, keyBase: string): ReactNode[] {
  const out: ReactNode[] = [];
  let m: RegExpExecArray | null;
  let n = 0;
  TOKEN.lastIndex = 0;
  while ((m = TOKEN.exec(line)) !== null) {
    const [full, comment, str, tick, numlit, word, ws, punct] = m;
    const key = `${keyBase}-${n++}`;
    if (comment) out.push(<span key={key} className="s-cm">{full}</span>);
    else if (str) out.push(<span key={key} className="s-str">{full}</span>);
    else if (tick) out.push(<span key={key} className="s-id">{full}</span>);
    else if (numlit) out.push(<span key={key} className="s-num">{full}</span>);
    else if (word) {
      const up = word.toUpperCase();
      // peek: a word immediately followed by "(" is a function call
      const after = line.slice(m.index + full.length);
      if (KEYWORDS.has(up)) out.push(<span key={key} className="s-kw">{full}</span>);
      else if (FUNCTIONS.has(up) || /^\s*\(/.test(after)) out.push(<span key={key} className="s-fn">{full}</span>);
      else out.push(<span key={key}>{full}</span>);
    }
    else if (ws) out.push(ws);
    else if (punct) out.push(<span key={key} className="s-punct">{full}</span>);
  }
  return out;
}

export function SqlCode({ sql }: { sql: string }) {
  const lines = prettyPrint(sql).split("\n");
  return (
    <pre className="sqlhl mono">
      {lines.map((l, i) => <div key={i}>{tokenizeLine(l, String(i))}</div>)}
    </pre>
  );
}

/** Collapsible wrapper, used where SQL is supplementary ("show me the query"). */
export function SqlDetails({ sql, label = "SQL executed" }: { sql?: string | null; label?: string }) {
  if (!sql) return null;
  return (
    <details style={{ marginTop: 12 }}>
      <summary className="small muted" style={{ cursor: "pointer", fontWeight: 600 }}>{label}</summary>
      <div style={{ marginTop: 8 }}><SqlCode sql={sql} /></div>
    </details>
  );
}
