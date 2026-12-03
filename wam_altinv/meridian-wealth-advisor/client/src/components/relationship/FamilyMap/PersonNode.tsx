import { Handle, Position, type NodeProps } from '@xyflow/react';
import type { Beneficiary } from './beneficiaryResolve';

// eslint-disable-next-line react-refresh/only-export-components
export const RELATIONSHIP_COLORS: Record<string, string> = {
  grantor: '#234a67',
  trustee: '#3f7ea3',
  beneficiary: '#6ba7c8',
  spouse: '#c9a06a',
};
// eslint-disable-next-line react-refresh/only-export-components
export const STATUS_STYLES: Record<string, string> = {
  Confirmed: 'border-border bg-card',
  'Agent-Proposed': 'border-dashed border-primary bg-primary/5',
  'Pass-through': 'border-dashed border-muted-foreground/50 bg-muted/40 opacity-70',
  Removed: 'hidden',
};

export interface PersonNodeData {
  beneficiary: Beneficiary;
  highlighted: boolean;
  onOpen: (key: string) => void;
}

function colorKey(b: Beneficiary): string {
  if (/spouse/i.test(b.relationship)) return 'spouse';
  return b.relationship_type in RELATIONSHIP_COLORS ? b.relationship_type : 'beneficiary';
}

export function PersonNode({ data }: NodeProps) {
  const { beneficiary: b, highlighted, onOpen } = data as unknown as PersonNodeData;
  const bar = RELATIONSHIP_COLORS[colorKey(b)];
  return (
    // Width w-[220px] must match familyMapLayout's nodeWidth default so sibling spacing is correct.
    <div
      onClick={() => onOpen(b.person_key)}
      className={`relative flex w-[220px] cursor-pointer items-stretch overflow-hidden rounded-md border shadow-sm transition-shadow hover:shadow-md ${STATUS_STYLES[b.status] ?? STATUS_STYLES.Confirmed} ${highlighted ? 'ring-2 ring-primary ring-offset-1' : ''}`}
    >
      <Handle type="target" position={Position.Top} className="!bg-transparent !border-0" />
      <span className="w-1.5 flex-shrink-0" style={{ background: bar }} />
      <div className="flex-1 min-w-0 px-2.5 py-2">
        <div className="flex items-center justify-between gap-1">
          <p className="truncate text-sm font-medium text-foreground">{b.person}</p>
          {b.status === 'Agent-Proposed' && (
            <span className="animate-pulse rounded-full bg-primary px-1.5 py-0.5 text-[9px] font-semibold text-primary-foreground">
              NEW
            </span>
          )}
        </div>
        <p className="truncate text-[11px] text-muted-foreground">
          {b.relationship}
          {b.age ? ` · Age ${b.age}` : ''}
        </p>
        <span className="mt-1 block whitespace-normal break-words rounded border border-border bg-background px-1.5 py-0.5 text-[9px] leading-tight text-muted-foreground">
          {b.role}
        </span>
      </div>
      <Handle type="source" position={Position.Bottom} className="!bg-transparent !border-0" />
    </div>
  );
}
