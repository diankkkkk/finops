// Analyst chat (G3): Claude through AI Gateway with read tools and no write tool. The backend checks every number in
// an answer against the tool results of that question (a figure rounded the way the screen prints it passes); an
// answer naming any other number is not shown. Each number's tool call and field, and every tool result, sit behind
// "Show data sources". Each question carries the screen it was asked from (route, authorization, proposal) as ids.
import { useRouterState } from "@tanstack/react-router";
import { Button } from "@/components/shell";
import type { FormEvent } from "react";
import { useState } from "react";

import { SYNTHETIC_NOTE } from "@/components/fraud/ask";
import { Slot } from "@/components/fraud/parts";
import { Revealed, Source } from "@/components/fraud/reveal";
import { HALT_CHAT, overLimit, useAiSpend } from "@/components/fraud/spend";
import type { ChatAnswerOut, ChatSuggestionsOut, ChatToolCallOut, ChatTurnIn } from "@/lib/api";
import { ApiError, useAnalystChat, useChatSuggestions } from "@/lib/api";
import selector from "@/lib/selector";
import { chatContext } from "@/lib/shell-api";

export const CHAT_ERROR = "The chat did not answer. Try again, or ask the Genie space above.";

/** The backend's 429 `budget_spent` reason, when a send was refused over the ceiling; otherwise undefined. */
export function refusalReason(error: unknown): string | undefined {
  if (!(error instanceof ApiError) || error.status !== 429) return undefined;
  const body = error.body as { detail?: unknown } | null;
  return typeof body?.detail === "string" ? body.detail : HALT_CHAT;
}
export const TOOL_WORDS: Record<string, string> = {
  ask_genie: "Genie space, as you",
  read_gate_rows: "T4 gate record",
  read_scored_response: "Scored response",
  find_authorization: "Feed run and injector pick",
  read_proposal: "Proposal",
  read_routing: "Routing",
  read_comparison: "Comparison",
  read_cases: "Cases like it",
  read_queue: "Queue",
};

export function ChatPanel() {
  const { data: chat } = useChatSuggestions(selector<ChatSuggestionsOut>());
  const [question, setQuestion] = useState("");
  const [turns, setTurns] = useState<ChatAnswerOut[]>([]);
  const pathname = useRouterState({ select: (s) => s.location.pathname });
  const send = useAnalystChat({
    mutation: { onSuccess: (r) => { setTurns((t) => [...t, r.data]); setQuestion(""); } },
  });
  // Over today's budget the chat is paused in the panel itself, with the reason; the backend refuses the send too (429).
  const halted = overLimit(useAiSpend());
  const reason = refusalReason(send.error);

  const ask = (q: string) => {
    const text = q.trim();
    if (!text || send.isPending || halted) return;
    setQuestion(text);
    // Earlier turns go back as text only. They are not a source: the model calls its tools again.
    const history: ChatTurnIn[] = turns
      .filter((t) => t.source !== "no answer")
      .flatMap((t) => [{ role: "user", content: t.question }, { role: "assistant", content: t.text }]);
    send.mutate({ data: { question: text, history, context: chatContext(pathname) }, params: {} });
  };
  const onSubmit = (e: FormEvent) => {
    e.preventDefault();
    ask(question);
  };

  return (
    <section className="ffd-card ffd-ask ffd-chat" data-testid="chat-panel" aria-label="Analyst chat">
      <div className="ffd-ask-head">
        <h2 className="ffd-h2">Analyst chat</h2>
      </div>
      <p className="ffd-quiet">
        Answers from read-only tools over this demo. It cannot change routing.
      </p>

      <div className="ffd-chat-turns" data-testid="chat-turns">
        {turns.map((t, i) => <Turn key={i} t={t} />)}
      </div>

      <div className="ffd-ask-sugg">
        {(chat?.suggestions ?? []).map((s) => (
          <Button key={s} tone="secondary" onClick={() => ask(s)} disabled={send.isPending || halted} data-testid="chat-suggestion">
            {s}
          </Button>
        ))}
      </div>

      {halted ? <p className="ffd-quiet" role="status" data-testid="chat-halted">{HALT_CHAT}</p> : null}
      <form className="ffd-ask-form" onSubmit={onSubmit}>
        <input className="ffd-ask-input" value={question} onChange={(e) => setQuestion(e.target.value)}
               placeholder="Ask about the gate record, a decline, or chargebacks"
               aria-label="Your chat question" data-testid="chat-input" disabled={halted} />
        <Button tone="secondary" onClick={() => ask(question)} busy={send.isPending} busyLabel="Sending..." disabled={halted || !question.trim()} data-testid="chat-send">Send</Button>
      </form>

      {send.isPending ? <Slot height={96} label="Reading the demo data" /> : null}
      {send.isError ? <div className="ffd-loadfail ffd-ask-error" role="alert" data-testid="chat-error">{reason ?? CHAT_ERROR}</div> : null}
    </section>
  );
}

function Turn({ t }: { t: ChatAnswerOut }) {
  return (
    <div className="ffd-ask-answer" data-testid="chat-turn" data-source={t.source} data-refused={t.refused ? "true" : "false"}>
      <div className="ffd-lead" data-testid="chat-question">{t.question}</div>
      {t.refused ? <span className="ffd-mode dc-mono" data-testid="chat-refused">refused</span> : null}
      <p className="ffd-ask-text" data-testid="chat-text">
        {t.text}
        {t.source === "mock fixture" ? <>{" "}<span className="ffd-mode dc-mono" data-testid="chat-mock">mock numbers</span></> : null}
      </p>
      {t.synthetic_data ? <p className="ffd-quiet">{SYNTHETIC_NOTE}</p> : null}
      <Source source="AI Gateway" object={t.model ?? "model"}
              detail={`${t.tool_calls.length} read tool call${t.tool_calls.length === 1 ? "" : "s"}. Every number was checked against their results.${t.source === "mock fixture" ? " A recorded answer in this build." : ""}`} />
      <Revealed>
        {t.citations.length ? (
          <table className="ffd-table ffd-note-cites" data-testid="chat-cites">
            <thead><tr><th>Number</th><th>Tool</th><th>Field</th></tr></thead>
            <tbody>
              {t.citations.map((c) => (
                <tr key={c.number}>
                  <td className="dc-mono">{c.number}</td><td>{TOOL_WORDS[c.tool] ?? c.tool}</td><td className="dc-mono">{c.field}</td>
                </tr>
              ))}
            </tbody>
          </table>
        ) : null}
        {t.rejected_numbers.length ? (
          <p className="ffd-quiet" data-testid="chat-rejected">
            No tool returned: <span className="dc-mono">{t.rejected_numbers.join(", ")}</span>.
          </p>
        ) : null}
        {t.tool_calls.map((c) => <Call key={c.call_id} c={c} />)}
      </Revealed>
    </div>
  );
}

function Call({ c }: { c: ChatToolCallOut }) {
  return (
    <div className="ffd-ask-sql" data-testid="chat-call" data-tool={c.name}>
      <div className="ffd-lead">{TOOL_WORDS[c.name] ?? c.name}{c.ok ? "" : ", failed"}</div>
      <p className="ffd-quiet dc-mono">{c.name}({JSON.stringify(c.arguments)}) from {c.source}</p>
      <pre className="dc-mono ffd-chat-result">{JSON.stringify(c.result, null, 1)}</pre>
    </div>
  );
}
