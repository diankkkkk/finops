// Types for the kit's framework-neutral shell contract (~/pnl/fins-coworker-kit/ui/src/index.js).
declare module "@databricks/fins-coworker-ui" {
  export type CoworkerStage = "intake" | "evidence" | "recommendation" | "approval" | "execution" | "reconstruction";
  export type ShellRegion = "case-workspace" | "coworker-dock" | "evidence-view" | "approval-interrupt" | "decision-record";
  export const coworkerStages: readonly CoworkerStage[];
  export const requiredRegions: readonly ShellRegion[];
  export function validateShellExtension(extension: unknown): string[];
}
