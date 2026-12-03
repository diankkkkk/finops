// A mounted fraud extension: a section carrying the kit region it belongs to, so every surface is placed in
// one of the kit's governed regions (fins-coworker-kit/ui requiredRegions) inside the DS AppShell.
import type { ReactNode } from "react";

import { EXTENSION_BY_ID } from "./regions";

export function Region({ id, children, className }: { id: string; children: ReactNode; className?: string }) {
  const ext = EXTENSION_BY_ID[id];
  return (
    <section className={className} data-region={ext?.region} data-extension={id} data-stage={ext?.stage} aria-label={ext?.label}>
      {children}
    </section>
  );
}
