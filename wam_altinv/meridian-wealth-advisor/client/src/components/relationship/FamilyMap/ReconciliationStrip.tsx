import { AlertTriangle, FileText } from 'lucide-react';
import { TONE_CLASSES } from '../RelationshipPrimitives';
import type { BeneficiaryAlert } from './beneficiaryResolve';

const SEV_TONE = { High: 'critical', Moderate: 'warning', Low: 'neutral' } as const;

export function ReconciliationStrip({
  alerts, onReview, onConfirm, onDismiss,
}: {
  alerts: BeneficiaryAlert[];
  onReview: (a: BeneficiaryAlert) => void;
  onConfirm: (a: BeneficiaryAlert) => void;
  onDismiss: (a: BeneficiaryAlert) => void;
}) {
  if (!alerts.length) return null;
  return (
    <div className="space-y-2">
      <div className="flex items-center gap-2 text-xs font-medium text-foreground">
        <AlertTriangle size={14} className="text-amber-500" />
        {alerts.length} {alerts.length === 1 ? 'item needs' : 'items need'} review
      </div>
      {alerts.map((a) => (
        <div key={a.alert_id} className={`rounded-md border p-3 ${TONE_CLASSES[SEV_TONE[a.severity]].badge}`}>
          <p className="text-sm font-semibold text-foreground">{a.title}</p>
          <p className="mt-0.5 text-xs text-muted-foreground">{a.body}</p>
          <div className="mt-2 flex gap-3 text-[11px] font-medium">
            {a.source_document_id && (
              <button type="button" onClick={() => onReview(a)} className="inline-flex items-center gap-1 text-primary hover:underline">
                <FileText size={11} /> Review clause
              </button>
            )}
            {a.proposed_person && (
              <button type="button" onClick={() => onConfirm(a)} className="text-primary hover:underline">Confirm add</button>
            )}
            <button type="button" onClick={() => onDismiss(a)} className="text-muted-foreground hover:underline">Dismiss</button>
          </div>
        </div>
      ))}
    </div>
  );
}
