import { Link } from "@tanstack/react-router";
import { ModeToggle } from "@/components/apx/mode-toggle";
import { PersonaToggle } from "@/components/fpa/persona-toggle";
import { DataModeToggle } from "@/components/fpa/data-mode-toggle";
import { useAppMode } from "@/lib/app-mode-context";
import { cn } from "@/lib/utils";

type NavKey =
  | "overview"
  | "assumptions"
  | "performance"
  | "channels"
  | "architecture";

const fpaLinks = [
  { to: "/", label: "Overview", key: "overview" as const },
  { to: "/assumptions", label: "Assumption Workspace", key: "assumptions" as const },
  { to: "/performance", label: "Performance", key: "performance" as const },
  { to: "/channels", label: "Channel Performance", key: "channels" as const },
];

const platformLinks = [
  { to: "/architecture", label: "Platform & Architecture", key: "architecture" as const },
];

export function FpaShell({
  children,
  active,
}: {
  children: React.ReactNode;
  active: NavKey;
}) {
  useAppMode();
  return (
    <div className="min-h-screen flex bg-background font-body">
      {/* Sidebar */}
      <aside className="hidden md:flex w-56 shrink-0 flex-col border-r border-border/80 bg-card/40 backdrop-blur-sm sticky top-0 h-screen">
        <div className="px-5 pt-5 pb-4 border-b border-border/60">
          <Link to="/" className="flex flex-col">
            <span className="font-display text-xl font-semibold tracking-tight leading-none">
              Meridian
            </span>
            <span className="mt-1 text-[10px] font-medium uppercase tracking-[0.20em] text-muted-foreground">
              FP&amp;A
            </span>
          </Link>
        </div>

        <nav className="flex-1 overflow-y-auto px-3 py-4 space-y-5">
          <SidebarSection label="Analytics">
            {fpaLinks.map((l) => (
              <SidebarLink key={l.to} to={l.to} label={l.label} isActive={active === l.key} />
            ))}
          </SidebarSection>

          <SidebarSection label="Platform">
            {platformLinks.map((l) => (
              <SidebarLink key={l.to} to={l.to} label={l.label} isActive={active === l.key} />
            ))}
          </SidebarSection>
        </nav>

        <div className="px-5 py-3 border-t border-border/60 text-[10px] uppercase tracking-[0.16em] text-muted-foreground">
          Powered by Databricks
        </div>
      </aside>

      {/* Main column */}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-50 border-b border-border/90 bg-background/90 backdrop-blur-md shadow-sm shadow-black/[0.03] dark:shadow-black/20">
          <div className="flex h-14 w-full items-center gap-3 px-4 sm:px-6 2xl:px-8">
            {/* Mobile brand (visible <md) */}
            <Link to="/" className="md:hidden flex flex-col shrink-0">
              <span className="font-display text-base font-semibold tracking-tight leading-none">
                Meridian
              </span>
              <span className="text-[9px] font-medium uppercase tracking-[0.18em] text-muted-foreground">
                FP&amp;A
              </span>
            </Link>
            <div className="ml-auto flex items-center gap-2 shrink-0">
              <DataModeToggle />
              <PersonaToggle />
              <ModeToggle />
            </div>
          </div>
        </header>
        <main className="w-full flex-1 px-4 py-6 sm:px-6 2xl:px-8">{children}</main>
      </div>
    </div>
  );
}

function SidebarSection({
  label,
  children,
}: {
  label: string;
  children: React.ReactNode;
}) {
  return (
    <div>
      <div className="px-2 mb-1.5 text-[9.5px] font-bold uppercase tracking-[0.16em] text-muted-foreground/80">
        {label}
      </div>
      <div className="flex flex-col gap-0.5">{children}</div>
    </div>
  );
}

function SidebarLink({
  to,
  label,
  isActive,
}: {
  to: string;
  label: string;
  isActive: boolean;
}) {
  return (
    <Link
      to={to}
      className={cn(
        "block rounded-md px-2.5 py-1.5 text-[12.5px] transition-colors",
        isActive
          ? "bg-gradient-to-r from-sky-500/20 to-teal-500/15 text-foreground ring-1 ring-sky-400/25 font-medium"
          : "text-muted-foreground hover:bg-muted/60 hover:text-foreground",
      )}
    >
      {label}
    </Link>
  );
}
