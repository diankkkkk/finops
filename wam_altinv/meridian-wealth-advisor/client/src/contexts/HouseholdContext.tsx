import { createContext, useContext, useState, useEffect, useMemo, type ReactNode } from 'react';
import { useAnalyticsQuery } from '@databricks/appkit-ui/react';
import { sql } from '@databricks/appkit-ui/js';
import { useAdvisor } from './AdvisorContext';

/** Firm-wide sentinel: the family filter's "All Households" selection. When
 *  selected, book-wide screens (Insights/Activities) show every family, while
 *  per-household screens fall back to a concrete family (the first in the book)
 *  via `effectiveHouseholdId`. */
const ALL = 'ALL';

/** sessionStorage key for the sticky family selection (survives navigation, not
 *  a full browser restart — a demo affordance, not durable state). */
const SELECTION_KEY = 'wa-household-sel';

export interface HouseholdInfo {
  householdId: string;
  name: string;
  tier: string;
  accessTier: string;
}

interface HouseholdContextValue {
  households: HouseholdInfo[];
  household: HouseholdInfo;
  /** The raw selection — may be the `'ALL'` sentinel or a concrete household id. */
  selectedId: string;
  /** True when the selection is the firm-wide `'ALL'` sentinel. */
  isAll: boolean;
  /** A concrete household id — the selected family, or (when `'ALL'` / stale) the
   *  first family in the book. Per-household queries always use this. */
  effectiveHouseholdId: string;
  setHouseholdId: (id: string) => void;
  params: { household_id: ReturnType<typeof sql.string> };
  loading: boolean;
}

const HouseholdContext = createContext<HouseholdContextValue | null>(null);

const EMPTY_HOUSEHOLD: HouseholdInfo = { householdId: '', name: '—', tier: '—', accessTier: 'standard' };

export function HouseholdProvider({ children }: { children: ReactNode }) {
  const { params: advisorParams, advisor } = useAdvisor();
  const { data, loading } = useAnalyticsQuery('households', advisorParams);

  const households: HouseholdInfo[] = ((data ?? []) as unknown as Array<Record<string, string>>).map((row) => ({
    householdId: row.household_id,
    name: row.name,
    tier: row.tier,
    accessTier: row.access_tier,
  }));

  // Sticky selection: default to firm-wide 'ALL', restored from sessionStorage.
  const [selectedId, setSelectedId] = useState<string>(() => {
    if (typeof window === 'undefined') return ALL;
    return window.sessionStorage.getItem(SELECTION_KEY) ?? ALL;
  });

  // Persist every selection change so the filter stays sticky across navigation.
  useEffect(() => {
    if (typeof window !== 'undefined') window.sessionStorage.setItem(SELECTION_KEY, selectedId);
  }, [selectedId]);

  // When the book changes (advisor switch / first load), reset a stale concrete
  // selection back to 'ALL' if the chosen family is no longer in the book. Keyed
  // on advisorId + the household-id set so it re-runs on every book change.
  const householdKey = households.map((h) => h.householdId).join(',');
  useEffect(() => {
    if (!households.length) return;
    if (selectedId !== ALL && !households.find((h) => h.householdId === selectedId)) {
      setSelectedId(ALL);
    }
  }, [advisor.advisorId, householdKey, selectedId]);

  const isAll = selectedId === ALL;

  // A concrete household id — the selected family when it's in the book, else the
  // first family (so per-household screens always render a real family).
  const effectiveHouseholdId =
    selectedId !== ALL && households.find((h) => h.householdId === selectedId)
      ? selectedId
      : (households[0]?.householdId ?? '');

  const household = households.find((h) => h.householdId === effectiveHouseholdId) ?? EMPTY_HOUSEHOLD;

  // Per-household queries always get a concrete id (never the 'ALL' sentinel).
  const params = useMemo(() => ({ household_id: sql.string(effectiveHouseholdId) }), [effectiveHouseholdId]);

  return (
    <HouseholdContext.Provider
      value={{
        households,
        household,
        selectedId,
        isAll,
        effectiveHouseholdId,
        setHouseholdId: setSelectedId,
        params,
        loading,
      }}
    >
      {children}
    </HouseholdContext.Provider>
  );
}

export function useHousehold(): HouseholdContextValue {
  const ctx = useContext(HouseholdContext);
  if (!ctx) throw new Error('useHousehold must be used inside <HouseholdProvider>');
  return ctx;
}
