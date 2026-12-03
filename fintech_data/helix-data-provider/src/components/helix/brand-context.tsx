"use client";

import { createContext, useCallback, useContext, useEffect, useState } from "react";
import { usePathname } from "next/navigation";
import { type Brand, DEFAULT_BRAND } from "@/lib/brand";

/**
 * Brand context — drives the live reskin (app name + accent color).
 * Demo Setup gear updates this; Wordmark and the topbar CSS vars read from it.
 * Persisted to localStorage so a customized demo survives reload.
 */

type BrandContextValue = {
  brand: Brand;
  /** Patch one or more brand fields. Persists the merged value. */
  update: (partial: Partial<Brand>) => void;
  /** Restore the default Helix / Royal Blue look. */
  reset: () => void;
  /** True after the initial localStorage read — gates SSR hydration mismatches. */
  hydrated: boolean;
};

const STORAGE_KEY = "helix.brand";

const BrandContext = createContext<BrandContextValue | null>(null);

function applyCssVars(brand: Brand) {
  const root = document.documentElement;
  root.style.setProperty("--brand-topbar", brand.accent);
  root.style.setProperty("--brand-deep", brand.deep);
}

export function BrandProvider({ children }: { children: React.ReactNode }) {
  const [brand, setBrand] = useState<Brand>(DEFAULT_BRAND);
  const [hydrated, setHydrated] = useState(false);
  const pathname = usePathname();

  // Hydrate from localStorage on first mount.
  useEffect(() => {
    try {
      const raw = localStorage.getItem(STORAGE_KEY);
      if (raw) {
        const parsed = JSON.parse(raw) as Partial<Brand>;
        const next: Brand = {
          name: typeof parsed.name === "string" && parsed.name.trim() ? parsed.name : DEFAULT_BRAND.name,
          accent: typeof parsed.accent === "string" ? parsed.accent : DEFAULT_BRAND.accent,
          deep: typeof parsed.deep === "string" ? parsed.deep : DEFAULT_BRAND.deep,
        };
        setBrand(next);
      }
    } catch {
      /* ignore — storage may be unavailable */
    }
    setHydrated(true);
  }, []);

  // Re-apply CSS vars + document title whenever brand changes OR the
  // route changes. Next.js re-renders the document head on route
  // changes, which resets the static metadata title — so we need to
  // re-assert document.title each time the pathname changes.
  useEffect(() => {
    applyCssVars(brand);
    if (typeof document !== "undefined") {
      document.title = brand.name;
    }
  }, [brand, pathname]);

  const update = useCallback((partial: Partial<Brand>) => {
    setBrand((prev) => {
      const next: Brand = { ...prev, ...partial };
      try {
        localStorage.setItem(STORAGE_KEY, JSON.stringify(next));
      } catch {
        /* ignore */
      }
      return next;
    });
  }, []);

  const reset = useCallback(() => {
    try {
      localStorage.removeItem(STORAGE_KEY);
    } catch {
      /* ignore */
    }
    setBrand(DEFAULT_BRAND);
  }, []);

  return (
    <BrandContext.Provider value={{ brand, update, reset, hydrated }}>
      {children}
    </BrandContext.Provider>
  );
}

export function useBrand(): BrandContextValue {
  const ctx = useContext(BrandContext);
  if (!ctx) {
    throw new Error("useBrand must be used inside <BrandProvider>");
  }
  return ctx;
}
