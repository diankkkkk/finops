/**
 * Genie result card — rendered inside an assistant message from the
 * `query_data` tool output (Genie's narrative, a compact chart when the
 * result has one label + one numeric column, the table, and the SQL).
 *
 * Built from the TOOL OUTPUT persisted in the message's thinking trail, so
 * the numbers are exactly what Genie's SQL returned (never retyped by the
 * LLM) and the card re-renders when the conversation is reloaded.
 */
import { useState } from 'react';
import ReactMarkdown from 'react-markdown';
import { BarChart } from '@databricks/appkit-ui/react';
import { Code2, Database } from 'lucide-react';

export type GenieAnswer = {
  question?: string;
  space?: string;
  conversationId?: string;
  messageId?: string;
  status?: string;
  text?: string;
  description?: string;
  sql?: string;
  columns: { name: string; type: string }[];
  rows: (string | number | null)[][];
  rowCount: number;
  suggestedQuestions?: string[];
  error?: string;
};

const NUM = /INT|DOUBLE|FLOAT|DECIMAL|LONG|SHORT|BYTE/;

const fmtCell = (v: string | number | null) =>
  v == null
    ? '—'
    : typeof v === 'number'
      ? Math.abs(v) >= 1000
        ? v.toLocaleString(undefined, { maximumFractionDigits: 0 })
        : v.toLocaleString(undefined, { maximumFractionDigits: 2 })
      : v;

/** Parse a `query_data` tool output string into a GenieAnswer (null if not one). */
export function parseGenieOutput(output: string | undefined): GenieAnswer | null {
  if (!output) return null;
  try {
    let o = JSON.parse(output) as Partial<GenieAnswer> & { type?: string; text?: unknown };
    // Unwrap the Agents SDK `{type:'text', text:'<json>'}` envelope
    // (messages saved before the server started unwrapping it).
    if (o && o.type === 'text' && typeof o.text === 'string' && !Array.isArray(o.columns)) {
      o = JSON.parse(o.text);
    }
    if (!o || !Array.isArray(o.columns) || !Array.isArray(o.rows)) return null;
    return { rowCount: o.rows.length, ...o } as GenieAnswer;
  } catch {
    return null;
  }
}

export function GenieResultCard({ answer: a }: { answer: GenieAnswer }) {
  const [showSql, setShowSql] = useState(false);
  const [showTable, setShowTable] = useState(true);
  const cols = a.columns ?? [];
  const labelIdx = cols.findIndex((c) => !NUM.test(c.type));
  const numIdx = cols.findIndex((c) => NUM.test(c.type));
  const chartable = a.rows.length >= 2 && a.rows.length <= 25 && labelIdx >= 0 && numIdx >= 0;
  const chartData = chartable
    ? a.rows.map((r) => ({ label: String(r[labelIdx] ?? ''), [cols[numIdx].name]: Number(r[numIdx] ?? 0) }))
    : [];

  return (
    <div className="rounded-lg border border-border bg-card p-3 space-y-2 not-prose">
      <div className="flex items-center gap-1.5 text-[10px] font-semibold uppercase tracking-[0.14em] text-muted-foreground">
        <Database className="size-3" /> Data · Genie
        {a.question && (
          <span className="normal-case tracking-normal font-normal truncate" title={a.question}>
            — {a.question}
          </span>
        )}
      </div>

      {a.error && !a.text && <div className="text-xs text-[var(--severity-danger)]">{a.error}</div>}

      {a.text && (
        <div className="text-xs text-foreground leading-relaxed [&_strong]:font-semibold [&_ul]:list-disc [&_ul]:pl-4 [&_li]:my-0.5 [&_p]:my-1">
          <ReactMarkdown skipHtml components={{ a: ({ children }) => <span className="font-medium">{children}</span> }}>
            {a.text}
          </ReactMarkdown>
        </div>
      )}

      {chartable && (
        <div className="rounded-md border border-border bg-background/60 p-1.5">
          <BarChart
            data={chartData}
            xKey="label"
            yKey={cols[numIdx].name}
            colors={['#F26B6B']}
            height={Math.min(260, 60 + chartData.length * 24)}
            orientation="horizontal"
            showLegend={false}
          />
        </div>
      )}

      {a.rows.length > 0 && (
        <div>
          {chartable && (
            <button
              onClick={() => setShowTable((s) => !s)}
              className="text-[11px] text-muted-foreground hover:text-foreground mb-1"
            >
              {showTable ? 'Hide table' : `Show table (${a.rows.length} rows)`}
            </button>
          )}
          {showTable && (
            <div className="rounded-md border border-border overflow-hidden">
              <div className="overflow-x-auto max-h-60">
                <table className="w-full text-[11px]">
                  <thead className="sticky top-0 bg-muted">
                    <tr>
                      {cols.map((c) => (
                        <th
                          key={c.name}
                          className={`px-2 py-1 font-semibold text-muted-foreground whitespace-nowrap ${NUM.test(c.type) ? 'text-right' : 'text-left'}`}
                        >
                          {c.name.replace(/_/g, ' ')}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border">
                    {a.rows.map((r, ri) => (
                      <tr key={ri}>
                        {r.map((v, ci) => (
                          <td
                            key={ci}
                            className={`px-2 py-1 tabular-nums ${typeof v === 'number' ? 'text-right' : 'text-left'} text-foreground`}
                          >
                            {fmtCell(v)}
                          </td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              {a.rowCount > a.rows.length && (
                <div className="px-2 py-1 text-[10px] text-muted-foreground border-t border-border">
                  Showing {a.rows.length} of {a.rowCount} rows
                </div>
              )}
            </div>
          )}
        </div>
      )}

      {a.sql && (
        <div>
          <button
            onClick={() => setShowSql((s) => !s)}
            className="inline-flex items-center gap-1 text-[11px] text-muted-foreground hover:text-foreground"
          >
            <Code2 className="size-3.5" /> {showSql ? 'Hide SQL' : 'Show SQL Genie ran'}
          </button>
          {showSql && (
            <pre className="mt-1 rounded-md bg-muted p-2 text-[10px] font-mono text-foreground overflow-x-auto whitespace-pre-wrap">
              {a.sql}
            </pre>
          )}
        </div>
      )}
    </div>
  );
}
