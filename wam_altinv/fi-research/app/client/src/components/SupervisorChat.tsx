import { useEffect, useRef } from 'react';
import {
  Card,
  CardContent,
  CardHeader,
  CardTitle,
  Button,
  Input,
  cn,
} from '@databricks/appkit-ui/react';
import { Bot, Send, Loader2, Sparkles } from 'lucide-react';
import { useMasChat } from '../lib/masChat';

export function SupervisorChat({ prompts = [] }: { prompts?: string[] }) {
  const { messages, send, isStreaming, trace } = useMasChat();
  const inputRef = useRef<HTMLInputElement>(null);
  const scrollRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    scrollRef.current?.scrollTo({ top: scrollRef.current.scrollHeight, behavior: 'smooth' });
  }, [messages, trace]);

  function submit() {
    const v = inputRef.current?.value ?? '';
    if (v.trim()) {
      send(v);
      if (inputRef.current) inputRef.current.value = '';
    }
  }

  return (
    <Card className="flex flex-col">
      <CardHeader className="pb-3">
        <CardTitle className="flex items-center gap-2 text-base">
          <Bot className="h-4 w-4 text-primary" /> Ask the supervisor agent
        </CardTitle>
        <p className="text-xs text-muted-foreground">
          Live multi-agent supervisor — Genie SQL + Knowledge Assistant over the filings
        </p>
      </CardHeader>
      <CardContent className="flex flex-1 flex-col">
        <div ref={scrollRef} className="flex-1 space-y-3 overflow-y-auto" style={{ maxHeight: 360, minHeight: 200 }}>
          {messages.length === 0 && (
            <div className="space-y-2">
              <p className="text-xs text-muted-foreground">Try a question:</p>
              <div className="flex flex-wrap gap-2">
                {prompts.map((p) => (
                  <button
                    key={p}
                    onClick={() => send(p)}
                    disabled={isStreaming}
                    className="rounded-full border border-border px-3 py-1 text-xs text-foreground transition-colors hover:border-primary/40 hover:text-primary disabled:opacity-50"
                  >
                    {p}
                  </button>
                ))}
              </div>
            </div>
          )}
          {messages.map((m, i) => (
            <div key={i} className={cn('flex', m.role === 'user' ? 'justify-end' : 'justify-start')}>
              <div
                className={cn(
                  'max-w-[85%] whitespace-pre-wrap rounded-lg px-3 py-2 text-sm',
                  m.role === 'user' ? 'bg-primary text-primary-foreground' : 'border border-border bg-muted/40 text-foreground',
                )}
              >
                {m.content || (isStreaming && i === messages.length - 1 ? (
                  <span className="flex items-center gap-2 text-muted-foreground">
                    <Loader2 className="h-3.5 w-3.5 animate-spin" /> {trace ?? 'Thinking…'}
                  </span>
                ) : '')}
              </div>
            </div>
          ))}
        </div>

        <div className="mt-3 flex gap-2">
          <div className="relative flex-1">
            <Sparkles className="absolute left-3 top-2.5 h-4 w-4 text-muted-foreground" />
            <Input
              ref={inputRef}
              name="supervisor-question"
              aria-label="Ask the supervisor agent"
              placeholder="Ask about the breach, exposures, or recommendation…"
              className="pl-9"
              onKeyDown={(e) => e.key === 'Enter' && submit()}
              disabled={isStreaming}
            />
          </div>
          <Button onClick={submit} disabled={isStreaming}>
            {isStreaming ? <Loader2 className="h-4 w-4 animate-spin" /> : <Send className="h-4 w-4" />}
          </Button>
        </div>
      </CardContent>
    </Card>
  );
}
