import { Construction } from 'lucide-react';
import { ArchitectureBar } from '../components/ArchitectureBar';
import type { Screen } from '../data/screens';

/** Temporary per-screen shell used until each screen is built out (A2–A5).
 * Already carries the real header + architecture bar so the chrome is final. */
export function ScreenPlaceholder({ screen }: { screen: Screen }) {
  const Icon = screen.icon;
  return (
    <div className="mx-auto max-w-[1200px] px-8 py-8">
      <div className="flex items-center gap-3">
        <div className="flex h-11 w-11 items-center justify-center rounded-lg bg-muted text-foreground">
          <Icon className="h-5 w-5" />
        </div>
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-foreground">{screen.title}</h1>
          <p className="text-sm italic text-muted-foreground">{screen.subtitle}</p>
        </div>
      </div>

      <div className="mt-5">
        <ArchitectureBar chips={screen.arch} />
      </div>

      <div className="mt-10 flex flex-col items-center justify-center rounded-xl border border-dashed border-border py-20 text-center">
        <Construction className="h-8 w-8 text-muted-foreground" />
        <p className="mt-3 text-sm font-medium text-foreground">Screen under construction</p>
        <p className="mt-1 max-w-md text-sm text-muted-foreground">{screen.description}</p>
      </div>
    </div>
  );
}
