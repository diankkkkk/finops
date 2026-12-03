import { Link } from "@tanstack/react-router";
import { useQuery } from "@tanstack/react-query";
import {
  LayoutDashboard,
  ArrowLeftRight,
  Search,
  ShieldAlert,
  Droplets,
  GitCompareArrows,
  Sparkles,
  Layers,
  PlayCircle,
  Landmark,
} from "lucide-react";
import { ModeToggle } from "@/components/apx/mode-toggle";
import { usePersona } from "@/components/apx/persona-provider";
import { PERSONAS, PERSONA_LIST, type PersonaId } from "@/lib/personas";
import { apiGet } from "@/lib/api";
import { cn } from "@/lib/utils";

export type NavKey =
  | "overview"
  | "payments"
  | "tx360"
  | "aml"
  | "liquidity"
  | "recon"
  | "genie"
  | "architecture"
  | "demo";

type NavItem = {
  to: string;
  label: string;
  key: NavKey;
  icon: any;
  badge?: "critical" | "recon";
};

const analytics: NavItem[] = [
  { to: "/", label: "Overview", key: "overview", icon: LayoutDashboard },
  { to: "/payments", label: "Tokenized Payments", key: "payments", icon: ArrowLeftRight },
  { to: "/transaction360", label: "Transaction 360", key: "tx360", icon: Search },
  { to: "/aml", label: "AML Control Center", key: "aml", icon: ShieldAlert, badge: "critical" },
  { to: "/liquidity", label: "Liquidity", key: "liquidity", icon: Droplets },
  { to: "/reconciliation", label: "Reconciliation", key: "recon", icon: GitCompareArrows, badge: "recon" },
];
const intelligence: NavItem[] = [
  { to: "/genie", label: "Ask Genie", key: "genie", icon: Sparkles },
];
const platform: NavItem[] = [
  { to: "/architecture", label: "Architecture", key: "architecture", icon: Layers },
];

const ALL_NAV: NavItem[] = [...analytics, ...intelligence, ...platform];
const navByKey = (k: NavKey) => ALL_NAV.find((i) => i.key === k);

export function Shell({
  children,
  active,
}: {
  children: React.ReactNode;
  active: NavKey;
}) {
  const { persona, setPersona } = usePersona();
  const p = PERSONAS[persona];
  // Shares the same cache entry as the Overview page — one fetch on landing, not two.
  const counts = useQuery({
    queryKey: ["overview"],
    queryFn: () => apiGet("/overview"),
  });
  const critical = counts.data?.metrics?.critical_aml_alerts;
  const recon = counts.data?.metrics?.recon_exceptions;
  const badgeVal = (b?: "critical" | "recon") =>
    b === "critical" ? critical : b === "recon" ? recon : undefined;

  // Overview is the persona's tailored home — always pin it first, never in "Everything else".
  const primaryKeys: NavKey[] = ["overview", ...p.primaryTabs.filter((k) => k !== "overview")];
  const primaryItems = primaryKeys
    .map((k) => navByKey(k))
    .filter((i): i is NavItem => Boolean(i));
  const restItems = ALL_NAV.filter((i) => !primaryKeys.includes(i.key));

  return (
    <div className="flex min-h-screen bg-background font-body">
      {/* Sidebar */}
      <aside className="sticky top-0 hidden h-screen w-60 shrink-0 flex-col border-r border-border/80 bg-card/40 backdrop-blur-sm md:flex">
        <div className="border-b border-border/60 px-5 pb-4 pt-5">
          <Link to="/" className="flex items-center gap-2.5">
            <span className="inline-flex h-8 w-8 items-center justify-center rounded-lg bg-brass text-brass-foreground">
              <Landmark className="h-4 w-4" />
            </span>
            <span className="flex flex-col leading-none">
              <span className="font-display text-[17px] font-semibold tracking-tight">
                Atlas Global Bank
              </span>
              <span className="mt-1 text-[9.5px] font-medium uppercase tracking-[0.16em] text-muted-foreground">
                Tokenized Deposit Control Tower
              </span>
            </span>
          </Link>
        </div>

        <nav className="flex-1 space-y-5 overflow-y-auto px-3 py-4">
          <Section label={`Your desk · ${p.label}`}>
            {primaryItems.map((l) => (
              <NavLink key={l.to} item={l} active={active} badge={badgeVal(l.badge)} />
            ))}
          </Section>
          <Section label="Everything else">
            {restItems.map((l) => (
              <NavLink key={l.to} item={l} active={active} badge={badgeVal(l.badge)} />
            ))}
          </Section>
        </nav>

        <div className="flex items-center gap-2 border-t border-border/60 px-5 py-3 text-[10px] uppercase tracking-[0.16em] text-muted-foreground">
          <span className="inline-block h-1.5 w-1.5 rounded-full bg-emerald-500 shadow-[0_0_8px_rgba(16,185,129,0.6)]" />
          Powered by Databricks
        </div>
      </aside>

      {/* Main column */}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-50 border-b border-border/90 bg-background/90 backdrop-blur-md shadow-sm shadow-black/[0.03] dark:shadow-black/20">
          <div className="flex h-14 w-full items-center gap-3 px-4 sm:px-6 2xl:px-8">
            <Link to="/" className="flex flex-col shrink-0 md:hidden">
              <span className="font-display text-base font-semibold tracking-tight leading-none">
                Atlas Global Bank
              </span>
              <span className="text-[9px] font-medium uppercase tracking-[0.18em] text-muted-foreground">
                Control Tower
              </span>
            </Link>
            <div className="hidden items-center gap-1.5 text-[11px] text-muted-foreground md:flex">
              <span className="uppercase tracking-[0.12em] text-[10px]">Viewing as</span>
              <span className="font-semibold text-foreground">{p.role}</span>
              <span className="text-muted-foreground/80">· {p.office}</span>
            </div>
            <div className="ml-auto flex items-center gap-2.5 shrink-0">
              <PersonaSwitcher persona={persona} setPersona={setPersona} />
              <ModeToggle />
            </div>
          </div>
        </header>
        <main className="w-full flex-1 px-4 py-6 sm:px-6 2xl:px-8">{children}</main>
      </div>
    </div>
  );
}

function PersonaSwitcher({
  persona,
  setPersona,
}: {
  persona: PersonaId;
  setPersona: (p: PersonaId) => void;
}) {
  return (
    <div className="flex items-center rounded-lg border border-border/70 bg-muted/40 p-0.5">
      {PERSONA_LIST.map((id) => {
        const pp = PERSONAS[id];
        const Icon = pp.icon;
        const sel = id === persona;
        return (
          <button
            key={id}
            type="button"
            onClick={() => setPersona(id)}
            title={`${pp.role} · ${pp.office}`}
            aria-pressed={sel}
            className={cn(
              "inline-flex items-center gap-1.5 rounded-md px-2 py-1 text-[11.5px] font-medium transition-colors sm:px-2.5",
              sel
                ? cn(pp.accent, "shadow-sm")
                : "text-muted-foreground hover:text-foreground",
            )}
          >
            <Icon className="h-3.5 w-3.5 shrink-0" />
            <span className="hidden sm:inline">{pp.label}</span>
          </button>
        );
      })}
    </div>
  );
}

function Section({
  label,
  children,
}: {
  label: string;
  children: React.ReactNode;
}) {
  return (
    <div>
      <div className="mb-1.5 px-2 text-[9.5px] font-bold uppercase tracking-[0.16em] text-muted-foreground/80">
        {label}
      </div>
      <div className="flex flex-col gap-0.5">{children}</div>
    </div>
  );
}

function NavLink({
  item,
  active,
  badge,
}: {
  item: NavItem;
  active: NavKey;
  badge?: number;
}) {
  const Icon = item.icon;
  const isActive = active === item.key;
  return (
    <Link
      to={item.to}
      className={cn(
        "flex items-center gap-2.5 rounded-md px-2.5 py-1.5 text-[12.5px] transition-colors",
        isActive
          ? "bg-gradient-to-r from-sky-500/20 to-brass/15 font-medium text-foreground ring-1 ring-sky-400/25"
          : "text-muted-foreground hover:bg-muted/60 hover:text-foreground",
      )}
    >
      <Icon className="h-[15px] w-[15px] shrink-0" />
      <span className="flex-1">{item.label}</span>
      {badge ? (
        <span className="inline-flex h-4 min-w-4 items-center justify-center rounded-full bg-red-500/90 px-1 text-[10px] font-bold text-white">
          {badge}
        </span>
      ) : null}
    </Link>
  );
}
