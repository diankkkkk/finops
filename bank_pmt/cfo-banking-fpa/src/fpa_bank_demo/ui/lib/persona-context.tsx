import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";
import {
  APPROVAL_STAGE_IDS,
  type ApprovalStageId,
  PERSONA_BY_ID,
  type PersonaDefinition,
} from "@/lib/persona-types";
import type { AssumptionCategory } from "@/lib/fpa-api";

const STORAGE_KEY = "fpa-persona-demo-v1";

type Persisted = {
  personaId: ApprovalStageId;
  completedStages: ApprovalStageId[];
  skipGates: boolean;
};

function loadPersisted(): Persisted | null {
  if (typeof sessionStorage === "undefined") return null;
  try {
    const raw = sessionStorage.getItem(STORAGE_KEY);
    if (!raw) return null;
    const j = JSON.parse(raw) as Persisted;
    if (!APPROVAL_STAGE_IDS.includes(j.personaId)) return null;
    return j;
  } catch {
    return null;
  }
}

function savePersisted(p: Persisted) {
  if (typeof sessionStorage === "undefined") return;
  sessionStorage.setItem(STORAGE_KEY, JSON.stringify(p));
}

type PersonaContextValue = {
  persona: PersonaDefinition;
  setPersonaId: (id: ApprovalStageId) => void;
  /** Stages that have clicked “hand off” in order */
  completedStages: ApprovalStageId[];
  /** Next stage that must sign off (strict path) */
  nextRequiredStage: ApprovalStageId | null;
  /** True when this persona may lock/certify per gating rules */
  canActAsCurrentApprover: boolean;
  skipGates: boolean;
  setSkipGates: (v: boolean) => void;
  signOffNextStage: () => void;
  resetPipeline: () => void;
  /** Category filter for the assumption list for the active persona */
  listCategory: AssumptionCategory | undefined;
};

const PersonaContext = createContext<PersonaContextValue | null>(null);

export function PersonaProvider({ children }: { children: ReactNode }) {
  const [personaId, setPersonaIdState] = useState<ApprovalStageId>("macro");
  const [completedStages, setCompletedStages] = useState<ApprovalStageId[]>([]);
  const [skipGates, setSkipGatesState] = useState(false);
  const [hydrated, setHydrated] = useState(false);

  useEffect(() => {
    const p = loadPersisted();
    if (p) {
      setPersonaIdState(p.personaId);
      setCompletedStages(p.completedStages.filter((id) => APPROVAL_STAGE_IDS.includes(id)));
      setSkipGatesState(p.skipGates);
    }
    setHydrated(true);
  }, []);

  const persist = useCallback(
    (next: Partial<Persisted>) => {
      const merged: Persisted = {
        personaId: next.personaId ?? personaId,
        completedStages: next.completedStages ?? completedStages,
        skipGates: next.skipGates ?? skipGates,
      };
      savePersisted(merged);
    },
    [personaId, completedStages, skipGates],
  );

  const setPersonaId = useCallback(
    (id: ApprovalStageId) => {
      setPersonaIdState(id);
      if (hydrated) persist({ personaId: id });
    },
    [hydrated, persist],
  );

  const setSkipGates = useCallback(
    (v: boolean) => {
      setSkipGatesState(v);
      if (hydrated) persist({ skipGates: v });
    },
    [hydrated, persist],
  );

  const nextRequiredStage = useMemo((): ApprovalStageId | null => {
    for (const id of APPROVAL_STAGE_IDS) {
      if (!completedStages.includes(id)) return id;
    }
    return null;
  }, [completedStages]);

  const canActAsCurrentApprover = useMemo(() => {
    if (skipGates) return true;
    if (nextRequiredStage === null) return true;
    return personaId === nextRequiredStage;
  }, [skipGates, nextRequiredStage, personaId]);

  const listCategory = useMemo((): AssumptionCategory | undefined => {
    const p = PERSONA_BY_ID[personaId];
    if (p.category === "all") return undefined;
    return p.category;
  }, [personaId]);

  const signOffNextStage = useCallback(() => {
    if (nextRequiredStage === null) return;
    setCompletedStages((prev) => {
      if (prev.includes(nextRequiredStage)) return prev;
      const next = [...prev, nextRequiredStage];
      if (hydrated) persist({ completedStages: next });
      return next;
    });
  }, [nextRequiredStage, hydrated, persist]);

  const resetPipeline = useCallback(() => {
    setCompletedStages([]);
    if (hydrated) persist({ completedStages: [] });
  }, [hydrated, persist]);

  const persona = PERSONA_BY_ID[personaId];

  const value = useMemo(
    () => ({
      persona,
      setPersonaId,
      completedStages,
      nextRequiredStage,
      canActAsCurrentApprover,
      skipGates,
      setSkipGates,
      signOffNextStage,
      resetPipeline,
      listCategory,
    }),
    [
      persona,
      setPersonaId,
      completedStages,
      nextRequiredStage,
      canActAsCurrentApprover,
      skipGates,
      setSkipGates,
      signOffNextStage,
      resetPipeline,
      listCategory,
    ],
  );

  return <PersonaContext.Provider value={value}>{children}</PersonaContext.Provider>;
}

export function usePersona() {
  const ctx = useContext(PersonaContext);
  if (!ctx) throw new Error("usePersona must be used within PersonaProvider");
  return ctx;
}
