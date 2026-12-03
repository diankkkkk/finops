import { useEffect, useState } from "react"
import { Moon, Sun } from "lucide-react"
import { applyTheme, effectiveTheme, setTheme, type Theme } from "../lib/theme"

export function ThemeToggle() {
  const [theme, setThemeState] = useState<Theme>(() => effectiveTheme())

  // Keep the DOM attribute in sync on mount without persisting a system-derived value.
  useEffect(() => { applyTheme(theme) }, []) // eslint-disable-line react-hooks/exhaustive-deps

  const toggle = () => {
    const next: Theme = theme === "dark" ? "light" : "dark"
    setThemeState(next)
    setTheme(next)
  }

  const label = `Switch to ${theme === "dark" ? "light" : "dark"} mode`
  return (
    <button className="theme-toggle" onClick={toggle} aria-label={label} title={label}>
      {theme === "dark" ? <Sun size={17} /> : <Moon size={17} />}
    </button>
  )
}
