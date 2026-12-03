// "Ask about this" (G1): questions go to the Genie space as the signed-in user, through the backend.
// The panel prints Genie's text as returned and adds no figures of its own. The SQL Genie ran and the
// rows it got sit behind "Show data sources". Mock mode serves a recorded answer and says so.
import { Button } from "@/components/shell";
import type { FormEvent } from "react";
import { useState } from "react";

import { Slot } from "@/components/fraud/parts";
import { Revealed, Source } from "@/components/fraud/reveal";
import type { GenieAnswerOut, GenieQueryOut, GenieSpaceOut } from "@/lib/api";
import { useAskGenie, useGenieSpace } from "@/lib/api";
import selector from "@/lib/selector";

export const ASK_ERROR = "Genie could not answer that. Try again, or open the full space.";
export const SYNTHETIC_NOTE = "Synthetic data. The vendor scores are simulated.";

export function AskPanel() {
  const { data: space } = useGenieSpace(selector<GenieSpaceOut>());
  const [question, setQuestion] = useState("");
  const [conversation, setConversation] = useState<string | null>(null);
  const ask = useAskGenie({ mutation: { onSuccess: (r) => setConversation(r.data.conversation_id) } });
  const answer = ask.data?.data;

  const send = (q: string) => {
    const text = q.trim();
    if (!text || ask.isPending) return;
    setQuestion(text);
    ask.mutate({ question: text, conversation_id: conversation });
  };
  const onSubmit = (e: FormEvent) => {
    e.preventDefault();
    send(question);
  };
  const suggestions = answer?.suggested_questions.length ? answer.suggested_questions : space?.suggestions ?? [];

  return (
    <section className="ffd-card ffd-ask" data-testid="ask-panel" aria-label="Ask about this">
      <div className="ffd-ask-head">
        <h2 className="ffd-h2">Ask about this</h2>
        {space ? (
          <a className="ffd-ask-link" href={space.space_url} target="_blank" rel="noreferrer" data-testid="ask-space-link">
            Open the full space
          </a>
        ) : null}
      </div>
      <p className="ffd-quiet">Questions run in the Genie space under your access. It reads and changes nothing.</p>

      <div className="ffd-ask-sugg">
        {suggestions.map((s) => (
          <Button key={s} tone="secondary" onClick={() => send(s)} disabled={ask.isPending} data-testid="ask-suggestion">
            {s}
          </Button>
        ))}
      </div>

      <form className="ffd-ask-form" onSubmit={onSubmit}>
        <input className="ffd-ask-input" value={question} onChange={(e) => setQuestion(e.target.value)}
               placeholder="Ask about chargebacks or score sources" aria-label="Your question" data-testid="ask-input" />
        <Button tone="secondary" onClick={() => send(question)} busy={ask.isPending} busyLabel="Asking..." disabled={!question.trim()} data-testid="ask-send">Ask</Button>
      </form>

      {ask.isPending ? <Slot height={96} label="Genie is answering" /> : null}
      {ask.isError ? <div className="ffd-loadfail ffd-ask-error" role="alert" data-testid="ask-error">{ASK_ERROR}</div> : null}
      {answer && !ask.isPending && !ask.isError ? <Answer a={answer} /> : null}
    </section>
  );
}

function Answer({ a }: { a: GenieAnswerOut }) {
  return (
    <div className="ffd-ask-answer" data-testid="ask-answer" data-source={a.source}>
      <p className="ffd-ask-text">
        {a.text ?? "Genie returned no text."}
        {a.source === "mock fixture" ? <>{" "}<span className="ffd-mode dc-mono" data-testid="ask-mock">mock numbers</span></> : null}
      </p>
      <p className="ffd-quiet">{SYNTHETIC_NOTE}</p>
      <Source source="Genie" object={`space ${a.space_id}`} asset={{ kind: "genie" }}
              detail={`Genie wrote the SQL and ran it on the space's warehouse as you.${a.source === "mock fixture" ? " A recorded answer in this build." : ""}`} />
      <Revealed>
        {a.queries.map((q, i) => <Query key={i} q={q} />)}
      </Revealed>
    </div>
  );
}

function Query({ q }: { q: GenieQueryOut }) {
  return (
    <div className="ffd-ask-sql" data-testid="ask-sql">
      {q.title ? <div className="ffd-lead">{q.title}</div> : null}
      {q.description ? <p className="ffd-quiet">{q.description}</p> : null}
      <pre className="dc-mono">{q.sql}</pre>
      <table className="ffd-table" data-testid="ask-rows">
        <thead><tr>{q.columns.map((c) => <th key={c}>{c}</th>)}</tr></thead>
        <tbody>
          {q.rows.map((r, i) => <tr key={i}>{r.map((v, j) => <td key={j} className="dc-mono">{v ?? "null"}</td>)}</tr>)}
        </tbody>
      </table>
      <p className="ffd-quiet">{q.row_count} rows{q.truncated ? `, first ${q.rows.length} shown` : ""}.</p>
    </div>
  );
}
