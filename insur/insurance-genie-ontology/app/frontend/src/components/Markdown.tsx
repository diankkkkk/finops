/** Pragmatic Markdown renderer for Page bodies — no dependency, no inner scroll.
 *
 * Handles the subset the governed glossary uses: ## / ### headings, **bold**, `code`, @Mentions,
 * "- " bullets, "> " blockquotes, and pipe tables. Renders to styled React (never raw HTML). The
 * whole thing flows in normal document height so the browser page scrolls — there is no maxHeight or
 * overflow region, per the request to not scroll inside the definition.
 */
import type { ReactNode } from "react";

// Inline: **bold**, `code`, and @Mentions (business terms / assets the Page links to).
function inline(text: string, keyBase: string): ReactNode[] {
  const parts: ReactNode[] = [];
  const re = /(\*\*[^*]+\*\*|`[^`]+`|@[A-Za-z_][A-Za-z0-9_&/ ]*?(?=[.,;:)\s]|$))/g;
  let last = 0, m: RegExpExecArray | null, n = 0;
  while ((m = re.exec(text)) !== null) {
    if (m.index > last) parts.push(text.slice(last, m.index));
    const t = m[0];
    const key = `${keyBase}-${n++}`;
    if (t.startsWith("**")) parts.push(<strong key={key}>{t.slice(2, -2)}</strong>);
    else if (t.startsWith("`")) parts.push(<code key={key} className="md-code">{t.slice(1, -1)}</code>);
    else parts.push(<span key={key} className="md-mention">{t}</span>);
    last = m.index + t.length;
  }
  if (last < text.length) parts.push(text.slice(last));
  return parts;
}

export function Markdown({ text }: { text: string }) {
  const lines = (text ?? "").replace(/\r/g, "").split("\n");
  const blocks: ReactNode[] = [];
  let para: string[] = [];
  let list: string[] = [];
  let table: string[] = [];
  let k = 0;

  const flushPara = () => {
    if (para.length) { blocks.push(<p key={`p${k++}`} className="md-p">{inline(para.join(" "), `p${k}`)}</p>); para = []; }
  };
  const flushList = () => {
    if (list.length) {
      blocks.push(<ul key={`u${k++}`} className="md-ul">
        {list.map((li, i) => <li key={i}>{inline(li, `u${k}-${i}`)}</li>)}
      </ul>);
      list = [];
    }
  };
  const flushTable = () => {
    if (!table.length) return;
    const rows = table.map((r) => r.replace(/^\||\|$/g, "").split("|").map((c) => c.trim()));
    const header = rows[0];
    const body = rows.slice(1).filter((r) => !r.every((c) => /^-+$/.test(c.replace(/\s/g, "") || "-")));
    blocks.push(
      <table key={`t${k++}`} className="data md-table">
        <thead><tr>{header.map((h, i) => <th key={i}>{inline(h, `th${k}-${i}`)}</th>)}</tr></thead>
        <tbody>{body.map((r, ri) => <tr key={ri}>{r.map((c, ci) => <td key={ci}>{inline(c, `td${k}-${ri}-${ci}`)}</td>)}</tr>)}</tbody>
      </table>);
    table = [];
  };
  const flushAll = () => { flushPara(); flushList(); flushTable(); };

  for (const raw of lines) {
    const line = raw.trimEnd();
    if (/^\|.*\|/.test(line)) { flushPara(); flushList(); table.push(line); continue; }
    else if (table.length) flushTable();

    if (/^###\s+/.test(line)) { flushAll(); blocks.push(<h4 key={`h${k++}`} className="md-h4">{inline(line.replace(/^###\s+/, ""), `h${k}`)}</h4>); }
    else if (/^##\s+/.test(line)) { flushAll(); blocks.push(<h3 key={`h${k++}`} className="md-h3">{inline(line.replace(/^##\s+/, ""), `h${k}`)}</h3>); }
    else if (/^>\s?/.test(line)) { flushPara(); flushList(); blocks.push(<blockquote key={`q${k++}`} className="md-quote">{inline(line.replace(/^>\s?/, ""), `q${k}`)}</blockquote>); }
    else if (/^[-*]\s+/.test(line)) { flushPara(); list.push(line.replace(/^[-*]\s+/, "")); }
    else if (line.trim() === "") { flushPara(); flushList(); }
    else { flushList(); para.push(line); }
  }
  flushAll();
  return <div className="md">{blocks}</div>;
}
