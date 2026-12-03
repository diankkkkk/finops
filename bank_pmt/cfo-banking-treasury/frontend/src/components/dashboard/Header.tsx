import { useState, useEffect } from "react"
import { RefreshCw, Menu } from "lucide-react"

interface HeaderProps {
  title: string
  subtitle: string
  lastUpdated?: Date
  isRefreshing?: boolean
  onRefresh?: () => void
  onMenuClick?: () => void
}

function formatTimestamp(date: Date): string {
  return date.toLocaleString("en-US", {
    month: "short",
    day: "numeric",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
    timeZoneName: "short",
  })
}

export function Header({
  title,
  subtitle,
  lastUpdated,
  isRefreshing = false,
  onRefresh,
  onMenuClick,
}: HeaderProps) {
  const [currentTime, setCurrentTime] = useState<Date>(new Date())

  useEffect(() => {
    const interval = setInterval(() => setCurrentTime(new Date()), 60000)
    return () => clearInterval(interval)
  }, [])

  const displayTime = lastUpdated ?? currentTime

  return (
    <header className="flex items-center justify-between px-4 md:px-8 py-4 md:py-5 border-b border-border bg-card gap-4">
      <div className="flex items-center gap-3 min-w-0">
        {onMenuClick && (
          <button
            onClick={onMenuClick}
            className="lg:hidden p-2 -ml-2 rounded-lg hover:bg-muted transition-colors"
            aria-label="Open menu"
          >
            <Menu className="w-5 h-5 text-foreground" />
          </button>
        )}
        <div className="min-w-0">
          <h1 className="text-xl md:text-2xl font-bold text-foreground truncate">{title}</h1>
          <p className="text-xs md:text-sm text-muted-foreground mt-0.5 truncate">{subtitle}</p>
        </div>
      </div>

      <div className="flex items-center gap-2 md:gap-3 shrink-0">
        <div className="hidden md:flex items-center gap-2 bg-muted px-3.5 py-2 rounded-lg text-sm text-muted-foreground">
          <span>As of {formatTimestamp(displayTime)}</span>
        </div>

        <button
          onClick={onRefresh}
          disabled={isRefreshing}
          className="flex items-center gap-1.5 md:gap-2 bg-card border border-border px-3 md:px-4 py-2 rounded-lg text-xs md:text-sm font-medium text-foreground hover:bg-muted transition-colors disabled:opacity-50"
        >
          <RefreshCw className={`w-3.5 md:w-4 h-3.5 md:h-4 ${isRefreshing ? "animate-spin" : ""}`} />
          <span className="hidden sm:inline">Refresh</span>
        </button>
      </div>
    </header>
  )
}
