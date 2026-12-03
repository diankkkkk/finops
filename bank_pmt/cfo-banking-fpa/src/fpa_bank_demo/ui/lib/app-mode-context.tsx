import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";

export type AppMode = "demo" | "live";
const STORAGE_KEY = "fpa-app-mode-v1";

type AppModeContextValue = {
  mode: AppMode;
  setMode: (m: AppMode) => void;
};

const AppModeContext = createContext<AppModeContextValue | null>(null);

function loadMode(): AppMode {
  if (typeof window === "undefined") return "demo";
  try {
    const raw = window.localStorage.getItem(STORAGE_KEY);
    if (raw === "live" || raw === "demo") return raw;
  } catch {
    // ignore storage errors
  }
  return "demo";
}

export function AppModeProvider({ children }: { children: ReactNode }) {
  const [mode, setModeState] = useState<AppMode>(() => loadMode());

  // Keep a globally-readable copy so the jsonFetch helper can pick it up without
  // importing React from outside React tree.
  useEffect(() => {
    if (typeof window !== "undefined") {
      (window as any).__FPA_APP_MODE__ = mode;
    }
  }, [mode]);

  const setMode = useCallback((m: AppMode) => {
    setModeState(m);
    try {
      if (typeof window !== "undefined") window.localStorage.setItem(STORAGE_KEY, m);
    } catch {
      // ignore
    }
  }, []);

  return (
    <AppModeContext.Provider value={{ mode, setMode }}>{children}</AppModeContext.Provider>
  );
}

export function useAppMode(): AppModeContextValue {
  const v = useContext(AppModeContext);
  if (!v) {
    // Soft fallback so components don't crash if rendered outside the provider during HMR.
    return { mode: "demo", setMode: () => {} };
  }
  return v;
}

/** Read current mode from window without React (used inside jsonFetch). */
export function readAppModeUnsafe(): AppMode {
  if (typeof window === "undefined") return "demo";
  const m = (window as any).__FPA_APP_MODE__;
  if (m === "live" || m === "demo") return m;
  return loadMode();
}
