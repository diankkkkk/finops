/**
 * Light / dark app mode. The `.dark` class on <html> flips every semantic
 * token (index.css); the choice persists in localStorage. index.html applies
 * the stored value before first paint so there's no flash.
 */
import { useCallback, useEffect, useState } from 'react';

export type ThemeMode = 'light' | 'dark';
const KEY = 'vantage-theme';

export function applyTheme(mode: ThemeMode) {
  const root = document.documentElement;
  root.classList.toggle('dark', mode === 'dark');
  root.style.colorScheme = mode;
  try {
    localStorage.setItem(KEY, mode);
  } catch {
    /* storage unavailable — still applies for this session */
  }
  window.dispatchEvent(new CustomEvent('theme-change', { detail: mode }));
}

export function useTheme() {
  const [mode, setMode] = useState<ThemeMode>(() =>
    document.documentElement.classList.contains('dark') ? 'dark' : 'light',
  );
  useEffect(() => {
    const on = (e: Event) => setMode((e as CustomEvent<ThemeMode>).detail);
    window.addEventListener('theme-change', on);
    return () => window.removeEventListener('theme-change', on);
  }, []);
  const toggle = useCallback(() => applyTheme(mode === 'dark' ? 'light' : 'dark'), [mode]);
  return { mode, toggle, setTheme: applyTheme };
}
