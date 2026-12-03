/**
 * "Suggested next" chips under a conversation — agent-generated follow-ups
 * (plus the scripted demo-rail step when `assistantDemoRail` is on).
 */
import { ArrowRight } from 'lucide-react';

export function SuggestedNext({
  items,
  onPick,
  variant,
}: {
  items: Array<{ label: string; prompt: string; scripted: boolean }>;
  onPick: (prompt: string) => void;
  variant: 'dock' | 'full';
}) {
  if (items.length === 0) return null;
  const pad = variant === 'dock' ? 'px-3 py-2' : 'px-4 py-2.5';
  return (
    <div className="flex flex-col gap-1.5">
      <div className="text-[10px] font-semibold uppercase tracking-[0.15em] text-muted-foreground">
        Suggested next
      </div>
      {items.map((it) => (
        <button
          key={it.prompt}
          onClick={() => onPick(it.prompt)}
          className={`w-full text-left rounded-md border border-border bg-card hover:border-foreground/30 hover:shadow-sm ${pad} text-sm text-foreground transition-all flex items-center justify-between gap-2`}
        >
          <span className="truncate">{it.label}</span>
          <ArrowRight className="size-3.5 shrink-0 text-muted-foreground" />
        </button>
      ))}
    </div>
  );
}
