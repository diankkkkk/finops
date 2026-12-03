import { createContext, useContext, useState } from "react";
import { DEFAULT_PERSONA, PERSONA_LIST, type PersonaId } from "@/lib/personas";

type PersonaProviderProps = {
  children: React.ReactNode;
  defaultPersona?: PersonaId;
  storageKey?: string;
};

type PersonaProviderState = {
  persona: PersonaId;
  setPersona: (persona: PersonaId) => void;
};

const initialState: PersonaProviderState = {
  persona: DEFAULT_PERSONA,
  setPersona: () => null,
};

const PersonaProviderContext = createContext<PersonaProviderState>(initialState);

const isValidPersona = (v: unknown): v is PersonaId =>
  typeof v === "string" && (PERSONA_LIST as string[]).includes(v);

export function PersonaProvider({
  children,
  defaultPersona = DEFAULT_PERSONA,
  storageKey = "td-persona",
  ...props
}: PersonaProviderProps) {
  const [persona, setPersonaState] = useState<PersonaId>(() => {
    try {
      const stored = localStorage.getItem(storageKey);
      // Fall back to the default if nothing is stored or a retired persona (e.g. "executive") is.
      return isValidPersona(stored) ? stored : defaultPersona;
    } catch {
      return defaultPersona;
    }
  });

  const value = {
    persona,
    setPersona: (persona: PersonaId) => {
      try {
        localStorage.setItem(storageKey, persona);
      } catch {
        /* ignore */
      }
      setPersonaState(persona);
    },
  };

  return (
    <PersonaProviderContext.Provider {...props} value={value}>
      {children}
    </PersonaProviderContext.Provider>
  );
}

export const usePersona = () => {
  const context = useContext(PersonaProviderContext);
  if (context === undefined)
    throw new Error("usePersona must be used within a PersonaProvider");
  return context;
};
