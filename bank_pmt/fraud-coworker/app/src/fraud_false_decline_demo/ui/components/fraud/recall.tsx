// Per-analyst memory (coworker parity, 2026-11-13): one line from this analyst's own earlier decisions on the proposal's
// segments, read from GET /api/proposals/{id}/recall. Grounded only in recorded decisions: with none, nothing renders, so
// the coworker never claims to remember what it doesn't. Only the signed-in analyst's own rows are read.
import { useRecallForProposal } from "@/lib/api";

export function MemoryRecall({ proposalId }: { proposalId: string }) {
  const recall = useRecallForProposal({ params: { proposal_id: proposalId }, query: { select: (r) => r.data, staleTime: 60_000 } });
  const line = recall.data?.recall;
  if (!line) return null;
  return (
    <p className="ffd-sub ffd-recall" data-testid="memory-recall">
      {line} <span className="ffd-quiet">({recall.data?.label})</span>
    </p>
  );
}
