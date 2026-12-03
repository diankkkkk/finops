import type { AssumptionCategory } from "@/lib/fpa-api";

/** Stages in strict approval order (demo — not tied to Databricks IdP). */
export const APPROVAL_STAGE_IDS = [
  "macro",
  "balance",
  "treasury",
  "loss",
  "fpa",
  "cfo",
] as const;

export type ApprovalStageId = (typeof APPROVAL_STAGE_IDS)[number];

export type PersonaDefinition = {
  id: ApprovalStageId;
  /** Nav / toggle label */
  label: string;
  /** What they own in the story */
  role: string;
  displayName: string;
  title: string;
  /** Pre-filled when locking an assumption in this view */
  defaultActor: string;
  /** Assumption list filter; "all" = every category */
  category: AssumptionCategory | "all";
  /** Shown in UI when category is Portfolio (Balance lens) */
  categoryLabel: string;
};

export const PERSONAS: PersonaDefinition[] = [
  {
    id: "macro",
    label: "Macro",
    role: "Economic & rates narrative",
    displayName: "Jordan Lee",
    title: "Head of Economic Research",
    defaultActor: "Jordan Lee — Head of Economic Research",
    category: "Macro",
    categoryLabel: "Macro",
  },
  {
    id: "balance",
    label: "Balance",
    role: "Balance sheet & portfolio",
    displayName: "Priya Shah",
    title: "Director, Balance Sheet & ALM",
    defaultActor: "Priya Shah — Director, Balance Sheet & ALM",
    category: "Portfolio",
    categoryLabel: "Balance (Portfolio)",
  },
  {
    id: "treasury",
    label: "Treasury",
    role: "FTP, liquidity, funding",
    displayName: "Marcus Chen",
    title: "Head of Treasury",
    defaultActor: "Marcus Chen — Head of Treasury",
    category: "Treasury",
    categoryLabel: "Treasury",
  },
  {
    id: "loss",
    label: "Loss",
    role: "Provision & credit loss",
    displayName: "Elena Ruiz",
    title: "Chief Credit Risk Officer",
    defaultActor: "Elena Ruiz — Chief Credit Risk Officer",
    category: "Loss",
    categoryLabel: "Loss",
  },
  {
    id: "fpa",
    label: "FP&A",
    role: "Reconciliation & pack",
    displayName: "Alex Morgan",
    title: "Director, Group FP&A",
    defaultActor: "Alex Morgan — Director, Group FP&A",
    category: "all",
    categoryLabel: "All categories",
  },
  {
    id: "cfo",
    label: "CFO",
    role: "Final sign-off",
    displayName: "Sam Okonkwo",
    title: "CFO, Consumer Banking",
    defaultActor: "Sam Okonkwo — CFO, Consumer Banking",
    category: "all",
    categoryLabel: "All categories",
  },
];

export const PERSONA_BY_ID: Record<ApprovalStageId, PersonaDefinition> = Object.fromEntries(
  PERSONAS.map((p) => [p.id, p]),
) as Record<ApprovalStageId, PersonaDefinition>;
