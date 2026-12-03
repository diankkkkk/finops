/**
 * Persona context — the app serves two personas off the same data platform:
 *   - 'dm' — Delivery Manager (Service Delivery Intelligence): client/incident
 *            grain. The Briefing / Clients / Benchmarking / Investigations
 *            screens.
 *   - 'vp' — Delivery VP (Practice Portfolio Intelligence): portfolio/practice
 *            grain. The Executive briefing / Practices /
 *            Board & QBR screens.
 *
 * The ROUTE is the source of truth: /vp/* is always the VP, the DM screens
 * (/, /findings, /clients, /benchmarking, /investigations) are always the DM.
 * Shared screens (/reports, /platform, /admin, /c/:id) keep the last persona.
 * This keeps the header toggle, sidebar and page in agreement after a back
 * button, a deep link, a reload or an in-app link. The last persona is
 * persisted to localStorage for the shared screens.
 */
import {
  createContext,
  useContext,
  useState,
  useCallback,
  useEffect,
  type ReactNode,
} from 'react';
import { useLocation } from 'react-router';

export type Persona = 'dm' | 'vp';

const STORAGE_KEY = 'sdi.persona';

type PersonaValue = {
  persona: Persona;
  setPersona: (p: Persona) => void;
};

const PersonaContext = createContext<PersonaValue | null>(null);

function readInitial(): Persona {
  if (typeof window === 'undefined') return 'dm';
  const v = window.localStorage.getItem(STORAGE_KEY);
  return v === 'vp' ? 'vp' : 'dm';
}

/** Persona implied by the route, or null for screens both personas share. */
export function personaForPath(pathname: string): Persona | null {
  if (pathname === '/vp' || pathname.startsWith('/vp/')) return 'vp';
  if (
    pathname === '/' ||
    /^\/(findings|clients|benchmarking|investigations)(\/|$)/.test(pathname)
  )
    return 'dm';
  return null;
}

function persist(p: Persona) {
  try {
    window.localStorage.setItem(STORAGE_KEY, p);
  } catch {
    /* storage may be unavailable (private mode) — in-memory is fine */
  }
}

export function PersonaProvider({ children }: { children: ReactNode }) {
  const { pathname } = useLocation();
  const routePersona = personaForPath(pathname);
  const [stored, setStored] = useState<Persona>(readInitial);
  // Derived synchronously so header, sidebar and page never disagree,
  // not even for one frame.
  const persona: Persona = routePersona ?? stored;

  useEffect(() => {
    if (routePersona && routePersona !== stored) {
      setStored(routePersona);
      persist(routePersona);
    }
  }, [routePersona, stored]);

  const setPersona = useCallback((p: Persona) => {
    setStored(p);
    persist(p);
  }, []);
  return (
    <PersonaContext.Provider value={{ persona, setPersona }}>
      {children}
    </PersonaContext.Provider>
  );
}

export function usePersona(): PersonaValue {
  const ctx = useContext(PersonaContext);
  if (!ctx) throw new Error('usePersona() called outside <PersonaProvider>');
  return ctx;
}
