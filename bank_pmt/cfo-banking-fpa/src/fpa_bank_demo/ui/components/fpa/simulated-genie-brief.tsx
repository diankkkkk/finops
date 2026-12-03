import { Loader2, MessageCircle, SendHorizontal, Sparkles } from "lucide-react";
import {
  useCallback,
  useEffect,
  useId,
  useRef,
  useState,
  type KeyboardEvent,
} from "react";
import { cn } from "@/lib/utils";

export type GeniePrompt = {
  id: string;
  text: string;
  /** Shown as the simulated assistant reply after “thinking” */
  preview?: string;
};

type ChatMsg = {
  id: string;
  role: "user" | "assistant";
  content: string;
};

type SimulatedGenieBriefProps = {
  title: string;
  /** Ordered canned Q→A pairs — next line is inserted into the composer when you click/focus (empty box). */
  prompts?: GeniePrompt[];
  className?: string;
  /** Strip chrome for embedding in a FAB/drawer (e.g. Performance chat dock). */
  embedded?: boolean;
  /** Fix #4: when true, calls /api/fpa/ai/committee-chat (FMAPI) instead of using canned previews. */
  useLiveAi?: boolean;
};

function newId(): string {
  if (typeof crypto !== "undefined" && crypto.randomUUID) {
    return crypto.randomUUID();
  }
  return `${Date.now()}-${Math.random().toString(36).slice(2)}`;
}

/** Match user message to canned prompts for simulated answers */
function resolvePreview(userText: string, prompts: GeniePrompt[]): string {
  const t = userText.trim();
  const exact = prompts.find((p) => p.text === t);
  if (exact?.preview) return exact.preview;
  const partial = prompts.find(
    (p) => t.startsWith(p.text.slice(0, 40)) || p.text.startsWith(t.slice(0, 40)),
  );
  if (partial?.preview) return partial.preview;
  return "Try one of the suggested questions for a sample answer, or rephrase your question.";
}

/**
 * Simulated Genie: clicking/focusing the message box (when empty) drops the next scripted question
 * into the textarea — like someone typed it there. Send advances to the next script line.
 */
export function SimulatedGenieBrief({
  title,
  prompts = [],
  className,
  embedded = false,
  useLiveAi = false,
}: SimulatedGenieBriefProps) {
  const threadId = useId();
  const threadEndRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLTextAreaElement>(null);

  const [messages, setMessages] = useState<ChatMsg[]>([]);
  const [composer, setComposer] = useState("");
  const [thinking, setThinking] = useState(false);
  /** Index of the next prompt to inject (increments after each assistant reply). */
  const [promptStep, setPromptStep] = useState(0);

  const scrollThreadDown = useCallback(() => {
    threadEndRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, []);

  useEffect(() => {
    scrollThreadDown();
  }, [messages, thinking, scrollThreadDown]);

  const runAssistant = useCallback(
    (userText: string) => {
      const cannedBody = resolvePreview(userText, prompts);
      const finalize = (body: string) => {
        setThinking(false);
        setMessages((prev) => [
          ...prev,
          { id: newId(), role: "assistant", content: body },
        ]);
        setPromptStep((s) => Math.min(s + 1, prompts.length));
      };

      setThinking(true);
      if (useLiveAi) {
        // Fix #4 — call FMAPI-backed Committee chat
        fetch("/api/fpa/ai/committee-chat", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ message: userText, context: "" }),
        })
          .then((r) => (r.ok ? r.json() : Promise.reject(new Error(`HTTP ${r.status}`))))
          .then((data: { answer?: string; source?: string }) => {
            finalize(data?.answer || cannedBody);
          })
          .catch(() => {
            // Fall back to canned preview if the API call fails
            finalize(cannedBody);
          });
      } else {
        const delayMs = 1100 + Math.floor(Math.random() * 900);
        window.setTimeout(() => finalize(cannedBody), delayMs);
      }
    },
    [prompts, useLiveAi],
  );

  const submit = useCallback(() => {
    const text = composer.trim();
    if (!text || thinking) return;
    setComposer("");
    setMessages((prev) => [...prev, { id: newId(), role: "user", content: text }]);
    runAssistant(text);
  }, [composer, thinking, runAssistant]);

  const onComposerKeyDown = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      submit();
    }
  };

  /** Put the next scripted question in the textarea (only when empty — avoids wiping edits). */
  const seedComposerWithNextPrompt = useCallback(() => {
    if (thinking) return;
    setComposer((prev) => {
      if (prev.trim() !== "") return prev;
      if (promptStep >= prompts.length) return prev;
      const next = prompts[promptStep]?.text;
      return next ?? prev;
    });
  }, [thinking, promptStep, prompts]);

  return (
    <section
      className={cn(
        "relative flex flex-col rounded-2xl border border-genie-border/80 bg-genie-surface",
        "shadow-[0_1px_0_0_rgba(255,255,255,0.06)_inset,0_8px_32px_-8px_rgba(14,165,233,0.12)]",
        "dark:shadow-[0_1px_0_0_rgba(255,255,255,0.04)_inset,0_12px_40px_-12px_rgba(14,165,233,0.18)]",
        embedded && "rounded-none border-0 bg-transparent shadow-none dark:shadow-none",
        className,
      )}
      aria-labelledby={embedded ? undefined : `${threadId}-heading`}
    >
      {!embedded && (
        <div
          className="h-1 w-full shrink-0 bg-gradient-to-r from-sky-500 via-teal-400 to-amber-400/90 opacity-95"
          aria-hidden
        />
      )}

      {!embedded && (
        <div className="shrink-0 border-b border-genie-border/60 bg-genie-surface-muted/80 px-4 py-3 backdrop-blur-sm">
          <div className="flex flex-wrap items-center gap-2">
            <span className="inline-flex h-8 w-8 items-center justify-center rounded-xl bg-gradient-to-br from-sky-500/25 to-teal-500/20 text-sky-700 dark:text-sky-300 ring-1 ring-sky-400/25">
              <Sparkles className="h-4 w-4" strokeWidth={2} />
            </span>
            <div className="min-w-0 flex-1">
              <h3
                id={`${threadId}-heading`}
                className="font-display text-sm font-semibold tracking-tight text-foreground"
              >
                {title}
              </h3>
            </div>
            <MessageCircle className="hidden h-4 w-4 shrink-0 text-teal-700 dark:text-teal-400/70 sm:block" />
          </div>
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
          <p className="px-1 py-10 text-center text-[13px] text-muted-foreground">
            Ask about this view, or choose a suggested question below.
          </p>
        ) : (
          <ul className="flex flex-col gap-3">
            {messages.map((m) => (
              <li
                key={m.id}
                className={cn(
                  "flex",
                  m.role === "user" ? "justify-end" : "justify-start",
                )}
              >
                <div
                  className={cn(
                    "max-w-[92%] rounded-2xl px-3.5 py-2.5 text-[13px] leading-relaxed shadow-sm",
                    m.role === "user"
                      ? "bg-gradient-to-br from-sky-600/35 to-teal-600/25 text-foreground ring-1 ring-sky-400/25"
                      : "border border-genie-border/70 bg-background/60 text-foreground ring-1 ring-white/[0.04]",
                  )}
                >
                  {m.role === "assistant" && (
                    <p className="mb-1 text-[10px] font-semibold uppercase tracking-wider text-teal-700 dark:text-teal-400/90">
                      Genie
                    </p>
                  )}
                  <p className="whitespace-pre-wrap">{m.content}</p>
                </div>
              </li>
            ))}
            {thinking && (
              <li className="flex justify-start">
                <div className="flex items-center gap-2 rounded-2xl border border-genie-border/70 bg-background/50 px-3.5 py-2.5 text-[13px] text-muted-foreground">
                  <Loader2 className="h-4 w-4 animate-spin text-sky-700 dark:text-sky-400" aria-hidden />
                  <span>Genie is thinking…</span>
                </div>
              </li>
            )}
            <div ref={threadEndRef} />
          </ul>
        )}
      </div>

      {/* Composer — scripted question is injected into this textarea (not a popover) */}
      <div className="shrink-0 p-3">
        <div
          className={cn(
            "rounded-xl border border-genie-border/80 bg-background/40 p-2 ring-1 ring-white/[0.04]",
            "focus-within:border-sky-500/40 focus-within:ring-sky-500/25",
          )}
        >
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
              placeholder="Message Genie…"
              disabled={thinking}
              className={cn(
                "min-h-[4.5rem] w-full resize-none bg-transparent text-[13px] leading-relaxed text-foreground placeholder:text-muted-foreground",
                "focus:outline-none disabled:opacity-60",
              )}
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
                "bg-gradient-to-r from-sky-600/80 to-teal-600/70 text-white shadow-sm",
                "hover:from-sky-500/90 hover:to-teal-500/80",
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
