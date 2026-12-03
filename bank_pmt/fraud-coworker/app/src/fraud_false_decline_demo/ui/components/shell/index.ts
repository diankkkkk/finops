// The one import seam for the coworker shell. The components, regions and formatters come from the kit's ui package
// (@databricks/fins-coworker-ui, vendored at app/vendor/). The fraud app's region extensions are checked against the
// kit's contract in regions.ts.
export {
  AdminBudgets, AgentDock, AppShell, BudgetTile, Button, CHECK_TEXT, CheckpointCard, ConfirmDialog, ControlCluster, DEFAULT_MODES, Dossier,
  HaltBanner, IdentityChip, LiveTrace, ModeSwitch, PlanChecklist, RecordSpine, Spinner, WaitingQueue, XrayTag, checkText,
  REFRESH_LABEL, REFRESH_NOTE, SIGN_OUT_PATH, STALE_BANNER, isStaleScopes, refreshSignIn, RefreshSignInButton, StaleScopesBanner,
  signOutNav,
} from "@databricks/fins-coworker-ui/components";
export { SHELL_REGION, shellExtensions } from "@databricks/fins-coworker-ui/shell";
export { fmtTokens, fmtUsd } from "@databricks/fins-coworker-ui/format";
export type {
  AgentDockProps, AppShellProps, CheckpointCardProps, DockMessage, DossierProps, IdentityChipProps, ModeOption, PlanStep,
  QueueRow, RecordCheck, RecordRow, ShellNavItem, XrayTagProps,
} from "@databricks/fins-coworker-ui/components";
// The kit's loading standard (plan decision 19): one implementation for the page bar, the skeletons, the reveal and the
// cold-start status. Fraud composes these; it does not draw its own.
export {
  PageBar, Reveal, Skeleton, StagedStatus, STAGED_FAILED_TEXT, STAGE_TIMEOUT_MS, LOADING_DELAY_MS, SHIMMER_AFTER_MS, REVEAL_MS,
  useDelayedFlag,
} from "@databricks/fins-coworker-ui/components";
export type { StagedStage, StagedState } from "@databricks/fins-coworker-ui/components";
export { Region } from "./region";
export { EXTENSION_BY_ID, FRAUD_EXTENSIONS, shellProblems } from "./regions";
export type { FraudExtension } from "./regions";
