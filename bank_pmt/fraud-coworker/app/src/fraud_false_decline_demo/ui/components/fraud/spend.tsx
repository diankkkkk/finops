// AI spend in the dock (G9): the kit BudgetTile from /api/spend, one compact line under it, and a request for more tokens when
// the person is at the limit (issue #82). The limit, its window, the agent's runs and the metering source sit behind
// "Show data sources". The personal tile says the CHAT stopped; the agent's own run has its own line.
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { Revealed, useReveal } from "@/components/fraud/reveal";
import { BudgetTile, Button, fmtTokens } from "@/components/shell";
import { BusyLine } from "@/components/fraud/parts";
import { money } from "@/lib/contract";
import type { SpendOperator, SpendOut } from "@/lib/api";
import { useGetSpend } from "@/lib/api";
import { type Budget, getBudget, requestBudget } from "@/lib/budget";

export const HALT_CHAT =
  "Your chat stopped at today's AI budget, which resets at 00:00 UTC. Genie still answers.";
// The input placeholder stays short. The reason is a value the dock renders above the input (haltReason).
export const HALT_PLACEHOLDER = "Chat paused until 00:00 UTC";
export const REQUEST_LABEL = "Request more tokens";
export const REQUEST_WAITING = "Your request is waiting for an approver.";
export const REQUEST_OPTIONS = [100_000, 250_000, 500_000] as const;

const OUTCOME: Record<string, string> = {
  drafted: "drafted a change for your approval",
  pending_approval: "waiting on your approval",
  no_change: "no change, so no model call",
  no_candidate: "no segment qualified",
  budget_spent: "stopped at its budget",
  copy_check_failed: "its draft failed the copy check",
  arguments_rejected: "a tool call was refused",
  approved: "its change was approved",
  superseded: "replaced by a newer draft",
};

/** A token ceiling in words: 200000 is "200K", 400000 is "400K", 2000000 is "2M". */
export function limitWords(n: number): string {
  if (n >= 1_000_000 && n % 1_000_000 === 0) return `${n / 1_000_000}M`;
  return n >= 1000 && n % 1000 === 0 ? `${n / 1000}K` : n.toLocaleString("en-US");
}

/** The person has spent today's ceiling, so the chat is halted. */
export function overLimit(s: SpendOut | undefined): boolean {
  return Boolean(s && s.you.ceiling > 0 && s.you.tokens >= s.you.ceiling);
}

/** The reason the dock shows above its input while the person is at the limit, or null. */
export function haltReason(s: SpendOut | undefined, budget?: Budget): string | null {
  if (!overLimit(s)) return null;
  // Short: the tile already says the chat stopped (haltText); this line sits above the input (kit AgentDock notice).
  return budget?.pending ? `${HALT_PLACEHOLDER}. ${REQUEST_WAITING}` : HALT_PLACEHOLDER;
}

/** The spend, polled like the dock. Shared by the dock and the chat, so both halt together. */
export function useAiSpend(): SpendOut | undefined {
  const q = useGetSpend({ query: { select: (r: { data: SpendOut }) => r.data, refetchInterval: 30_000 } });
  return q.data;
}

/** The person's own budget and request, polled like the spend. */
export function useBudget(): Budget | undefined {
  const q = useQuery({ queryKey: ["/api/budget"], queryFn: getBudget, refetchInterval: 30_000 });
  return q.data;
}

function agentLine(s: SpendOut): string | null {
  if (s.agent_run_state === "queued" || s.agent_run_state === "running") {
    return `The agent's run is ${s.agent_run_state}. Its tokens show when it ends.`;
  }
  if (s.agent) {
    const why = s.agent_run_outcome ? ` (${OUTCOME[s.agent_run_outcome] ?? s.agent_run_outcome.replace(/_/g, " ")})` : "";
    return `The agent's last run: ${fmtTokens(s.agent.tokens)} tokens${why}.`;
  }
  if (s.agent_run_id) return "The agent's last run ended without a result line, so its tokens are not reported.";
  return null;
}

/** Asks for more tokens today, with a reason. A pending request is shown, not asked for twice. */
function RequestMore({ open, onClose }: { open: boolean; onClose: () => void }) {
  const queryClient = useQueryClient();
  const [tokens, setTokens] = useState<number>(REQUEST_OPTIONS[0]);
  const [reason, setReason] = useState("");
  const send = useMutation({
    mutationFn: () => requestBudget(tokens, reason.trim()),
    onSuccess: () => {
      setReason("");
      onClose();
      void queryClient.invalidateQueries({ queryKey: ["/api/budget"] });
    },
  });
  if (!open) return null;
  const valid = reason.trim().length >= 3;
  return (
    <form className="ffd-spend-request" data-testid="spend-request"
          onSubmit={(e) => {
            e.preventDefault();
            // Enter submits implicitly even while the button is disabled, so a pending request blocks a second one here.
            if (!valid || send.isPending) return;
            send.mutate();
          }}>
      <label className="ffd-quiet">
        More tokens
        <select value={tokens} onChange={(e) => setTokens(Number(e.target.value))} aria-label="Tokens to ask for">
          {REQUEST_OPTIONS.map((n) => <option key={n} value={n}>{limitWords(n)}</option>)}
        </select>
      </label>
      <label className="ffd-quiet">
        Reason
        <input value={reason} onChange={(e) => setReason(e.target.value)} maxLength={500} aria-label="Reason for the request" />
      </label>
      <Button tone="secondary" disabled={!valid} busy={send.isPending} busyLabel="Sending..." onClick={() => { if (valid && !send.isPending) send.mutate(); }}>Send request</Button>
      {send.isPending ? <BusyLine>Sending your request to the budget admins.</BusyLine> : null}
      <button type="button" onClick={onClose}>Cancel</button>
      {send.isError ? <p role="alert" className="ffd-quiet">The request was not sent. Try again.</p> : null}
    </form>
  );
}

function Tile({ label, s, halted, meteredBy, onRequest }: {
  label: string; s: SpendOperator; halted: boolean; meteredBy?: string; onRequest?: () => void;
}) {
  const usd = s.usd ?? undefined;
  if (!halted) {
    // Under the limit: one dim line and a thin bar, as the disputes dock shows its spend (Spencer 10/26, "still quite
    // dense"). The kit's card comes back at the limit, where it carries the request action.
    const pct = s.ceiling ? Math.min(100, (100 * s.tokens) / s.ceiling) : 0;
    return (
      <div className="dc-dock-spend ffd-spend-compact" data-usd={usd === undefined ? "none" : "present"} data-testid="budget-tile"
           data-halted="false">
        <span className="dc-dock-spend-line">
          {label}{usd !== undefined ? ` ${money(usd, "USD", 2)}` : ""}
          <span className="dc-dock-spend-tok"> · {fmtTokens(s.tokens)} / {limitWords(s.ceiling)} tokens</span>
          {meteredBy ? <span className="dc-dock-spend-tok"> · metered by {meteredBy}</span> : null}
        </span>
        <span className="dc-budget-track"><span className="dc-budget-fill" data-halted="false" style={{ width: `${pct}%` }} /></span>
      </div>
    );
  }
  return (
    // coworker-ds BudgetTile prints a dollar line even without a figure ($0.00); hide it when there is none.
    <div className="ffd-spend" data-usd={usd === undefined ? "none" : "present"} data-testid="budget-tile" data-halted={halted ? "true" : "false"}>
      <BudgetTile label={label} spentTokens={s.tokens} budgetTokens={s.ceiling} spentUsd={usd}
                  halted={halted} meteredBy={meteredBy} haltText={HALT_CHAT}
                  action={halted && onRequest ? { label: REQUEST_LABEL, onClick: onRequest } : undefined} />
    </div>
  );
}

export function SpendTiles() {
  const revealed = useReveal();
  const s = useAiSpend();
  const budget = useBudget();
  const [asking, setAsking] = useState(false);
  if (!s) return null;
  const halted = overLimit(s);
  const pending = budget?.pending ?? null;
  const spentRun = s.agent_spent && s.agent_spent_run_id !== s.agent_run_id ? s.agent_spent : null;
  const line = agentLine(s);
  // One tile and one compact line, so the dock stays above the fold at 1440. Everything that explains the limit sits behind
  // Show data sources.
  return (
    <div className="ffd-spend-row" data-testid="spend">
      <Tile label="AI use" s={s.you} halted={halted} meteredBy={revealed ? s.source : undefined}
            onRequest={pending ? undefined : () => setAsking(true)} />
      {pending ? <p className="ffd-quiet" data-testid="spend-request-pending">{REQUEST_WAITING}</p> : null}
      <RequestMore open={asking && halted && !pending} onClose={() => setAsking(false)} />
      <Revealed>
        <div className="ffd-spend-details" data-testid="spend-details">
          <p className="ffd-quiet ffd-spend-limit" data-testid="spend-limit">
            Your limit is {limitWords(s.you.ceiling)} tokens today. At the limit, chat stops until 00:00 UTC. Genie still answers.
          </p>
          {line ? (
            <p className="ffd-quiet ffd-spend-agent" data-testid="spend-agent">
              {line}
              {s.agent_run_id ? <span className="dc-mono"> (run {s.agent_run_id})</span> : null}
            </p>
          ) : null}
          {s.agent ? (
            <p className="ffd-quiet ffd-spend-agent-limit" data-testid="spend-agent-limit">
              The agent's limit is {limitWords(s.agent.ceiling)} tokens per run. At the limit it stops and drafts nothing.
            </p>
          ) : null}
          {spentRun ? (
            <p className="ffd-quiet ffd-spend-agent-spent" data-testid="spend-agent-spent">
              Last run that spent: {fmtTokens(spentRun.tokens)} tokens
              {s.agent_spent_run_id ? <span className="dc-mono"> (run {s.agent_spent_run_id})</span> : null}.
            </p>
          ) : null}
          <p className="ffd-quiet ffd-spend-sources" data-testid="spend-sources">
            All people today: {fmtTokens(s.app_total_tokens)} tokens
            {s.app_total_usd != null ? `, ${money(s.app_total_usd, "USD", 2)}` : ""}.{" "}
            Budget record: {s.persistence ?? "in process only"}.
            {s.usd_rate_source ? ` Dollars at ${s.usd_per_1k_tokens} per 1K tokens, from ${s.usd_rate_source}.` : ""}
          </p>
        </div>
      </Revealed>
    </div>
  );
}
