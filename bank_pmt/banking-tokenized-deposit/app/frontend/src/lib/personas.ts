import {
  Landmark,
  ShieldAlert,
  GitCompareArrows,
  Coins,
} from "lucide-react";
import type { NavKey } from "@/components/td/shell";

export type PersonaId = "cfo" | "aml" | "ops" | "product";

export type PersonaCta = {
  label: string;
  to: string;
  search?: Record<string, string>;
};

export type Persona = {
  id: PersonaId;
  label: string; // short label for the switcher
  role: string; // full role name
  office: string; // office-tier subtitle
  icon: any;
  accent: string; // full tailwind classes for the active switcher pill
  soft: string; // border/bg classes for banners and cards
  blurb: string; // one-line description of what this desk watches
  primaryTabs: NavKey[]; // this desk's tabs, in priority order
  overview: {
    headline: string;
    kpiOrder: string[]; // overview KPI keys in priority order (first 4 emphasized)
    signatureQuestion?: string; // deep-linked into Ask Genie
    cta?: PersonaCta; // primary action for this desk
  };
};

export const PERSONAS: Record<PersonaId, Persona> = {
  cfo: {
    id: "cfo",
    label: "CFO",
    role: "CFO / Treasury",
    office: "Front office",
    icon: Landmark,
    accent: "bg-sky-500 text-white",
    soft: "border-sky-500/30 bg-sky-500/[0.06]",
    blurb: "Real-time position, tokenized vs. traditional flow, and the intraday liquidity impact.",
    primaryTabs: ["overview", "liquidity", "payments", "tx360"],
    overview: {
      headline: "CFO view — the position, and what tokenization did to it",
      kpiOrder: [
        "tokenized_volume",
        "traditional_volume",
        "tokenized_txn_count",
        "active_wallets",
        "reconciliation_rate",
        "critical_aml_alerts",
        "aml_alerts",
        "cross_rail_alerts",
      ],
      signatureQuestion: "Why did New York liquidity fall today?",
      cta: { label: "Open the $50M Acme move", to: "/transaction360", search: { id: "0xc88f6344cb90653686787279cdafc114e6acaecfb685ab1a69660a7b6579507f" } },
    },
  },
  aml: {
    id: "aml",
    label: "AML",
    role: "AML officer",
    office: "Middle office",
    icon: ShieldAlert,
    accent: "bg-red-500 text-white",
    soft: "border-red-500/35 bg-red-500/[0.06]",
    blurb: "Critical and cross-rail alerts, unified on-chain + off-chain evidence, live cases.",
    primaryTabs: ["aml", "tx360", "genie"],
    overview: {
      headline: "AML officer view — where the risk is right now",
      kpiOrder: [
        "critical_aml_alerts",
        "aml_alerts",
        "cross_rail_alerts",
        "tokenized_txn_count",
        "tokenized_volume",
        "active_wallets",
        "reconciliation_rate",
        "traditional_volume",
      ],
      signatureQuestion:
        "Which customers show linked tokenized and SWIFT activity that needs review?",
      cta: { label: "Open the Nova critical alert", to: "/aml" },
    },
  },
  ops: {
    id: "ops",
    label: "Ops",
    role: "Operations lead",
    office: "Back office",
    icon: GitCompareArrows,
    accent: "bg-amber-500 text-white",
    soft: "border-amber-500/35 bg-amber-500/[0.06]",
    blurb: "Reconciliation rate, open exceptions, and the exposure behind each break.",
    primaryTabs: ["recon", "tx360", "liquidity"],
    overview: {
      headline: "Operations view — what still needs to be worked",
      kpiOrder: [
        "reconciliation_rate",
        "cross_rail_alerts",
        "critical_aml_alerts",
        "tokenized_txn_count",
        "tokenized_volume",
        "traditional_volume",
        "active_wallets",
        "aml_alerts",
      ],
      signatureQuestion:
        "Which tokenized transactions haven't matched to core yet, and what's the exposure?",
      cta: { label: "Work the reconciliation exceptions", to: "/reconciliation" },
    },
  },
  product: {
    id: "product",
    label: "Product",
    role: "Head of digital assets",
    office: "Front office · Product",
    icon: Coins,
    accent: "bg-emerald-500 text-white",
    soft: "border-emerald-500/30 bg-emerald-500/[0.06]",
    blurb: "Tokenized adoption — share of volume, transaction count, wallets, and rail mix.",
    primaryTabs: ["overview", "payments", "architecture"],
    overview: {
      headline: "Digital assets view — how the new rail is being adopted",
      kpiOrder: [
        "tokenized_volume",
        "tokenized_txn_count",
        "active_wallets",
        "traditional_volume",
        "reconciliation_rate",
        "aml_alerts",
        "critical_aml_alerts",
        "cross_rail_alerts",
      ],
      signatureQuestion: "How is tokenized adoption trending versus the traditional rails?",
      cta: { label: "See tokenized payments", to: "/payments" },
    },
  },
};

// Switcher order (the four desks; no executive/all-desks view).
export const PERSONA_LIST: PersonaId[] = ["cfo", "aml", "ops", "product"];
export const DEFAULT_PERSONA: PersonaId = "cfo";

// Which personas may resolve on-chain identity (wallet → customer → KYC → history).
// Demo-only gate: in production this is enforced by Unity Catalog column masks / row
// filters tied to the viewer's role — here the persona simulates that role.
export const RESOLVE_ROLES: PersonaId[] = ["aml"];
export const canResolveIdentity = (p: PersonaId) => RESOLVE_ROLES.includes(p);
