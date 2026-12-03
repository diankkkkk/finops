/**
 * Markdown overrides for agent replies.
 *
 * The agent puts drafts (escalation, customer briefing) in fenced blocks so
 * they stand apart from its commentary. Rendered as plain <pre>, a fence is a
 * monospace box with no wrapping — unreadable in the dock. Here a fence is
 * rendered as a document card: wrapped prose (inner markdown rendered), a
 * title from the fence label (```escalation / ```briefing), and Copy.
 * Real code fences (sql, python, json…) stay monospace but wrap too.
 */
import { isValidElement, useState, type ReactNode } from 'react';
import ReactMarkdown, { type Components } from 'react-markdown';
import remarkGfm from 'remark-gfm';
import { Check, Copy, FileText, Megaphone } from 'lucide-react';

const CODE_LANGS = new Set([
  'sql', 'python', 'py', 'json', 'js', 'ts', 'tsx', 'javascript', 'typescript',
  'bash', 'sh', 'shell', 'yaml', 'yml', 'csv',
]);

const DRAFT_TITLES: Record<string, string> = {
  escalation: 'Escalation draft',
  briefing: 'Customer briefing draft',
  customer_briefing: 'Customer briefing draft',
  email: 'Email draft',
};

function textOf(node: ReactNode): string {
  if (node == null || typeof node === 'boolean') return '';
  if (typeof node === 'string' || typeof node === 'number') return String(node);
  if (Array.isArray(node)) return node.map(textOf).join('');
  if (isValidElement<{ children?: ReactNode }>(node)) return textOf(node.props.children);
  return '';
}

function DraftCard({ lang, text }: { lang: string; text: string }) {
  const [copied, setCopied] = useState(false);
  const title = DRAFT_TITLES[lang] ?? 'Draft';
  const Icon = lang === 'escalation' ? Megaphone : FileText;
  return (
    <div className="not-prose my-3 rounded-xl border border-border bg-background shadow-sm overflow-hidden">
      <div className="flex items-center justify-between gap-2 px-3 py-2 border-b border-border bg-muted/50">
        <span className="inline-flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-[0.12em] text-muted-foreground">
          <Icon className="size-3.5" /> {title}
        </span>
        <button
          onClick={() => {
            void navigator.clipboard?.writeText(text).then(() => {
              setCopied(true);
              window.setTimeout(() => setCopied(false), 1500);
            });
          }}
          className="inline-flex items-center gap-1 text-xs text-muted-foreground hover:text-foreground"
        >
          {copied ? <><Check className="size-3.5" /> Copied</> : <><Copy className="size-3.5" /> Copy</>}
        </button>
      </div>
      <div className="px-4 py-3 text-sm leading-relaxed text-foreground break-words [&_p]:my-2 [&_p:first-child]:mt-0 [&_p:last-child]:mb-0 [&_ul]:list-disc [&_ul]:pl-5 [&_ol]:list-decimal [&_ol]:pl-5 [&_li]:my-0.5 [&_strong]:font-semibold">
        <ReactMarkdown remarkPlugins={[remarkGfm]} skipHtml>
          {text}
        </ReactMarkdown>
      </div>
    </div>
  );
}

export const markdownComponents: Components = {
  pre({ children }) {
    const child = Array.isArray(children) ? children[0] : children;
    const className = isValidElement<{ className?: string }>(child) ? child.props.className ?? '' : '';
    const lang = (/language-([\w-]+)/.exec(className)?.[1] ?? '').toLowerCase();
    const text = textOf(children).replace(/\n$/, '');
    if (CODE_LANGS.has(lang)) {
      return (
        <pre className="not-prose my-3 rounded-lg border border-border bg-muted/50 p-3 text-xs font-mono whitespace-pre-wrap break-words">
          {text}
        </pre>
      );
    }
    return <DraftCard lang={lang} text={text} />;
  },
};
