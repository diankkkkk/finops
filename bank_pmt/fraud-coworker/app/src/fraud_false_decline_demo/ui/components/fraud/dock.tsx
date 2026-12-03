// The portfolio agent in the kit's coworker dock, on every screen (gate 3 CS-2, CS-3). It makes the business case from
// facts: what it watches, who is hurt, the change it drafted, the money, and the ask, with one primary action. Each
// sentence names its source behind "Show data sources". Questions typed into the dock stream from the kit's agent
// console (/api/console/ask): plan steps as the tools run, the answer in order, and a number check on the backend.
// The ghost text is the screen's own pool, then the model's fill under a deadline (the kit AgentDock's `complete`).
import { useNavigate, useRouterState } from "@tanstack/react-router";
import { useState } from "react";

import { InlineSlot } from "@/components/fraud/parts";
import { useReveal } from "@/components/fraud/reveal";
import { SpendTiles, haltReason, overLimit, useAiSpend } from "@/components/fraud/spend";
import { AgentDock, ModeSwitch, Region } from "@/components/shell";
import type { DockMessage, ModeOption } from "@/components/shell";
import { DISCLAIMER, money } from "@/lib/contract";
import { chatContext, pendingProposal, useStandup } from "@/lib/shell-api";
import type { StandupLine } from "@/lib/shell-api";
import type { ChatContext, ProposalsOut } from "@/lib/api";
import { useListProposals } from "@/lib/api";
import selector from "@/lib/selector";
import { useAgentConsole } from "@databricks/fins-coworker-ui/agentConsole";

export const MODES: ModeOption[] = [
  { value: "advise", label: "Advise", caption: "Explains and recommends. Never drafts a change." },
  {
    value: "draft",
    label: "Draft for approval",
    caption: "Drafts a routing change when a segment qualifies. It waits for your approval.",
  },
];

// The six Genie questions the close runs, word for word (COPY-REQUESTS.md CR-15). Each is a trusted sample question in
// the space, so the answer runs the trusted SQL. They are offered as ghost text, never sent on their own.
export const CLOSE_QUESTIONS = [
  "Which score source over-declines which customers?",
  "What changed in routing, and who approved it?",
  "How many good customers did the approved change stop declining, and did we still catch the fraud?",
  "Did fraud catch hold for the hero cohort when the issuer model decides?",
  "How much interchange revenue does the approved change keep?",
  "How has the false decline rate for the hero cohort trended week by week?",
];

// The read tools in the words the screen uses. The console shows these as the agent's plan steps.
export const TOOL_LABELS: Record<string, string> = {
  find_authorization: "Finding the authorization",
  read_scored_response: "Reading the scored response",
  read_proposal: "Reading the proposal",
  read_routing: "Reading the live routing",
  read_comparison: "Reading the comparison",
  read_cases: "Reading cases like it",
  read_queue: "Reading what waits on you",
  read_gate_rows: "Reading the T4 gate record",
  ask_genie: "Asking the Genie space",
};

const MODE_KEY = "ffd-agent-mode";
const CASE_KINDS = new Set(["proposal", "money", "ask"]);

function readMode(): string {
  try {
    return window.localStorage.getItem(MODE_KEY) ?? "draft";
  } catch {
    return "draft";
  }
}

// The ghost pool: what this screen can be asked, in the analyst's words, then the six close questions. The first item is
// the empty box's suggestion, so it leads with what the screen is about.
export function ghostPool(screen: ChatContext, pending: boolean): string[] {
  const out: string[] = [];
  if (screen.authorization_id != null) out.push(`Why was authorization ${screen.authorization_id} declined?`);
  if (pending) out.push("Which segments would the pending change move to the issuer model?");
  if (pending) out.push("What would the pending change do to false declines?");
  return [...out, ...CLOSE_QUESTIONS];
}

function lineBody(l: StandupLine, showSources: boolean) {
  return (
    <>
      {l.text}
      {showSources ? <span className="ffd-dock-src dc-mono" data-testid="dock-source"> from {l.source}</span> : null}
    </>
  );
}

export function FraudDock() {
  const showSources = useReveal();
  const [mode, setMode] = useState(readMode);
  const navigate = useNavigate();
  const pathname = useRouterState({ select: (s) => s.location.pathname });
  const standup = useStandup((n) => money(n, "USD", 0));
  const proposals = useListProposals(selector<ProposalsOut>());
  const pending = pendingProposal(proposals.data);
  // The Proposals screen shows the first proposal, so that is the one the question is about.
  const proposalId = proposals.data?.proposals[0]?.proposal_id ?? null;
  const screen = chatContext(pathname, proposalId);
  const agent = useAgentConsole({
    askUrl: "/api/console/ask",
    ghostUrl: "/api/console/ghost",
    context: screen,
    toolLabels: TOOL_LABELS,
    onProposal: () => navigate({ to: "/proposals" }),
  });
  const spend = useAiSpend();
  const halted = overLimit(spend);

  const lines = (standup.data?.lines ?? []).filter((l) => mode === "draft" || !CASE_KINDS.has(l.kind ?? ""));
  const messages: DockMessage[] = lines.map((l, i) => ({
    id: `brief-${i}`,
    actor: "agent",
    title: i === 0 ? "Portfolio agent" : undefined,
    body: <span data-testid="dock-line" data-kind={l.kind}>{lineBody(l, showSources)}</span>,
    action: l.kind === "ask" && pending && mode === "draft"
      ? { label: "Review proposal", onClick: () => navigate({ to: "/proposals" }) }
      : undefined,
  }));
  for (const m of agent.messages) {
    messages.push(
      m.actor === "agent" && m.body
        ? { ...m, body: <span data-testid="dock-answer">{m.body}</span> }
        : m,
    );
  }
  const pool = ghostPool(screen, Boolean(pending));

  const choose = (v: string) => {
    setMode(v);
    try {
      window.localStorage.setItem(MODE_KEY, v);
    } catch {
      // private mode: the choice lasts for this page only
    }
  };
  const status = !standup.data ? "Reading the desk." : pending ? "1 change waiting for approval." : "Nothing waiting on you.";

  return (
    <Region id="fraud.agent-dock" className="ffd-dock-region">
      <div data-testid="agent-dock" className="ffd-dock-wrap">
        <AgentDock
          title="Portfolio agent"
          online={Boolean(standup.data)}
          subtitle={
            <div className="ffd-dock-sub">
              {standup.data ? <span data-testid="agent-dock-status">{status}</span> : <InlineSlot width={150} label="Reading the desk" />}
              <ModeSwitch label="How the agent works" modes={MODES} value={mode} onChange={choose} />
            </div>
          }
          messages={messages}
          placeholder="Ask about a segment or a decline"
          notice={haltReason(spend) ?? undefined}
          onSend={agent.send}
          sendDisabled={agent.busy || halted}
          complete={{ pool, fill: agent.ghostFill }}
          footer={
            <>
              {standup.basis === "derived" && showSources ? (
                <p className="ffd-quiet" data-testid="dock-basis">Built from the feed and the proposal. The agent brief service is not connected.</p>
              ) : null}
              <SpendTiles />
              <p className="dc-disclaimer ffd-dock-disclaimer" data-testid="disclaimer">{DISCLAIMER}</p>
            </>
          }
        />
      </div>
    </Region>
  );
}
