import { FormEvent, KeyboardEvent, useEffect, useRef, useState } from "react";
import { api, ChatMessage, ChatModel, Persona } from "../api";

export function ChatPanel({
  persona,
  suggestions = [],
  model = "genie",
}: {
  persona: Persona;
  suggestions?: string[];
  model?: ChatModel;
}) {
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [input, setInput] = useState("");
  const [pending, setPending] = useState(false);
  const scrollRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    scrollRef.current?.scrollTo({
      top: scrollRef.current.scrollHeight,
      behavior: "smooth",
    });
  }, [messages, pending]);

  useEffect(() => {
    setMessages([]);
    setInput("");
  }, [persona]);

  async function send(e?: FormEvent, override?: string) {
    e?.preventDefault();
    const text = (override ?? input).trim();
    if (!text || pending) return;
    const next: ChatMessage[] = [...messages, { role: "user", content: text }];
    setMessages(next);
    setInput("");
    setPending(true);
    try {
      const { answer } = await api.chat({
        message: text,
        persona,
        history: messages,
        model,
      });
      setMessages([...next, { role: "assistant", content: answer }]);
    } catch (err) {
      setMessages([
        ...next,
        {
          role: "assistant",
          content: `_(error contacting model: ${String(err)})_`,
        },
      ]);
    } finally {
      setPending(false);
    }
  }

  function onKeyDown(e: KeyboardEvent<HTMLTextAreaElement>) {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      send();
    }
  }

  return (
    <div className="flex flex-col flex-1 min-h-0">
      <div
        ref={scrollRef}
        className="flex-1 min-h-0 overflow-y-auto px-5 py-4 space-y-3"
      >
        {messages.length === 0 && (
          <div className="space-y-3">
            <div className="text-xs text-gray-500 italic">
              Ask about today's briefing or your RFQ performance.
            </div>
            {suggestions.length > 0 && (
              <div className="flex flex-wrap gap-2">
                {suggestions.map((q) => (
                  <button
                    key={q}
                    type="button"
                    onClick={() => send(undefined, q)}
                    disabled={pending}
                    className="text-[11px] px-2.5 py-1 rounded-full border border-terminal-border bg-terminal-card hover:border-accent-cyan/40 hover:text-accent-cyan text-gray-300 transition-colors"
                  >
                    {q}
                  </button>
                ))}
              </div>
            )}
          </div>
        )}
        {messages.map((m, i) => (
          <Bubble key={i} msg={m} />
        ))}
        {pending && (
          <div className="flex items-center gap-2 text-xs text-gray-500 animate-pulse-glow">
            <span className="inline-block w-1.5 h-1.5 rounded-full bg-accent-cyan" />
            <span>thinking…</span>
          </div>
        )}
      </div>

      <form
        onSubmit={send}
        className="px-3 py-3 border-t border-terminal-border bg-terminal-bg/40"
      >
        <div className="flex items-end gap-2 rounded-lg border border-terminal-border bg-terminal-card px-3 py-2 focus-within:border-accent-cyan/50 transition-colors">
          <textarea
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={onKeyDown}
            rows={1}
            placeholder="Ask about your RFQ performance..."
            className="flex-1 resize-none bg-transparent text-sm text-gray-100 placeholder:text-gray-500 focus:outline-none max-h-32"
          />
          <button
            type="submit"
            disabled={pending || !input.trim()}
            aria-label="Send"
            className="shrink-0 inline-flex items-center justify-center w-7 h-7 rounded bg-accent-primary text-white text-sm leading-none disabled:opacity-30 disabled:pointer-events-none hover:glow-blue transition-all"
          >
            ↑
          </button>
        </div>
        <div className="text-[10px] text-gray-600 mt-2 px-1">
          AI-powered analysis of your RFQ data
        </div>
      </form>
    </div>
  );
}

function Bubble({ msg }: { msg: ChatMessage }) {
  if (msg.role === "user") {
    return (
      <div className="flex justify-end">
        <div className="max-w-[85%] rounded-lg bg-accent-primary/15 border border-accent-primary/25 px-3 py-2 text-xs text-gray-100 whitespace-pre-wrap leading-relaxed">
          {msg.content}
        </div>
      </div>
    );
  }
  return (
    <div className="flex flex-col gap-1">
      <span className="text-[10px] uppercase tracking-widest text-accent-cyan">
        Assistant
      </span>
      <div className="text-xs text-gray-200 leading-relaxed whitespace-pre-wrap">
        {msg.content}
      </div>
    </div>
  );
}
