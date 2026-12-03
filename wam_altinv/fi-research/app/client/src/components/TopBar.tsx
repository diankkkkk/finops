import { Link, useLocation } from 'react-router';
import { Presentation } from 'lucide-react';
import { ThemeToggle } from './ThemeToggle';
import { SCREENS } from '../data/screens';

function useSectionLabel(): string {
  const { pathname } = useLocation();
  if (pathname === '/') return 'Home';
  const screen = SCREENS.find((s) => pathname.startsWith(s.route));
  return screen?.nav ?? 'FI Research';
}

export function TopBar() {
  const label = useSectionLabel();
  return (
    <header className="sticky top-0 z-30 flex h-16 items-center justify-between border-b border-border bg-background/80 px-8 backdrop-blur">
      <span className="text-sm font-medium text-muted-foreground">{label}</span>
      <div className="flex items-center gap-2">
        <Link
          to="/hyperscale"
          aria-label="Open the Hyperscale presentation slide"
          title="Hyperscale slide"
          className="inline-flex h-9 w-9 items-center justify-center rounded-md text-muted-foreground transition-colors hover:bg-muted hover:text-foreground"
        >
          <Presentation className="h-5 w-5" />
        </Link>
        <ThemeToggle />
        <span className="rounded-md border border-border px-2.5 py-1 text-xs font-semibold tracking-wide text-muted-foreground">
          DEMO
        </span>
      </div>
    </header>
  );
}
