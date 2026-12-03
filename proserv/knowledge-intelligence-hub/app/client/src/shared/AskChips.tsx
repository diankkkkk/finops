/**
 * Per-module "ask the assistant" chips. Each opens a fresh conversation in the
 * dock and sends the question, which the agent answers in Genie agent mode
 * (the agent's ask_genie tool runs SQL against the warehouse and synthesizes
 * an answer, streaming its reasoning into the thinking panel).
 */
import { Sparkles } from 'lucide-react';
import { dockController } from '@/chat/dockController';

export function AskChips({ questions }: { questions: string[] }) {
  return (
    <div className="flex flex-wrap gap-2">
      {questions.map((q) => (
        <button
          key={q}
          onClick={() => dockController.newAndSend(q)}
          className="inline-flex items-center gap-1.5 rounded-full border border-border bg-card px-3 py-1.5 text-xs text-foreground/80 hover:border-foreground/30 hover:text-foreground transition-colors"
        >
          <Sparkles className="size-3 text-[var(--primary)]" />
          {q}
        </button>
      ))}
    </div>
  );
}
