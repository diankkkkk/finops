// The fraud app's extensions into the kit's coworker shell (fins-coworker-kit/ui): one per surface, each
// placed in one of the kit's required regions and tagged with the coworker stage it serves.
import type { CoworkerStage, ShellRegion } from "@databricks/fins-coworker-ui";
import { requiredRegions, validateShellExtension } from "@databricks/fins-coworker-ui";

export interface FraudExtension {
  id: string;
  region: ShellRegion;
  stage: CoworkerStage;
  /** What the surface shows, in desk words. */
  label: string;
}

export const FRAUD_EXTENSIONS: readonly FraudExtension[] = [
  { id: "fraud.waiting-queue", region: "case-workspace", stage: "intake", label: "Waiting on you" },
  { id: "fraud.feed", region: "case-workspace", stage: "intake", label: "Authorization feed" },
  { id: "fraud.agent-dock", region: "coworker-dock", stage: "recommendation", label: "The portfolio agent" },
  { id: "fraud.authorization-detail", region: "evidence-view", stage: "evidence", label: "One authorization" },
  { id: "fraud.comparison", region: "evidence-view", stage: "evidence", label: "Sources by segment" },
  { id: "fraud.agent-run", region: "case-workspace", stage: "recommendation", label: "The agent's run" },
  { id: "fraud.proposal", region: "case-workspace", stage: "recommendation", label: "The agent's proposal" },
  { id: "fraud.checkpoint", region: "approval-interrupt", stage: "approval", label: "Approve or override" },
  { id: "fraud.record", region: "decision-record", stage: "execution", label: "The record" },
  { id: "fraud.dossier", region: "decision-record", stage: "reconstruction", label: "Reconstruct the change" },
  { id: "fraud.dossier-history", region: "decision-record", stage: "reconstruction", label: "Earlier changes" },
  { id: "fraud.auditor-verify", region: "decision-record", stage: "reconstruction", label: "Verify as auditor" },
] as const;

export const EXTENSION_BY_ID: Record<string, FraudExtension> = Object.fromEntries(FRAUD_EXTENSIONS.map((e) => [e.id, e]));

/** Every problem the kit contract reports, per extension, plus any required region left empty. */
export function shellProblems(extensions: readonly FraudExtension[] = FRAUD_EXTENSIONS): string[] {
  const problems = extensions.flatMap((e) => validateShellExtension(e).map((p) => `${e.id}: ${p}`));
  for (const r of requiredRegions) {
    if (!extensions.some((e) => e.region === r)) problems.push(`region ${r} has no extension`);
  }
  return problems;
}
