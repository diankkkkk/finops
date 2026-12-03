// AgentRun (Master Plan 3.0 · V0) — every "the agent is producing output" moment.
// Shows a ~1.2–1.8s "thinking" animation (agent step labels) even on a cache hit,
// then renders STRUCTURED output (headline + metric chips + sections + citations +
// a provenance badge) — never a raw text blob. Cache-first via /api/agent.
import { useCallback, useEffect, useState } from 'react';
import { Button, Badge, cn } from '@databricks/appkit-ui/react';
import { Sparkles, Loader2, CheckCircle2, RotateCcw, Quote, Database, ChevronUp, ChevronDown, ShieldCheck, FileText, Table2 } from 'lucide-react';
import { runAgent, type AgentOutput } from '../lib/agent';

type Phase = 'idle' | 'thinking' | 'done' | 'error';
const DEFAULT_STEPS = ['Routing to agent', 'Gathering evidence', 'Reasoning over the data', 'Formatting output'];
const STEP_MS = 360;

const SOURCE_LABEL: Record<string, string> = {
  cached: 'MAS · cached',
  mas: 'MAS · live',
  ka: 'Knowledge Assistant',
  genie: 'Genie',
  fallback: 'unavailable',
};
const ACCENT: Record<string, string> = {
  good: 'text-emerald-600 dark:text-emerald-400',
  bad: 'text-rose-600 dark:text-rose-400',
  warn: 'text-amber-600 dark:text-amber-400',
  muted: 'text-muted-foreground',
};

export function useAgentRun({
  task,
  cacheKey,
  prompt,
  steps,
  resolve,
}: {
  task: string;
  cacheKey: string;
  prompt?: string;
  steps?: string[];
  /** When provided, the output is produced locally from page data instead of
   *  fetching /api/agent — used for issuer-specific, data-driven justifications
   *  that are genuinely computed "on the data" already loaded into the page. */
  resolve?: () => AgentOutput | Promise<AgentOutput>;
}) {
  const [phase, setPhase] = useState<Phase>('idle');
  const [stepIdx, setStepIdx] = useState(0);
  const [output, setOutput] = useState<AgentOutput | null>(null);
  const stepList = steps ?? DEFAULT_STEPS;

  const run = useCallback(async () => {
    setPhase('thinking');
    setStepIdx(0);
    setOutput(null);
    const timers = stepList.map((_, i) => setTimeout(() => setStepIdx(i), i * STEP_MS));
    const minDelay = new Promise((r) => setTimeout(r, stepList.length * STEP_MS));
    try {
      const producer = resolve ? Promise.resolve(resolve()) : runAgent(task, cacheKey, prompt);
      const [out] = await Promise.all([producer, minDelay]);
      setOutput(out);
      setPhase('done');
    } catch {
      setPhase('error');
    } finally {
      timers.forEach(clearTimeout);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [task, cacheKey, prompt, resolve]);

  return { phase, stepIdx, output, run, stepList };
}

export function AgentRun({
  task,
  cacheKey,
  prompt,
  label = 'Run agent',
  steps,
  className,
  resolve,
  collapsible = false,
  onDone,
}: {
  task: string;
  cacheKey: string;
  prompt?: string;
  label?: string;
  steps?: string[];
  className?: string;
  resolve?: () => AgentOutput | Promise<AgentOutput>;
  /** When true, the generated output can be tucked back up to a one-line summary. */
  collapsible?: boolean;
  /** Fired once the agent finishes producing output — lets the caller reveal
   *  follow-on actions (e.g. Draft Comms) only after the justification lands. */
  onDone?: () => void;
}) {
  const { phase, stepIdx, output, run, stepList } = useAgentRun({ task, cacheKey, prompt, steps, resolve });

  useEffect(() => {
    if (phase === 'done') onDone?.();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [phase]);

  return (
    <div className={className}>
      {phase === 'idle' && (
        <Button onClick={() => void run()} variant="outline" size="sm">
          <Sparkles className="mr-1.5 h-4 w-4" /> {label}
        </Button>
      )}

      {phase === 'thinking' && (
        <div className="rounded-lg border border-border bg-muted/30 p-3">
          <p className="flex items-center gap-2 text-xs font-medium text-muted-foreground">
            <Loader2 className="h-3.5 w-3.5 animate-spin text-primary" /> Agent working…
          </p>
          <ul className="mt-2 space-y-1">
            {stepList.map((s, i) => (
              <li key={s} className={cn('flex items-center gap-2 text-xs transition-colors', i <= stepIdx ? 'text-foreground' : 'text-muted-foreground/50')}>
                {i < stepIdx ? (
                  <CheckCircle2 className="h-3.5 w-3.5 text-emerald-500" />
                ) : i === stepIdx ? (
                  <Loader2 className="h-3.5 w-3.5 animate-spin text-primary" />
                ) : (
                  <span className="h-3.5 w-3.5 rounded-full border border-current opacity-40" />
                )}
                {s}
              </li>
            ))}
          </ul>
        </div>
      )}

      {phase === 'done' && output && <AgentOutputView output={output} onRerun={() => void run()} collapsible={collapsible} />}

      {phase === 'error' && (
        <div className="rounded-lg border border-border bg-muted/30 p-3 text-sm text-muted-foreground">
          Agent unavailable.{' '}
          <button className="text-primary underline" onClick={() => void run()}>Retry</button>
        </div>
      )}
    </div>
  );
}

function AgentOutputView({ output, onRerun, collapsible = false }: { output: AgentOutput; onRerun: () => void; collapsible?: boolean }) {
  const [open, setOpen] = useState(true);
  return (
    <div className="space-y-2.5 rounded-lg border border-primary/20 bg-primary/[0.03] p-3">
      <div className="flex items-start justify-between gap-3">
        <p className="flex items-center gap-2 text-xs font-medium uppercase tracking-wider text-muted-foreground">
          <Sparkles className="h-3.5 w-3.5 text-primary" /> Agent output
        </p>
        <div className="flex items-center gap-2">
          <Badge variant="outline" className="gap-1 text-[10px]">
            <Database className="h-3 w-3" /> {SOURCE_LABEL[output.source] ?? output.source}
          </Badge>
          <button onClick={onRerun} aria-label="Re-run" className="text-muted-foreground hover:text-foreground">
            <RotateCcw className="h-3.5 w-3.5" />
          </button>
          {collapsible && (
            <button
              onClick={() => setOpen((o) => !o)}
              aria-label={open ? 'Collapse analysis' : 'Expand analysis'}
              className="text-muted-foreground hover:text-foreground"
            >
              {open ? <ChevronUp className="h-4 w-4" /> : <ChevronDown className="h-4 w-4" />}
            </button>
          )}
        </div>
      </div>

      {output.headline && <p className="text-sm font-semibold text-foreground">{output.headline}</p>}

      {collapsible && !open ? null : (<>

      {output.metrics && output.metrics.length > 0 && (
        <div className="flex flex-wrap gap-x-4 gap-y-2">
          {output.metrics.map((m) => (
            <div key={m.label}>
              <p className="text-[11px] text-muted-foreground">{m.label}</p>
              <p className={cn('text-sm font-semibold tabular-nums', m.accent ? ACCENT[m.accent] : 'text-foreground')}>
                {m.value}
                {m.delta && <span className="ml-1 text-xs font-normal text-muted-foreground">{m.delta}</span>}
              </p>
            </div>
          ))}
        </div>
      )}

      {output.sections?.map((s, i) => (
        <div key={i}>
          {s.title && <p className="text-xs font-medium uppercase tracking-wider text-muted-foreground">{s.title}</p>}
          {s.body && <p className="mt-0.5 text-sm leading-relaxed text-foreground">{s.body}</p>}
          {s.bullets && (
            <ul className="mt-1 space-y-1">
              {s.bullets.map((b, j) => (
                <li key={j} className="flex gap-2 text-sm text-foreground">
                  <span className="mt-2 h-1.5 w-1.5 shrink-0 rounded-full bg-primary/60" />
                  <span>{b}</span>
                </li>
              ))}
            </ul>
          )}
        </div>
      ))}

      {output.citations && output.citations.length > 0 && (
        <div className="space-y-1.5">
          {output.citations.map((c, i) => (
            <div key={i} className="rounded-md border-l-2 border-l-amber-400 bg-muted/40 p-2">
              <p className="flex items-center gap-1.5 text-[11px] font-medium text-foreground">
                <Quote className="h-3 w-3 text-amber-500" /> {c.doc}{c.page != null ? ` · p.${c.page}` : ''}
              </p>
              <p className="mt-0.5 text-xs italic text-muted-foreground">{c.snippet}</p>
            </div>
          ))}
        </div>
      )}

      {output.grounding && <GroundingPanel grounding={output.grounding} />}
      </>)}
    </div>
  );
}

// Expandable "what fed this answer" panel (Master Plan 4.0 · F1). The crux of the
// pitch made visible: every agent output is grounded in the desk's OWN governed
// tables + injected context, not generic LLM knowledge.
function GroundingPanel({ grounding }: { grounding: NonNullable<AgentOutput['grounding']> }) {
  const [open, setOpen] = useState(false);
  const tables = grounding.tables ?? [];
  const docs = grounding.contextDocs ?? [];
  if (tables.length === 0 && docs.length === 0) return null;
  return (
    <div className="rounded-md border border-border bg-background/60">
      <button
        onClick={() => setOpen((o) => !o)}
        className="flex w-full items-center justify-between gap-2 px-2.5 py-1.5 text-left"
      >
        <span className="inline-flex items-center gap-1.5 text-[11px] font-medium text-emerald-600 dark:text-emerald-400">
          <ShieldCheck className="h-3.5 w-3.5" /> Grounded in your data &amp; context
        </span>
        <span className="inline-flex items-center gap-2 text-[10px] text-muted-foreground">
          {tables.length > 0 && `${tables.length} table${tables.length === 1 ? '' : 's'}`}
          {docs.length > 0 && ` · ${docs.length} context doc${docs.length === 1 ? '' : 's'}`}
          {open ? <ChevronUp className="h-3.5 w-3.5" /> : <ChevronDown className="h-3.5 w-3.5" />}
        </span>
      </button>
      {open && (
        <div className="space-y-2 border-t border-border px-2.5 py-2">
          {tables.length > 0 && (
            <div>
              <p className="flex items-center gap-1.5 text-[10px] font-medium uppercase tracking-wide text-muted-foreground">
                <Table2 className="h-3 w-3" /> Governed tables
              </p>
              <div className="mt-1 flex flex-wrap gap-1">
                {tables.map((t) => (
                  <code key={t} className="rounded bg-muted px-1.5 py-0.5 font-mono text-[10px] text-muted-foreground">
                    {t}
                  </code>
                ))}
              </div>
            </div>
          )}
          {docs.length > 0 && (
            <div>
              <p className="flex items-center gap-1.5 text-[10px] font-medium uppercase tracking-wide text-muted-foreground">
                <FileText className="h-3 w-3" /> Your context
              </p>
              <div className="mt-1 flex flex-wrap gap-1">
                {docs.map((d) => (
                  <span key={d} className="rounded bg-muted px-1.5 py-0.5 text-[10px] text-muted-foreground">
                    {d}
                  </span>
                ))}
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
