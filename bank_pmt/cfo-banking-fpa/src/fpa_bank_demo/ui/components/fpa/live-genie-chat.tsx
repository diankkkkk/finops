import { ExternalLink, Loader2, MessageCircle, SendHorizontal, Sparkles } from "lucide-react";
import {
  useCallback,
  useEffect,
  useId,
  useRef,
  useState,
  type KeyboardEvent,
} from "react";
import { GENIE_SPACE_NAME, GENIE_SPACE_URL } from "@/lib/genie";
import { cn } from "@/lib/utils";

/** A single suggested-question chip (drops into the composer when clicked). */
export type LiveGeniePrompt = {
  id: string;
  text: string;
};

type ChatMsg = {
  id: string;
  role: "user" | "assistant";
  content: string;
};

type Props = {
  title: string;
  /** Suggested questions — same shape as the demo experience; click drops into composer. */
  prompts?: LiveGeniePrompt[];
  className?: string;
  /** Strip chrome for embedding inside a FAB drawer (Performance + Channels dock). */
  embedded?: boolean;
};

function newId(): string {
  if (typeof crypto !== "undefined" && crypto.randomUUID) {
    return crypto.randomUUID();
  }
  return `${Date.now()}-${Math.random().toString(36).slice(2)}`;
}

type GenieResponse = {
  conversation_id: string;
  message_id: string;
  status: string;
  answer: string;
  latency_ms?: number;
  error?: string;
};

/**
 * Live Genie chat — identical UI to the Demo simulated chat, but every turn round-trips
 * through `/api/fpa/ai/genie-chat` which calls the configured Databricks Genie space.
 * Threads a single `conversation_id` across the session so follow-ups land in the same
 * Genie conversation.
 */
export function LiveGenieChat({
  title,
  prompts = [],
  className,
  embedded = false,
}: Props) {
  const threadId = useId();
  const threadEndRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLTextAreaElement>(null);

  const [messages, setMessages] = useState<ChatMsg[]>([]);
  const [composer, setComposer] = useState("");
  const [thinking, setThinking] = useState(false);
  const [conversationId, setConversationId] = useState<string | null>(null);
  const [promptStep, setPromptStep] = useState(0);

  const scrollDown = useCallback(() => {
    threadEndRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, []);

  useEffect(() => {
    scrollDown();
  }, [messages, thinking, scrollDown]);

  const runGenie = useCallback(
    (userText: string) => {
      setThinking(true);
      fetch("/api/fpa/ai/genie-chat", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          message: userText,
          conversation_id: conversationId,
        }),
      })
        .then(async (r) => {
          if (!r.ok) {
            throw new Error(`HTTP ${r.status}: ${await r.text()}`);
          }
          return (await r.json()) as GenieResponse;
        })
        .then((data) => {
          setConversationId(data.conversation_id || conversationId);
          const text =
            data.answer ||
            (data.error
              ? `Genie returned ${data.status || "an error"}: ${data.error}`
              : `Genie returned ${data.status || "no answer"}.`);
          setMessages((prev) => [
            ...prev,
            { id: newId(), role: "assistant", content: text },
          ]);
          setPromptStep((s) => Math.min(s + 1, prompts.length));
        })
        .catch((err: Error) => {
          setMessages((prev) => [
            ...prev,
            {
              id: newId(),
              role: "assistant",
              content: `Couldn't reach the Genie space (${err.message}). Open the space directly with the link above.`,
            },
          ]);
        })
        .finally(() => setThinking(false));
    },
    [conversationId, prompts.length],
  );

  const submit = useCallback(() => {
    const text = composer.trim();
    if (!text || thinking) return;
    setComposer("");
    setMessages((prev) => [...prev, { id: newId(), role: "user", content: text }]);
    runGenie(text);
  }, [composer, thinking, runGenie]);

  /** Send a suggested question directly (one click → submit). */
  const sendPrompt = useCallback(
    (text: string) => {
      if (thinking || !text.trim()) return;
      setComposer("");
      setMessages((prev) => [...prev, { id: newId(), role: "user", content: text }]);
      runGenie(text);
      setPromptStep((s) => Math.min(s + 1, prompts.length));
    },
    [thinking, runGenie, prompts.length],
  );

  const onComposerKeyDown = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      submit();
    }
  };

  const seedComposerWithNextPrompt = useCallback(() => {
    if (thinking) return;
    setComposer((prev) => {
      if (prev.trim() !== "") return prev;
      if (promptStep >= prompts.length) return prev;
      return prompts[promptStep]?.text ?? prev;
    });
  }, [thinking, promptStep, prompts]);

  return (
    <section
      className={cn(
        "relative flex flex-col rounded-2xl border border-amber-500/40 bg-genie-surface",
        "shadow-[0_1px_0_0_rgba(255,255,255,0.06)_inset,0_8px_32px_-8px_rgba(245,158,11,0.18)]",
        embedded && "rounded-none border-0 bg-transparent shadow-none",
        className,
      )}
      aria-labelledby={embedded ? undefined : `${threadId}-heading`}
    >
      {!embedded && (
        <div
          className="h-1 w-full shrink-0 bg-gradient-to-r from-amber-500 via-sky-500 to-emerald-500 opacity-95"
          aria-hidden
        />
      )}

      {!embedded && (
        <div className="shrink-0 border-b border-genie-border/60 bg-genie-surface-muted/80 px-4 py-3 backdrop-blur-sm">
          <div className="flex flex-wrap items-center gap-2">
            <span className="inline-flex h-8 w-8 items-center justify-center rounded-xl bg-gradient-to-br from-amber-500/25 to-sky-500/20 text-amber-700 dark:text-amber-300 ring-1 ring-amber-400/30">
              <Sparkles className="h-4 w-4" strokeWidth={2} />
            </span>
            <div className="min-w-0 flex-1">
              <h3
                id={`${threadId}-heading`}
                className="font-display text-sm font-semibold tracking-tight text-foreground"
              >
                {title}
              </h3>
              <p className="text-[10.5px] text-muted-foreground">
                Live · backed by the <span className="font-medium">{GENIE_SPACE_NAME}</span> Genie space
              </p>
            </div>
            <a
              href={GENIE_SPACE_URL}
              target="_blank"
              rel="noopener noreferrer"
              className="inline-flex items-center gap-1 rounded-md border border-amber-500/40 bg-amber-500/[0.08] px-2 py-1 text-[10.5px] font-medium text-amber-700 hover:bg-amber-500/[0.18] dark:text-amber-300"
            >
              Open in Genie
              <ExternalLink className="h-3 w-3" />
            </a>
            <MessageCircle className="hidden h-4 w-4 shrink-0 text-amber-700 dark:text-amber-400/70 sm:block" />
          </div>
        </div>
      )}

      {embedded && (
        <div className="shrink-0 border-b border-border/60 bg-muted/30 px-3 py-2 flex items-center justify-between gap-2">
          <p className="text-[10.5px] text-muted-foreground">
            Live · {GENIE_SPACE_NAME}
          </p>
          <a
            href={GENIE_SPACE_URL}
            target="_blank"
            rel="noopener noreferrer"
            className="inline-flex items-center gap-1 rounded-md border border-amber-500/40 bg-amber-500/[0.08] px-2 py-0.5 text-[10px] font-medium text-amber-700 hover:bg-amber-500/[0.18] dark:text-amber-300"
          >
            Open in Genie
            <ExternalLink className="h-2.5 w-2.5" />
          </a>
        </div>
      )}

      {/* Chat thread */}
      <div
        className="min-h-[200px] max-h-[min(50vh,360px)] flex-1 overflow-y-auto border-b border-genie-border/50 bg-genie-surface/50 px-3 py-3"
        role="log"
        aria-live="polite"
        aria-relevant="additions"
      >
        {messages.length === 0 && !thinking ? (
          <div className="flex flex-col gap-3 px-1 py-3">
            <p className="text-[12px] text-muted-foreground leading-relaxed">
              Ask the <span className="font-medium text-foreground">{GENIE_SPACE_NAME}</span> Genie
              space anything — same UC permissions, governed by Unity Catalog.
            </p>
            {prompts.length > 0 && (
              <div className="flex flex-col gap-1.5">
                <p className="text-[10px] font-semibold uppercase tracking-wider text-muted-foreground/80">
                  Suggested questions
                </p>
                <ul className="flex flex-col gap-1.5">
                  {prompts.map((p) => (
                    <li key={p.id}>
                      <button
                        type="button"
                        onClick={() => sendPrompt(p.text)}
                        disabled={thinking}
                        className={cn(
                          "w-full text-left rounded-lg border border-amber-500/30 bg-amber-500/[0.05] px-2.5 py-1.5 text-[12px] text-foreground/90 leading-snug",
                          "hover:bg-amber-500/[0.12] hover:border-amber-500/50 transition-colors",
                          "disabled:opacity-50 disabled:cursor-not-allowed",
                        )}
                      >
                        {p.text}
                      </button>
                    </li>
                  ))}
                </ul>
              </div>
            )}
          </div>
        ) : (
          <ul className="flex flex-col gap-3">
            {messages.map((m) => (
              <li
                key={m.id}
                className={cn("flex", m.role === "user" ? "justify-end" : "justify-start")}
              >
                <div
                  className={cn(
                    "max-w-[92%] rounded-2xl px-3.5 py-2.5 text-[13px] leading-relaxed shadow-sm",
                    m.role === "user"
                      ? "bg-gradient-to-br from-amber-600/30 to-sky-600/25 text-foreground ring-1 ring-amber-400/30"
                      : "border border-genie-border/70 bg-background/60 text-foreground ring-1 ring-white/[0.04]",
                  )}
                >
                  {m.role === "assistant" && (
                    <p className="mb-1 text-[10px] font-semibold uppercase tracking-wider text-amber-700 dark:text-amber-400/90">
                      Genie · live
                    </p>
                  )}
                  <p className="whitespace-pre-wrap">{m.content}</p>
                </div>
              </li>
            ))}
            {thinking && (
              <li className="flex justify-start">
                <div className="flex items-center gap-2 rounded-2xl border border-genie-border/70 bg-background/50 px-3.5 py-2.5 text-[13px] text-muted-foreground">
                  <Loader2 className="h-4 w-4 animate-spin text-amber-700 dark:text-amber-400" aria-hidden />
                  <span>Genie is thinking…</span>
                </div>
              </li>
            )}
            <div ref={threadEndRef} />
          </ul>
        )}
      </div>

      {/* Suggestion chips — visible after the first message too, for quick follow-ups */}
      {messages.length > 0 && prompts.length > 0 && (
        <div className="shrink-0 border-b border-genie-border/40 bg-background/30 px-3 py-2">
          <div className="flex flex-wrap gap-1">
            {prompts.slice(0, 3).map((p) => (
              <button
                key={p.id}
                type="button"
                onClick={() => sendPrompt(p.text)}
                disabled={thinking}
                className={cn(
                  "rounded-full border border-amber-500/30 bg-amber-500/[0.06] px-2.5 py-1 text-[10.5px] text-foreground/85 leading-tight",
                  "hover:bg-amber-500/[0.14] hover:border-amber-500/50 transition-colors",
                  "disabled:opacity-50 disabled:cursor-not-allowed",
                  "max-w-[18rem] truncate",
                )}
                title={p.text}
              >
                {p.text}
              </button>
            ))}
          </div>
        </div>
      )}

      {/* Composer */}
      <div className="shrink-0 p-3">
        <div className="rounded-xl border border-genie-border/80 bg-background/40 p-2 ring-1 ring-white/[0.04] focus-within:border-amber-500/40 focus-within:ring-amber-500/25">
          <label htmlFor={`${threadId}-composer`} className="sr-only">
            Message Genie
          </label>
          <div
            className="min-h-[5rem] cursor-text rounded-lg px-2 py-1.5"
            onMouseDown={() => {
              queueMicrotask(() => {
                inputRef.current?.focus();
                seedComposerWithNextPrompt();
              });
            }}
          >
            <textarea
              ref={inputRef}
              id={`${threadId}-composer`}
              rows={3}
              value={composer}
              onChange={(e) => setComposer(e.target.value)}
              onKeyDown={onComposerKeyDown}
              onFocus={seedComposerWithNextPrompt}
              placeholder="Ask Genie…"
              disabled={thinking}
              className="min-h-[4.5rem] w-full resize-none bg-transparent text-[13px] leading-relaxed text-foreground placeholder:text-muted-foreground focus:outline-none disabled:opacity-60"
            />
          </div>
          <div className="flex items-center justify-between gap-2 border-t border-genie-border/40 px-1 pt-2">
            <span className="text-[10px] text-muted-foreground">
              Enter to send · Shift+Enter for newline
            </span>
            <button
              type="button"
              onClick={submit}
              disabled={thinking || !composer.trim()}
              className={cn(
                "inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium",
                "bg-gradient-to-r from-amber-600/80 to-sky-600/70 text-white shadow-sm",
                "hover:from-amber-500/90 hover:to-sky-500/80",
                "disabled:pointer-events-none disabled:opacity-40",
              )}
            >
              {thinking ? (
                <Loader2 className="h-3.5 w-3.5 animate-spin" />
              ) : (
                <SendHorizontal className="h-3.5 w-3.5" />
              )}
              Send
            </button>
          </div>
        </div>
      </div>
    </section>
  );
}
