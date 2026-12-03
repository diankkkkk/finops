import { useEffect, useMemo, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import { useLocation, useNavigate } from 'react-router';
import { Search, Bot, ChevronDown, ShieldAlert, Check, Users, Landmark, FileText, type LucideIcon } from 'lucide-react';
import { useAnalyticsQuery } from '@databricks/appkit-ui/react';
import { sql } from '@databricks/appkit-ui/js';
import { filterNav, matchEntities, SETTINGS_NAV_ITEM, TECH_STACK_NAV_ITEM, type NavItem, type EntityMatch } from '../nav';
import { navForRole, resolveNavTarget, type Role } from '../roles';
import { useHousehold, type HouseholdInfo } from '../contexts/HouseholdContext';
import { useAdvisor } from '../contexts/AdvisorContext';
import { MorningBriefingBell } from './MorningBriefingBell';

// Screens whose content is firm-wide and does NOT react to the family filter.
// The household switcher is hidden on these so the dropdown never implies it
// scopes content it doesn't. Insights/Activities now honor the filter (with an
// "All Households" default), so they are NOT hidden. Prefix-matched so detail
// routes (/reports/:id, /leadership/:metric) are covered too.
const FILTER_HIDDEN_PREFIXES = ['/reports', '/leadership'];

function hidesHouseholdFilter(pathname: string): boolean {
  return FILTER_HIDDEN_PREFIXES.some((p) => pathname === p || pathname.startsWith(p + '/'));
}

export function TopBar() {
  const navigate = useNavigate();
  const { pathname } = useLocation();
  const showHouseholdFilter = !hidesHouseholdFilter(pathname);
  // Screens that are family-specific: they render one concrete family and must NOT
  // offer the firm-wide "All Households" option. Home + Opportunities + Trust & Estate
  // + Agent Orchestration (a cascade is always for one household, so "All" is illogical).
  const NO_ALL_PREFIXES = ['/opportunities', '/trust-estate', '/agents'];
  const isHomePage = pathname === '/';
  const noAll = isHomePage || NO_ALL_PREFIXES.some((p) => pathname === p || pathname.startsWith(p + '/'));
  const allowAll = !noAll;
  const { households, household, isAll, setHouseholdId, params } = useHousehold();
  const { advisors, advisor, setAdvisorId } = useAdvisor();
  const { data: agentRows } = useAnalyticsQuery(
    'proactive_agents',
    household.householdId ? { household_id: sql.string(household.householdId) } : undefined
  );

  const agentCount = (agentRows ?? []).length;

  return (
    <header className="sticky top-0 z-30 h-[75px] border-b border-border bg-background/95 backdrop-blur flex items-center gap-3 px-10">
      {showHouseholdFilter && (
        <HouseholdSwitcher
          households={households}
          current={household}
          isAll={isAll && allowAll}
          allowAll={allowAll}
          onSelect={setHouseholdId}
        />
      )}
      <div className="flex-1" />
      <SearchPalette
        households={households}
        params={params}
        role={advisor.role}
        onNavigate={(to) => {
          // Entity results (e.g. selecting a household → Home) can target a screen
          // the active role's nav omits; resolve to a role-safe target so the
          // palette never bounces to Home. Screen jumps are already role-filtered.
          void navigate(resolveNavTarget(advisor.role, to));
        }}
        onSelectHousehold={setHouseholdId}
      />
      <AgentsPill
        count={agentCount}
        onClick={() => {
          void navigate('/agents');
        }}
      />
      <MorningBriefingBell variant="inline" />
      <ProfileMenu
        advisors={advisors.map((a) => ({ id: a.advisorId, label: a.advisorId, title: a.title }))}
        currentId={advisor.advisorId}
        currentInitials={advisor.initials}
        onSelectAdvisor={setAdvisorId}
        onOpenSettings={() => {
          void navigate('/settings');
        }}
      />
    </header>
  );
}

// ── Household switcher ─────────────────────────────────────────────────────────

const ALL_ID = 'ALL';

function HouseholdSwitcher({
  households,
  current,
  isAll,
  allowAll,
  onSelect,
}: {
  households: { householdId: string; name: string; accessTier: string }[];
  current: { householdId: string; name: string; accessTier: string };
  /** True when the firm-wide "All Households" selection is active AND allowed. */
  isAll: boolean;
  /** Whether this screen offers the "All Households" option (false on Home). */
  allowAll: boolean;
  onSelect: (id: string) => void;
}) {
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);
  useOutsideClose(ref, () => setOpen(false));

  const isRestricted = !isAll && current.accessTier === 'restricted';
  // When "All Households" is active the button shows the firm-wide label; when a
  // specific family is selected (or on Home, where All isn't offered) it shows
  // the effective family name.
  const buttonLabel = isAll ? 'All Households' : current.name;

  return (
    <div ref={ref} className="relative">
      <button
        onClick={() => setOpen((o) => !o)}
        className="flex items-center gap-2 h-10 rounded-lg border border-border px-3 text-sm text-foreground hover:bg-muted transition-colors"
      >
        <span className="font-medium truncate max-w-[220px]">{buttonLabel}</span>
        {isRestricted && (
          <span className="flex items-center gap-1 text-[10px] uppercase tracking-wider font-semibold text-amber-600 bg-amber-500/10 rounded px-1.5 py-0.5">
            <ShieldAlert size={11} strokeWidth={2} /> Restricted
          </span>
        )}
        <ChevronDown size={15} strokeWidth={1.75} className="text-muted-foreground" />
      </button>
      {open && (
        <div className="absolute top-12 left-0 w-[280px] rounded-lg border border-border bg-background shadow-lg py-1 z-40">
          {allowAll && (
            <button
              onClick={() => {
                onSelect(ALL_ID);
                setOpen(false);
              }}
              className="w-full flex items-center justify-between gap-2 px-3 py-2 text-sm text-foreground hover:bg-muted text-left"
            >
              <span className="truncate">All Households</span>
              {isAll && <Check size={15} className="text-primary flex-shrink-0" />}
            </button>
          )}
          {households.map((h) => (
            <button
              key={h.householdId}
              onClick={() => {
                onSelect(h.householdId);
                setOpen(false);
              }}
              className="w-full flex items-center justify-between gap-2 px-3 py-2 text-sm text-foreground hover:bg-muted text-left"
            >
              <span className="truncate">{h.name}</span>
              {!isAll && h.householdId === current.householdId && (
                <Check size={15} className="text-primary flex-shrink-0" />
              )}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}

// ── ⌘K search palette ──────────────────────────────────────────────────────────

function SearchPalette({
  households,
  params,
  role,
  onNavigate,
  onSelectHousehold,
}: {
  households: HouseholdInfo[];
  params: { household_id: ReturnType<typeof sql.string> };
  role: Role;
  onNavigate: (to: string) => void;
  onSelectHousehold?: (id: string) => void;
}) {
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState('');
  const inputRef = useRef<HTMLInputElement>(null);
  // Only offer the role's own destinations as jump targets.
  // Settings and Tech Stack live in the footer (not the nav list) but stay
  // jumpable from ⌘K.
  const results: NavItem[] = useMemo(
    () => filterNav(query, [...navForRole(role), SETTINGS_NAV_ITEM, TECH_STACK_NAV_ITEM]),
    [query, role]
  );

  // Household-scoped entity sources for the current household.
  const { data: trustRows } = useAnalyticsQuery('trusts', params);
  const { data: docRows } = useAnalyticsQuery('trust_documents', params);

  const entities = useMemo(
    () =>
      matchEntities(query, {
        households,
        trusts: trustRows ?? [],
        documents: docRows ?? [],
      }),
    [query, households, trustRows, docRows]
  );

  const hasEntities = entities.households.length > 0 || entities.trusts.length > 0 || entities.documents.length > 0;

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault();
        setOpen(true);
      } else if (e.key === 'Escape') {
        setOpen(false);
      }
    };
    document.addEventListener('keydown', onKey);
    return () => document.removeEventListener('keydown', onKey);
  }, []);

  useEffect(() => {
    if (open) {
      // Reset query and focus after the panel mounts
      requestAnimationFrame(() => {
        setQuery('');
        inputRef.current?.focus();
      });
    }
  }, [open]);

  const go = (to: string) => {
    onNavigate(to);
    setOpen(false);
  };

  const selectHousehold = (id: string) => {
    if (onSelectHousehold) onSelectHousehold(id);
    // Relationships was merged into Home — selecting a household lands on Home.
    go('/');
  };

  return (
    <>
      <button
        type="button"
        onClick={() => setOpen(true)}
        className="flex items-center gap-2 h-10 rounded-lg border border-border px-3 text-sm text-muted-foreground hover:bg-muted transition-colors"
        title="Search (⌘K)"
        aria-label="Open search"
      >
        <Search size={16} strokeWidth={1.75} />
        <span className="hidden md:inline">Search</span>
        <kbd className="hidden md:inline text-[10px] font-mono border border-border rounded px-1 py-0.5 text-muted-foreground">
          ⌘K
        </kbd>
      </button>
      {open &&
        createPortal(
          <div
            className="fixed inset-0 z-[10001] bg-black/30 flex items-start justify-center pt-[15vh]"
            onMouseDown={(e) => {
              if (e.target === e.currentTarget) setOpen(false);
            }}
          >
            <div className="w-[560px] max-w-[90vw] rounded-xl border border-border bg-background shadow-2xl overflow-hidden">
              <div className="flex items-center gap-2 border-b border-border px-4">
                <Search size={16} className="text-muted-foreground" />
                <input
                  ref={inputRef}
                  value={query}
                  onChange={(e) => setQuery(e.target.value)}
                  placeholder="Jump to a screen, household, trust or document…"
                  className="flex-1 bg-transparent py-3 text-sm text-foreground outline-none placeholder:text-muted-foreground"
                />
              </div>
              <div className="max-h-[360px] overflow-y-auto py-1">
                {results.length === 0 && !hasEntities ? (
                  <p className="px-4 py-6 text-sm text-muted-foreground text-center">
                    No matches for &ldquo;{query}&rdquo;.
                  </p>
                ) : (
                  <>
                    {results.length > 0 && (
                      <>
                        <PaletteGroupHeader label="Screens" />
                        {results.map((item) => {
                          const Icon = item.icon;
                          return (
                            <button
                              key={item.to}
                              type="button"
                              onClick={() => go(item.to)}
                              className="w-full flex items-center gap-3 px-4 py-2.5 text-sm text-foreground hover:bg-muted text-left"
                            >
                              <Icon size={16} strokeWidth={1.75} className="text-muted-foreground" />
                              {item.label}
                            </button>
                          );
                        })}
                      </>
                    )}
                    {entities.households.length > 0 && (
                      <>
                        <PaletteGroupHeader label="Households" />
                        {entities.households.map((e) => (
                          <PaletteEntityRow key={e.id} icon={Users} entity={e} onSelect={() => selectHousehold(e.id)} />
                        ))}
                      </>
                    )}
                    {entities.trusts.length > 0 && (
                      <>
                        <PaletteGroupHeader label="Trusts" />
                        {entities.trusts.map((e) => (
                          <PaletteEntityRow
                            key={e.id}
                            icon={Landmark}
                            entity={e}
                            onSelect={() => go('/trust-estate')}
                          />
                        ))}
                      </>
                    )}
                    {entities.documents.length > 0 && (
                      <>
                        <PaletteGroupHeader label="Documents" />
                        {entities.documents.map((e) => (
                          <PaletteEntityRow
                            key={e.id}
                            icon={FileText}
                            entity={e}
                            onSelect={() => go('/trust-estate')}
                          />
                        ))}
                      </>
                    )}
                  </>
                )}
              </div>
            </div>
          </div>,
          document.body
        )}
    </>
  );
}

function PaletteGroupHeader({ label }: { label: string }) {
  return (
    <p className="px-4 pt-2 pb-1 text-[10px] uppercase tracking-wider text-muted-foreground font-medium">{label}</p>
  );
}

function PaletteEntityRow({
  icon: Icon,
  entity,
  onSelect,
}: {
  icon: LucideIcon;
  entity: EntityMatch;
  onSelect: () => void;
}) {
  return (
    <button
      type="button"
      onClick={onSelect}
      className="w-full flex items-center gap-3 px-4 py-2.5 text-sm text-foreground hover:bg-muted text-left"
    >
      <Icon size={16} strokeWidth={1.75} className="text-muted-foreground flex-shrink-0" />
      <span className="min-w-0">
        <span className="block truncate">{entity.label}</span>
        <span className="block text-xs text-muted-foreground truncate">{entity.caption}</span>
      </span>
    </button>
  );
}

// ── Proactive-agents pill ────────────────────────────────────────────────────

function AgentsPill({ count, onClick }: { count: number; onClick: () => void }) {
  return (
    <button
      onClick={onClick}
      className="flex items-center gap-2 h-10 rounded-full border border-emerald-500/30 bg-emerald-500/10 px-3.5 text-sm text-emerald-700 dark:text-emerald-400 hover:bg-emerald-500/20 transition-colors"
      title="Proactive agents"
    >
      <span className="relative flex h-2 w-2">
        <span className="relative inline-flex h-2 w-2 rounded-full bg-emerald-500" />
      </span>
      <Bot size={16} strokeWidth={1.75} />
      <span className="font-medium">
        {count} proactive {count === 1 ? 'agent' : 'agents'} completed
      </span>
    </button>
  );
}

// ── Profile menu (advisor picker + Settings) ─────────────────────────────────

function ProfileMenu({
  advisors,
  currentId,
  currentInitials,
  onSelectAdvisor,
  onOpenSettings,
}: {
  advisors: { id: string; label: string; title: string }[];
  currentId: string;
  currentInitials: string;
  onSelectAdvisor: (id: string) => void;
  onOpenSettings: () => void;
}) {
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);
  useOutsideClose(ref, () => setOpen(false));

  return (
    <div ref={ref} className="relative">
      <button
        onClick={() => setOpen((o) => !o)}
        className="w-10 h-10 rounded-full bg-muted flex items-center justify-center text-sm font-semibold text-foreground hover:bg-muted/70 transition-colors"
        aria-label="Profile menu"
      >
        {currentInitials}
      </button>
      {open && (
        <div className="absolute top-12 right-0 w-[240px] rounded-lg border border-border bg-background shadow-lg py-1 z-40">
          <p className="px-3 pt-2 pb-1 text-[10px] uppercase tracking-wider text-muted-foreground font-medium">
            Viewing as
          </p>
          {advisors.map((a) => (
            <button
              key={a.id}
              onClick={() => {
                onSelectAdvisor(a.id);
                setOpen(false);
              }}
              className="w-full flex items-center justify-between gap-2 px-3 py-2 text-sm text-foreground hover:bg-muted text-left"
            >
              <span className="min-w-0">
                <span className="block truncate">{a.label}</span>
                <span className="block text-xs text-muted-foreground truncate">{a.title}</span>
              </span>
              {a.id === currentId && <Check size={15} className="text-primary flex-shrink-0" />}
            </button>
          ))}
          <div className="my-1 border-t border-border" />
          <button
            onClick={() => {
              onOpenSettings();
              setOpen(false);
            }}
            className="w-full px-3 py-2 text-sm text-foreground hover:bg-muted text-left"
          >
            Settings
          </button>
        </div>
      )}
    </div>
  );
}

// ── Shared: outside-click close ──────────────────────────────────────────────

function useOutsideClose(ref: React.RefObject<HTMLElement | null>, onClose: () => void) {
  useEffect(() => {
    const onDown = (e: MouseEvent) => {
      if (ref.current && !ref.current.contains(e.target as Node)) onClose();
    };
    document.addEventListener('mousedown', onDown);
    return () => document.removeEventListener('mousedown', onDown);
  }, [ref, onClose]);
}
