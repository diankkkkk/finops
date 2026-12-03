import { ExternalLink } from 'lucide-react';
import type { ArchChip } from '../data/screens';

/** A row of chips deep-linking to the live Databricks assets backing a screen.
 * The "it's real, not a mock" proof — every screen carries one. */
export function ArchitectureBar({ chips }: { chips: ArchChip[] }) {
  return (
    <div className="flex flex-wrap items-center gap-2">
      <span className="text-xs font-medium uppercase tracking-wider text-muted-foreground">
        Live on Databricks
      </span>
      {chips.map((c) => (
        <a
          key={c.label}
          href={c.href}
          target="_blank"
          rel="noopener noreferrer"
          className="inline-flex items-center gap-1.5 rounded-full border border-border bg-card px-3 py-1 text-xs font-medium text-foreground shadow-sm transition-colors hover:border-primary/40 hover:text-primary"
        >
          {c.label}
          <ExternalLink className="h-3 w-3 opacity-60" />
        </a>
      ))}
    </div>
  );
}
