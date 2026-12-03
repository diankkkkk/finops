/** Dependency-free YAML syntax highlighter.
 *
 * A full YAML/SQL parser would be overkill (and the metric-view YAML embeds SQL between $$ fences that
 * no YAML lexer handles cleanly). This is a line-based heuristic that colors the structural pieces —
 * comments, keys, list dashes, quoted strings, numbers/booleans — and leaves SQL expressions legible.
 * It builds React nodes (never dangerouslySetInnerHTML) so even though the content is our own, there's
 * no injection surface.
 */
import type { ReactNode } from "react";

function highlightValue(text: string, keyBase: string): ReactNode[] {
  // Split out quoted strings; color them, leave everything else plain. Handles both quote styles.
  const out: ReactNode[] = [];
  const re = /("[^"]*"|'[^']*')/g;
  let last = 0, m: RegExpExecArray | null, n = 0;
  while ((m = re.exec(text)) !== null) {
    if (m.index > last) out.push(plain(text.slice(last, m.index), `${keyBase}-p${n}`));
    out.push(<span key={`${keyBase}-s${n}`} className="y-str">{m[0]}</span>);
    last = m.index + m[0].length;
    n++;
  }
  if (last < text.length) out.push(plain(text.slice(last), `${keyBase}-pe`));
  return out;
}

// Plain run, but still tint bare numbers/booleans so scalar values stand out.
function plain(text: string, key: string): ReactNode {
  if (/^\s*(true|false|\d+(\.\d+)?)\s*$/i.test(text)) {
    return <span key={key} className="y-num">{text}</span>;
  }
  return <span key={key}>{text}</span>;
}

function line(raw: string, i: number): ReactNode {
  if (/^\s*#/.test(raw)) {
    return <div key={i}><span className="y-cm">{raw}</span></div>;
  }
  // Separate a trailing "  # comment" (approximate: a # preceded by whitespace, none-in-quotes case).
  let code = raw, trail = "";
  const cm = raw.match(/\s#(?!\{).*$/);
  if (cm && raw.indexOf('"') === -1 && raw.indexOf("'") === -1) {
    code = raw.slice(0, cm.index!);
    trail = raw.slice(cm.index!);
  }
  // `  - key: value`  or  `  key: value`
  const m = code.match(/^(\s*(?:-\s+)?)([A-Za-z0-9_.&/ ]+?)(:)(\s.*|)$/);
  const parts: ReactNode[] = [];
  if (m) {
    parts.push(m[1]);
    parts.push(<span key={`${i}k`} className="y-key">{m[2]}</span>);
    parts.push(<span key={`${i}c`} className="y-punct">:</span>);
    parts.push(...highlightValue(m[4], `${i}v`));
  } else {
    // bare list item or continuation line
    const dash = code.match(/^(\s*)(-\s+)(.*)$/);
    if (dash) {
      parts.push(dash[1]);
      parts.push(<span key={`${i}d`} className="y-punct">{dash[2]}</span>);
      parts.push(...highlightValue(dash[3], `${i}v`));
    } else {
      parts.push(...highlightValue(code, `${i}v`));
    }
  }
  if (trail) parts.push(<span key={`${i}t`} className="y-cm">{trail}</span>);
  return <div key={i}>{parts}</div>;
}

export function Yaml({ text }: { text: string }) {
  // No inner scroll: the block flows at full height and the browser page scrolls. Long lines wrap
  // (pre.yaml uses white-space: pre-wrap) so there is no horizontal scrollbar either.
  const lines = (text ?? "").replace(/\n$/, "").split("\n");
  return (
    <pre className="yaml mono">
      {lines.map((l, i) => line(l, i))}
    </pre>
  );
}
