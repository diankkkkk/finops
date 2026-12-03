"use client";

import { createContext, useCallback, useContext, useEffect, useState } from "react";
import {
  DEFAULT_PERSONA_ID,
  PERSONAS,
  getPersona,
  type Persona,
} from "@/lib/personas";

/**
 * Persona context — single source of truth for "which fake subscriber is the
 * presenter currently demoing as?". The Demo Setup gear (top-bar) switches
 * the persona; the Account avatar (top-bar) reflects whoever is active; pages
 * like /licenses and /audit filter to the active persona's entitlements.
 *
 * Persisted in localStorage so a demo can survive page reloads.
 */

type PersonaContextValue = {
  persona: Persona;
  /** Update the active persona by id. No-ops if id is unknown. */
  setPersonaId: (id: string) => void;
  /** Whether we've finished hydrating from localStorage (use to avoid SSR-vs-client mismatch flashes). */
  hydrated: boolean;
};

const STORAGE_KEY = "helix.persona-id";

const PersonaContext = createContext<PersonaContextValue | null>(null);

export function PersonaProvider({ children }: { children: React.ReactNode }) {
  // Start with the default persona — SSR renders this; client hydrates from
  // localStorage in the effect below and re-renders if it differs.
  const [personaId, setPersonaIdState] = useState<string>(DEFAULT_PERSONA_ID);
  const [hydrated, setHydrated] = useState(false);

  useEffect(() => {
    try {
      const stored = localStorage.getItem(STORAGE_KEY);
      if (stored && PERSONAS.some((p) => p.id === stored)) {
        setPersonaIdState(stored);
      }
    } catch {
      /* ignore — storage may be unavailable */
    }
    setHydrated(true);
  }, []);

  const setPersonaId = useCallback((id: string) => {
    if (!PERSONAS.some((p) => p.id === id)) return;
    setPersonaIdState(id);
    try {
      localStorage.setItem(STORAGE_KEY, id);
    } catch {
      /* ignore */
    }
  }, []);

  const persona = getPersona(personaId) ?? PERSONAS[0];

  return (
    <PersonaContext.Provider value={{ persona, setPersonaId, hydrated }}>
      {children}
    </PersonaContext.Provider>
  );
}

export function usePersona(): PersonaContextValue {
  const ctx = useContext(PersonaContext);
  if (!ctx) {
    throw new Error("usePersona must be used inside <PersonaProvider>");
  }
  return ctx;
}
