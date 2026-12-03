import { useState } from 'react';
import { useNavigate } from 'react-router';
import { Button, Input } from '@databricks/appkit-ui/react';
import { X, FileText, Trash2, Check } from 'lucide-react';
import type { Beneficiary } from './beneficiaryResolve';

export function EntityProfilePanel({
  beneficiary: b,
  family,
  onEdit,
  onRemove,
  onConfirm,
  onClose,
  onOpenDocument,
}: {
  beneficiary: Beneficiary;
  family: { parents: Beneficiary[]; children: Beneficiary[] };
  onEdit: (patch: Partial<Beneficiary>) => void;
  onRemove: () => void;
  onConfirm: () => void;
  onClose: () => void;
  /** Opens the source document's PDF inline. Falls back to the clause deep-link. */
  onOpenDocument?: (documentId: string) => void;
}) {
  const navigate = useNavigate();
  const [entitlement, setEntitlement] = useState(b.entitlement);
  return (
    <div className="absolute right-0 top-0 z-20 h-full w-80 overflow-y-auto border-l border-border bg-card p-4 shadow-xl">
      <div className="flex items-start justify-between">
        <div>
          <p className="text-base font-semibold text-foreground">{b.person}</p>
          <p className="text-xs text-muted-foreground">
            {b.relationship}
            {b.age ? ` · Age ${b.age}` : ''}
          </p>
        </div>
        <button type="button" onClick={onClose} className="text-muted-foreground hover:text-foreground">
          <X size={16} />
        </button>
      </div>

      <div className="mt-4 space-y-3 text-xs">
        <div>
          <label className="text-muted-foreground">Entitlement</label>
          <div className="mt-1 flex gap-1.5">
            <Input
              value={entitlement}
              onChange={(e) => setEntitlement(e.target.value)}
              className="h-8 flex-1 text-xs"
            />
            <Button size="sm" className="h-8" onClick={() => onEdit({ entitlement })}>
              Save
            </Button>
          </div>
        </div>
        <p>
          <span className="text-muted-foreground">DOB: </span>
          {b.date_of_birth}
        </p>
        <p>
          <span className="text-muted-foreground">Status: </span>
          {b.status}
        </p>
        {b.notes && <p className="text-muted-foreground">{b.notes}</p>}

        <div>
          <p className="text-muted-foreground">Parents</p>
          <p className="text-foreground">{family.parents.map((p) => p.person).join(', ') || '—'}</p>
        </div>
        <div>
          <p className="text-muted-foreground">Children</p>
          <p className="text-foreground">{family.children.map((c) => c.person).join(', ') || '—'}</p>
        </div>
      </div>

      <div className="mt-4 flex flex-col gap-2">
        {b.status === 'Agent-Proposed' && (
          <Button size="sm" onClick={onConfirm}>
            <Check size={14} className="mr-1" /> Confirm beneficiary
          </Button>
        )}
        {b.source_document_id && (
          <Button
            size="sm"
            variant="outline"
            onClick={() =>
              onOpenDocument
                ? onOpenDocument(b.source_document_id!)
                : void navigate(`/documents?document=${encodeURIComponent(b.source_document_id!)}`)
            }
          >
            <FileText size={14} className="mr-1" /> View source document
          </Button>
        )}
        <Button size="sm" variant="outline" className="text-destructive" onClick={onRemove}>
          <Trash2 size={14} className="mr-1" /> Remove
        </Button>
      </div>
    </div>
  );
}
