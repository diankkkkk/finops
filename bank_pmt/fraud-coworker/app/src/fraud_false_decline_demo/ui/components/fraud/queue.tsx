// Waiting on you (gate 3 CS-4): the agent's pending proposal and the flagged hero false declines, one action each,
// in the kit's WaitingQueue. Read from /api/queue under the user's own identity; while that route is not served,
// the same items are derived from the proposals and the feed, and the queue says so behind Show data sources.
import { useNavigate } from "@tanstack/react-router";

import { useReveal } from "@/components/fraud/reveal";
import { Slot } from "@/components/fraud/parts";
import { Region, WaitingQueue } from "@/components/shell";
import type { QueueRow } from "@/components/shell";
import { useQueue } from "@/lib/shell-api";

const KIND_WORDS: Record<string, string> = { proposal: "Routing change", false_decline: "Declined good customer" };

export function WaitingOnYou() {
  const navigate = useNavigate();
  const revealed = useReveal();
  const q = useQueue();
  const items = q.data?.items ?? [];
  const rows: QueueRow[] = items.map((it) => ({
    id: `${it.kind}-${it.id}`,
    group: it.kind === "proposal" ? "Needs your approval" : "Flagged by the agent",
    status: it.kind === "proposal" ? { label: "Waiting on you", tone: "waiting" } : { label: "Review", tone: "risk" },
    cells: {
      item: (
        <span className="ffd-queue-cell" data-testid={`queue-${it.kind}`}>
          <strong>{it.title}</strong>
          <span className="ffd-quiet"> {it.detail}</span>
          {revealed ? <span className="dc-mono ffd-quiet"> from {it.source}</span> : null}
        </span>
      ),
      kind: KIND_WORDS[it.kind] ?? it.kind,
      action: it.action.label,
    },
    onOpen: () => navigate({ to: it.action.to }),
  }));
  const proposals = items.filter((i) => i.kind === "proposal").length;
  const flagged = items.length - proposals;
  // No counts and no "nothing waiting" until the queue has answered (GAPS 2026-10-24 P1-2). A failed read says so.
  const loading = q.basis === "loading";
  const failed = !loading && q.data === null;
  return (
    <Region id="fraud.waiting-queue" className="ffd-queue-region">
      <div data-testid="waiting-queue" data-state={loading ? "loading" : failed ? "failed" : "answered"}>
        {loading ? (
          <>
            <p className="ffd-quiet" role="status">Checking what is waiting on you.</p>
            <Slot height={120} label="Checking what is waiting on you" />
          </>
        ) : (
          <WaitingQueue
            eyebrow="Waiting on you"
            summary={loading || failed ? [] : [{ value: proposals, label: proposals === 1 ? "change to approve" : "changes to approve" }, { value: flagged, label: "flagged declines" }]}
            columns={[
              { key: "item", label: "Item" },
              { key: "kind", label: "Type" },
              { key: "action", label: "Next step" },
            ]}
            rows={rows}
            empty={failed ? "The queue service did not answer." : "Nothing is waiting on you."}
          />
        )}
        {revealed && q.basis === "derived" && q.data ? (
          <p className="ffd-quiet" data-testid="queue-basis">Built from the proposals and the feed. The queue service did not answer.</p>
        ) : null}
      </div>
    </Region>
  );
}
