// "Explain this decline" (G2): a short case note from AI Gateway on this authorization's scored response only.
// The backend checks every number in the note against the response. A note naming any other number is not shown;
// the response-only text stands in. Each number's response field sits behind "Show data sources".
import { Button } from "@/components/shell";
import { useState } from "react";

import { SYNTHETIC_NOTE } from "@/components/fraud/ask";
import { Slot } from "@/components/fraud/parts";
import { Revealed, Source } from "@/components/fraud/reveal";
import type { CaseNoteOut } from "@/lib/api";
import { useExplainDecline } from "@/lib/api";

export const NOTE_ERROR = "The case note did not load. The scores above are the response.";
export const NOTE_FALLBACK: Record<NonNullable<CaseNoteOut["fallback_reason"]>, string> = {
  rejected: "The note named a number or vendor the response lacks. Showing the response only.",
  model_error: "The model did not answer. Showing the response only.",
  no_recording: "No recorded note for this authorization in this build. Showing the response only.",
  budget_spent: "Your model budget is spent, so no note was drafted. Showing the response only.",
};
const TITLE: Record<string, string> = {
  decline: "Explain this decline",
  review: "Explain this review",
  approve: "Explain this approval",
};

export function NotePanel({ id, recommendation }: { id: number; recommendation: string }) {
  const [asked, setAsked] = useState(false);
  const note = useExplainDecline({ params: { authorization_id: id }, query: { enabled: asked, select: (r) => r.data } });

  return (
    <section className="ffd-card ffd-note" data-testid="note-panel" aria-label={TITLE[recommendation]}>
      <div className="ffd-note-head">
        <h2 className="ffd-h2">{TITLE[recommendation]}</h2>
        {!asked ? <Button tone="secondary" onClick={() => setAsked(true)} data-testid="note-ask">Write the case note</Button> : null}
      </div>
      <p className="ffd-quiet">Drafted from this authorization's scored response only. It changes nothing.</p>
      {note.isFetching ? <Slot height={96} label="Writing the case note" /> : null}
      {note.isError ? <div className="ffd-loadfail" role="alert" data-testid="note-error">{NOTE_ERROR}</div> : null}
      {note.data && !note.isFetching ? <Note n={note.data} /> : null}
    </section>
  );
}

function Note({ n }: { n: CaseNoteOut }) {
  const fallback = n.source === "response only";
  return (
    <div className="ffd-note-body" data-testid="note" data-source={n.source}>
      {n.fallback_reason ? <p className="ffd-quiet" data-testid="note-fallback">{NOTE_FALLBACK[n.fallback_reason]}</p> : null}
      <p className="ffd-note-text" data-testid="note-text">
        {n.text}
        {n.source === "mock fixture" ? <>{" "}<span className="ffd-mode dc-mono" data-testid="note-mock">mock numbers</span></> : null}
      </p>
      <p className="ffd-quiet">{SYNTHETIC_NOTE}</p>
      {fallback
        ? <Source source="Model Serving" object="the scored response"
                  detail="Fixed words around the response fields. No model wrote this." />
        : <Source source="AI Gateway" object={n.model ?? "model"}
                  detail={`The prompt was this authorization's scored response, in plain words, and nothing else. Every number and name was checked against it.${n.source === "mock fixture" ? " A recorded note in this build." : ""}`} />}
      <Revealed>
        <table className="ffd-table ffd-note-cites" data-testid="note-cites">
          <thead><tr><th>Number</th><th>Response field</th></tr></thead>
          <tbody>
            {n.citations.map((c) => <tr key={c.number}><td className="dc-mono">{c.number}</td><td className="dc-mono">{c.field}</td></tr>)}
          </tbody>
        </table>
        {n.rejected_numbers.length ? (
          <p className="ffd-quiet" data-testid="note-rejected">
            Not in the response: <span className="dc-mono">{n.rejected_numbers.join(", ")}</span>.
          </p>
        ) : null}
      </Revealed>
    </div>
  );
}
