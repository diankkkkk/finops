"use client";

import React, { useCallback, useEffect, useRef, useState } from "react";
import { useNavigate } from "@tanstack/react-router";
import {
  genieGetMessage,
  genieSendMessage,
  genieStartConversation,
  useGenieSampleQuestions,
  useCurrentUser,
} from "@/lib/api";
import { useGeniePanel, type MessageRow } from "@/lib/genie-panel-context";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Sparkles, Loader2, ChevronDown, ChevronUp, MessageSquarePlus } from "lucide-react";
import selector from "@/lib/selector";

const GENIE_AVATAR = (
  <div
    className="flex h-7 w-7 shrink-0 items-center justify-center rounded-md"
    style={{ backgroundColor: "var(--lava-300)", color: "var(--lava-700)" }}
  >
    <Sparkles className="h-3.5 w-3.5" />
  </div>
);

function userInitialsFrom(name: string | undefined | null): string {
  if (!name) return "U";
  const parts = name.trim().split(/\s+/);
  const first = parts[0]?.[0] ?? "";
  const last = parts.length > 1 ? parts[parts.length - 1]?.[0] ?? "" : "";
  return `${first}${last}`.toUpperCase() || "U";
}

const STATUS_LABELS: Record<string, string> = {
  SUBMITTED: "Query submitted",
  FILTERING_CONTEXT: "Understanding your question",
  ASKING_AI: "AI is analyzing audit data",
  GENERATING_QUERY: "Generating SQL query",
  EXECUTING_QUERY: "Running query on warehouse",
};

/** Query result shape for rendering tables (Genie may return statement_response wrapper) */
interface GenieQueryResultShape {
  manifest?: { schema?: { columns?: { name?: string }[] } };
  result?: { data_array?: unknown[][] };
  statement_response?: { manifest?: GenieQueryResultShape["manifest"]; result?: GenieQueryResultShape["result"] };
}

/** Attachment and message shape from Genie GET message */
interface GenieAttachmentShape {
  id?: string;
  attachment_id?: string;
  text?: { content?: string };
  query?: { id?: string; query?: string };
  query_result?: GenieQueryResultShape;
  query_result_error?: string;
}

interface GenieMessageShape {
  status?: string;
  content?: string;
  error_message?: string;
  attachments?: GenieAttachmentShape[];
}

interface GenieChatPanelProps {
  applicationId?: string;
  referenceNumber?: string;
  /** When true, omit the outer Card and header (e.g. when embedded in a sheet). */
  embedded?: boolean;
}

function toInternalPath(url: string): string | null {
  if (url.startsWith("/")) return url;
  try {
    const parsed = new URL(url);
    if (parsed.origin === window.location.origin) return parsed.pathname + parsed.search + parsed.hash;
  } catch { /* not a valid URL */ }
  return null;
}

function SmartLink({ href, children, className, k }: { href: string; children: React.ReactNode; className: string; k: number }) {
  const navigate = useNavigate();
  const internal = toInternalPath(href);
  if (internal) {
    return (
      <a
        key={k}
        href={internal}
        className={className}
        onClick={(e) => {
          e.preventDefault();
          navigate({ to: internal });
        }}
      >
        {children}
      </a>
    );
  }
  return (
    <a key={k} href={href} target="_blank" rel="noopener noreferrer" className={className}>
      {children}
    </a>
  );
}

function RichText({ text }: { text: string }) {
  const cleaned = text.replace(/\]\s*\(([^)]+)\)/g, (_m, url: string) =>
    `](${url.replace(/[\s]+/g, "")})`,
  );

  const linkClass = "text-primary underline hover:text-primary/80";

  const patterns = [
    { re: /\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)/, render: (m: RegExpMatchArray, k: number) => (
      <SmartLink key={k} k={k} href={m[2]} className={linkClass}>{m[1]}</SmartLink>
    )},
    { re: /\*\*(.+?)\*\*/, render: (m: RegExpMatchArray, k: number) => (
      <strong key={k}>{m[1]}</strong>
    )},
    { re: /(https?:\/\/[^\s,;)]+)/, render: (m: RegExpMatchArray, k: number) => (
      <SmartLink key={k} k={k} href={m[1]} className={linkClass}>{m[1]}</SmartLink>
    )},
  ];

  const parts: React.ReactNode[] = [];
  let remaining = cleaned;
  let key = 0;

  while (remaining.length > 0) {
    let bestMatch: RegExpMatchArray | null = null;
    let bestIdx = Infinity;
    let bestPattern = -1;

    for (let i = 0; i < patterns.length; i++) {
      const m = remaining.match(patterns[i].re);
      if (m && m.index !== undefined && m.index < bestIdx) {
        bestMatch = m;
        bestIdx = m.index;
        bestPattern = i;
      }
    }

    if (!bestMatch || bestPattern < 0) {
      parts.push(remaining);
      break;
    }

    if (bestIdx > 0) parts.push(remaining.slice(0, bestIdx));
    parts.push(patterns[bestPattern].render(bestMatch, key++));
    remaining = remaining.slice(bestIdx + bestMatch[0].length);
  }

  return <>{parts}</>;
}

function GenieTable({ queryResult }: { queryResult: GenieQueryResultShape }) {
  const normalized = queryResult?.statement_response ?? queryResult;
  const columns = normalized?.manifest?.schema?.columns ?? [];
  const rows = normalized?.result?.data_array ?? [];
  const colNames = columns.map((c) => (typeof c === "string" ? c : c?.name ?? "").replace(/_/g, " "));

  if (columns.length === 0 && rows.length === 0) return null;

  if (rows.length === 0) {
    return (
      <div className="mt-4 overflow-x-auto rounded-xl border bg-card p-4">
        <span className="eyebrow">Query results</span>
        <p className="mt-2 text-sm text-muted-foreground">
          The query ran successfully but returned 0 rows. Try different search terms or filters.
        </p>
      </div>
    );
  }

  return (
    <details className="mt-4 overflow-x-auto rounded-xl border bg-card">
      <summary className="flex cursor-pointer items-center justify-between px-4 py-2.5 select-none">
        <span className="eyebrow">Query results</span>
        <span className="text-[10.5px] font-mono text-muted-foreground">
          {rows.length} row{rows.length !== 1 ? "s" : ""}
        </span>
      </summary>
      <table className="w-full border-collapse text-left text-[13px]">
        <thead>
          <tr className="border-t bg-[var(--bg-subtle)]/60">
            {colNames.map((name) => (
              <th
                key={name}
                className="whitespace-nowrap px-4 py-2.5 text-[10.5px] font-medium uppercase tracking-[0.08em] text-muted-foreground"
              >
                {name}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row, i) => (
            <tr
              key={i}
              className="border-t transition-colors hover:bg-[var(--bg-subtle)]/40"
            >
              {row.map((cell, j) => {
                const text = cell != null && typeof cell === "object"
                  ? JSON.stringify(cell)
                  : String(cell ?? "—");
                const isUrl = typeof text === "string" && /^https?:\/\//.test(text);
                const isFirstCol = j === 0;
                return (
                  <td
                    key={j}
                    className={
                      isFirstCol
                        ? "whitespace-nowrap px-4 py-2.5 font-mono text-[12.5px] text-muted-foreground"
                        : "whitespace-nowrap px-4 py-2.5 text-foreground"
                    }
                  >
                    {isUrl
                      ? <SmartLink href={text} className="text-[var(--lava-700)] hover:underline" k={j}>Open in app</SmartLink>
                      : text}
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </details>
  );
}

function GenieBubbleContent({
  message,
  elapsedSec,
}: {
  message: MessageRow;
  elapsedSec?: number;
}) {
  if (message.status === "loading" && message.statusLabel) {
    return (
      <div className="flex items-center gap-2 text-muted-foreground">
        <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-[var(--lava-600)]" />
        <span className="text-xs">{message.statusLabel}</span>
        {elapsedSec != null && (
          <span className="ml-2 font-mono text-[10px]">{elapsedSec}s</span>
        )}
      </div>
    );
  }
  if (message.status === "error" && message.errorMessage) {
    return (
      <div className="rounded-lg border border-destructive/30 bg-destructive/10 p-3 text-sm text-destructive">
        {message.errorMessage}
      </div>
    );
  }
  const attachments = message.attachments ?? [];
  let hasContent = false;
  return (
    <div className="space-y-2">
      {attachments.map((att: GenieAttachmentShape, idx: number) => {
        if (att.text?.content || att.query || att.query_result) hasContent = true;
        return (
          <div key={idx}>
            {att.text?.content && (
              <p className="whitespace-pre-wrap text-sm text-foreground">
                <RichText text={att.text.content} />
              </p>
            )}
            {att.query?.query && (
              <SqlBlock sql={att.query.query} />
            )}
            {att.query_result && <GenieTable queryResult={att.query_result} />}
            {att.query_result_error && (
              <p className="text-xs text-destructive">{att.query_result_error}</p>
            )}
          </div>
        );
      })}
      {!hasContent && message.content && (
        <p className="whitespace-pre-wrap text-sm text-foreground">
          <RichText text={message.content} />
        </p>
      )}
      {!hasContent && !message.content && attachments.length === 0 && (
        <p className="text-sm text-muted-foreground">No results returned. Try rephrasing your question.</p>
      )}
      {elapsedSec != null && (
        <div className="text-right font-mono text-[10px] text-muted-foreground">
          {elapsedSec}s
        </div>
      )}
    </div>
  );
}

function SqlBlock({ sql }: { sql: string }) {
  const [open, setOpen] = useState(false);
  return (
    <div className="mt-3">
      <button
        type="button"
        onClick={() => setOpen((o) => !o)}
        className="eyebrow-muted flex items-center gap-1 hover:text-foreground"
      >
        {open ? <ChevronUp className="h-3 w-3" /> : <ChevronDown className="h-3 w-3" />}
        Generated SQL
      </button>
      {open && (
        <pre
          className="mt-2 overflow-x-auto rounded-md p-3.5 font-mono text-[12.5px] leading-[1.55]"
          style={{ backgroundColor: "var(--navy-900)", color: "var(--oat-light)" }}
        >
          {sql}
        </pre>
      )}
    </div>
  );
}

export function GenieChatPanel({ referenceNumber: _referenceNumber, embedded }: GenieChatPanelProps) {
  const {
    config,
    configLoading,
    genieMessages: messages,
    setGenieMessages: setMessages,
    genieConversationId,
    setGenieConversationId,
    clearGenieChat,
  } = useGeniePanel();
  const [input, setInput] = useState("");
  const [sending, setSending] = useState(false);
  const messagesEndRef = useRef<HTMLDivElement>(null);

  const { data: sampleQuestionsData } = useGenieSampleQuestions({
    query: { enabled: !configLoading },
  });
  const { data: currentUserData } = useCurrentUser(selector());
  const userInitials = userInitialsFrom(currentUserData?.display_name ?? currentUserData?.user_name ?? null);
  const apiSampleQuestions: string[] = Array.isArray((sampleQuestionsData?.data as { sample_questions?: string[] })?.sample_questions)
    ? ((sampleQuestionsData?.data as { sample_questions: string[] }).sample_questions).filter((q) => typeof q === "string" && q.trim())
    : [];

  const scrollToBottom = useCallback(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, []);

  useEffect(() => {
    scrollToBottom();
  }, [messages, scrollToBottom]);

  const sendQuery = useCallback(async () => {
    const query = input.trim();
    if (!query || sending) return;

    const userRow: MessageRow = {
      id: `user-${Date.now()}`,
      role: "user",
      text: query,
    };
    setMessages((prev) => [...prev, userRow]);
    setInput("");
    setSending(true);

    const genieRowId = `genie-${Date.now()}`;
    setMessages((prev) => [
      ...prev,
      {
        id: genieRowId,
        role: "genie",
        status: "loading",
        statusLabel: "Connecting to Genie...",
      },
    ]);

    const t0 = Date.now();

    try {
      let conversationId: string;
      let messageId: string;

      if (genieConversationId) {
        const sendRes = await genieSendMessage(
          { conversation_id: genieConversationId },
          { content: query },
        );
        const send = (sendRes.data ?? sendRes) as {
          conversation_id?: string;
          message_id?: string;
        };
        messageId = send.message_id ?? "";
        conversationId = send.conversation_id ?? genieConversationId;
        if (!messageId) {
          throw new Error("Invalid Genie API response (send message).");
        }
        if (send.conversation_id) {
          setGenieConversationId(send.conversation_id);
        }
      } else {
        const startRes = await genieStartConversation({ content: query });
        const start = (startRes.data ?? startRes) as {
          conversation_id?: string;
          message_id?: string;
        };
        conversationId = start.conversation_id ?? "";
        messageId = start.message_id ?? "";
        if (!conversationId || !messageId) {
          throw new Error("Invalid Genie API response.");
        }
        setGenieConversationId(conversationId);
      }

      let result: GenieMessageShape | null = null;
      let attempts = 0;

      while (attempts < 60) {
        await new Promise((r) => setTimeout(r, 1500));
        let pollRes;
        try {
          pollRes = await genieGetMessage({ conversation_id: conversationId, message_id: messageId });
        } catch (pollError) {
          const message = pollError instanceof Error ? pollError.message : String(pollError);
          if (/HTTP (502|503|504)\b/.test(message)) {
            attempts++;
            continue;
          }
          throw pollError;
        }
        const poll = (pollRes.data ?? pollRes) as GenieMessageShape;
        const label = STATUS_LABELS[poll.status ?? ""] ?? poll.status ?? "Processing...";

        setMessages((prev) =>
          prev.map((m) =>
            m.id === genieRowId
              ? {
                  ...m,
                  statusLabel: label,
                  status: "loading",
                }
              : m
          )
        );

        if (poll.status === "COMPLETED") {
          result = poll;
          break;
        }
        if (poll.status === "FAILED") {
          throw new Error(poll.error_message ?? "Genie could not answer. Try rephrasing.");
        }
        attempts++;
      }

      if (!result) {
        throw new Error("Response timed out.");
      }

      const elapsed = (Date.now() - t0) / 1000;
      setMessages((prev) =>
        prev.map((m) =>
          m.id === genieRowId
            ? {
                ...m,
                status: undefined,
                statusLabel: undefined,
                attachments: result!.attachments,
                content: result!.content,
                elapsedSec: Math.round(elapsed * 10) / 10,
              }
            : m
        )
      );
    } catch (err) {
      const msg = err instanceof Error ? err.message : String(err);
      setMessages((prev) =>
        prev.map((m) =>
          m.id === genieRowId
            ? {
                ...m,
                status: "error",
                statusLabel: undefined,
                errorMessage: msg,
              }
            : m
        )
      );
    } finally {
      setSending(false);
    }
  }, [input, sending, genieConversationId, setGenieConversationId]);

  const handleSuggestionClick = useCallback((q: string) => {
    setInput(q);
    setTimeout(() => {
      const form = document.getElementById("genie-input") as HTMLInputElement | null;
      form?.focus();
    }, 0);
  }, []);

  if (configLoading) {
    const loadingContent = (
      <div className="flex items-center justify-center py-12">
        <Loader2 className="h-6 w-6 animate-spin text-muted-foreground" />
      </div>
    );
    if (embedded) return <div className="flex h-full flex-col">{loadingContent}</div>;
    return (
      <Card className="border-violet-800/40">
        <CardContent className="flex items-center justify-center py-12">
          {loadingContent}
        </CardContent>
      </Card>
    );
  }

  if (!config?.configured) {
    const notConfiguredContent = (
      <p className="text-sm text-muted-foreground px-4 py-6">
        Genie is not configured. Add the FSI Decision Audit Genie Space ID to the app
        (e.g. from the setup job output) to enable natural language audit queries.
      </p>
    );
    if (embedded) return <div className="flex h-full flex-col overflow-auto">{notConfiguredContent}</div>;
    return (
      <Card className="border-violet-800/40">
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <Sparkles className="h-5 w-5 text-violet-500" />
            Ask Genie
          </CardTitle>
          <CardDescription>
            Genie is not configured. Add the FSI Decision Audit Genie Space ID to the app
            (e.g. from the setup job output) to enable natural language audit queries.
          </CardDescription>
        </CardHeader>
      </Card>
    );
  }

  const suggestions = apiSampleQuestions;
  const hasMessages = messages.length > 0;

  const inputBar = (
    <div className="flex flex-shrink-0 items-center gap-2 rounded-md border bg-card px-3 py-1.5 focus-within:ring-2 focus-within:ring-[var(--lava-600)]/30">
      <Sparkles className="h-3.5 w-3.5 text-muted-foreground" />
      <Input
        id="genie-input"
        placeholder="Ask Genie about your agent decisions…"
        value={input}
        onChange={(e) => setInput(e.target.value)}
        onKeyDown={(e) => e.key === "Enter" && sendQuery()}
        className="flex-1 border-0 bg-transparent focus-visible:ring-0 px-0"
        disabled={sending}
      />
      <Button
        onClick={sendQuery}
        disabled={sending || !input.trim()}
        size="sm"
        className="bg-[var(--navy-800)] hover:bg-[var(--navy-900)] text-white"
      >
        {sending ? (
          <Loader2 className="h-3.5 w-3.5 animate-spin" />
        ) : (
          "Ask Genie"
        )}
      </Button>
    </div>
  );

  const emptyState = (
    <div className="flex flex-1 flex-col gap-5 px-2 py-4">
      <div className="eyebrow-muted">TRY ASKING</div>
      <div className="flex flex-wrap gap-2">
        {suggestions.map((s) => (
          <button
            key={s}
            type="button"
            className="chip"
            onClick={() => handleSuggestionClick(s)}
          >
            {s}
          </button>
        ))}
      </div>
      <p className="mt-auto text-xs text-muted-foreground">Always review the accuracy of responses.</p>
    </div>
  );

  const messagesList = (
    <div
      className="flex-1 min-h-0 space-y-6 overflow-y-auto px-1"
      style={{ scrollbarWidth: "thin" }}
    >
      {messages.map((m) =>
        m.role === "user" ? (
          <div key={m.id} className="flex items-start gap-3 justify-end">
            <div className="max-w-[70%] rounded-xl bg-[var(--bg-subtle)] px-[18px] py-3 text-[15px] leading-[1.5]">
              {m.text}
            </div>
            <div
              className="flex h-7 w-7 shrink-0 items-center justify-center rounded-md text-white text-[11px] font-medium tracking-wide"
              style={{ backgroundColor: "var(--navy-800)" }}
            >
              {userInitials}
            </div>
          </div>
        ) : (
          <div key={m.id} className="flex items-start gap-3">
            {GENIE_AVATAR}
            <div className="flex-1 min-w-0">
              <GenieBubbleContent message={m} elapsedSec={m.elapsedSec} />
            </div>
          </div>
        ),
      )}
      <div ref={messagesEndRef} />
    </div>
  );

  if (embedded) {
    return (
      <div className="flex h-full flex-col p-4">
        <div className="flex min-h-0 flex-1 flex-col">
          {hasMessages ? messagesList : emptyState}
        </div>
        <div className="flex-shrink-0 space-y-2 pt-3">
          {hasMessages && (
            <div className="flex justify-end">
              <Button
                type="button"
                variant="ghost"
                size="sm"
                className="h-8 text-xs text-muted-foreground"
                onClick={clearGenieChat}
                disabled={sending}
              >
                <MessageSquarePlus className="mr-1 h-3.5 w-3.5" />
                New conversation
              </Button>
            </div>
          )}
          {inputBar}
          {hasMessages && (
            <p className="text-center text-xs text-muted-foreground">Always review the accuracy of responses.</p>
          )}
        </div>
      </div>
    );
  }

  return (
    <Card className="flex flex-col">
      <CardHeader className="flex-shrink-0 border-b pb-4">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-3">
            <div
              className="flex h-9 w-9 items-center justify-center rounded-md"
              style={{ backgroundColor: "var(--lava-300)", color: "var(--lava-700)" }}
            >
              <Sparkles className="h-5 w-5" />
            </div>
            <div>
              <CardTitle>Ask Genie</CardTitle>
              <CardDescription>
                Natural language audit queries over decision and trace data
              </CardDescription>
            </div>
          </div>
          <div className="flex shrink-0 items-center gap-2">
            {hasMessages && (
              <Button
                type="button"
                variant="ghost"
                size="sm"
                className="text-muted-foreground"
                onClick={clearGenieChat}
                disabled={sending}
              >
                <MessageSquarePlus className="mr-1 h-3.5 w-3.5" />
                New chat
              </Button>
            )}
          </div>
        </div>
      </CardHeader>
      <CardContent className="flex min-h-0 flex-1 flex-col pt-4">
        {hasMessages ? messagesList : emptyState}
        <div className="flex-shrink-0 space-y-2 pt-3">
          {inputBar}
          {hasMessages && (
            <p className="text-center text-xs text-muted-foreground">Always review the accuracy of responses.</p>
          )}
        </div>
      </CardContent>
    </Card>
  );
}
