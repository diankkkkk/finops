import { FileText } from 'lucide-react';
import type { Beneficiary } from './beneficiaryResolve';

export function PersonQuickCard({ beneficiary: b }: { beneficiary: Beneficiary }) {
  return (
    <div className="w-64 rounded-md border border-border bg-popover p-3 shadow-lg">
      <p className="text-sm font-semibold text-foreground">{b.person}</p>
      <p className="text-[11px] text-muted-foreground">{b.relationship}{b.age ? ` · Age ${b.age}` : ''}</p>
      <div className="mt-2 space-y-1 text-[11px]">
        <p className="text-foreground"><span className="text-muted-foreground">Entitlement: </span>{b.entitlement || '—'}</p>
        {b.linked_trust_id && <p className="text-muted-foreground">Trust: {b.linked_trust_id}</p>}
      </div>
      {b.source_article && (
        <span className="mt-2 inline-flex items-center gap-1 rounded border border-border bg-muted px-1.5 py-0.5 text-[9px] text-muted-foreground">
          <FileText size={10} /> {b.source_article}
        </span>
      )}
    </div>
  );
}
