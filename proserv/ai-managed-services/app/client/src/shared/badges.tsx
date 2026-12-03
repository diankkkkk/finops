/**
 * Pill-style badges for the Service Delivery Intelligence cockpit.
 * Severity pills (findings), status pills (finding lifecycle) and client
 * health pills (scorecard).
 */
import type {
  FindingSeverity,
  FindingStatus,
  HealthStatus,
} from './types';

export function SeverityBadge({ severity }: { severity: FindingSeverity }) {
  const styles: Record<FindingSeverity, string> = {
    HIGH: 'bg-[var(--danger-subtle)] text-[var(--danger-subtle-foreground)]',
    MEDIUM: 'bg-[var(--warning-subtle)] text-[var(--warning-subtle-foreground)]',
    LOW: 'bg-[var(--muted)] text-[var(--muted-foreground)]',
    pattern: 'bg-[var(--success-subtle)] text-[var(--success-subtle-foreground)]',
  };
  const label = severity === 'pattern' ? 'OPPORTUNITY' : severity;
  return (
    <span
      className={`inline-block px-2 py-0.5 rounded-full text-[11px] font-semibold uppercase tracking-wider ${styles[severity]}`}
    >
      {label}
    </span>
  );
}

export function FindingStatusBadge({ status }: { status: FindingStatus }) {
  const styles: Record<FindingStatus, string> = {
    open: 'bg-muted text-foreground',
    in_remediation:
      'bg-[var(--info-subtle)] text-[var(--info-subtle-foreground)]',
    concluded:
      'bg-[var(--success-subtle)] text-[var(--success-subtle-foreground)]',
  };
  const label = status === 'in_remediation' ? 'in remediation' : status;
  return (
    <span
      className={`inline-block px-2 py-0.5 rounded-full text-xs font-medium ${styles[status]}`}
    >
      {label}
    </span>
  );
}

export function HealthBadge({ status }: { status: HealthStatus }) {
  const styles: Record<HealthStatus, string> = {
    healthy: 'bg-[var(--success-subtle)] text-[var(--success-subtle-foreground)]',
    watch: 'bg-[var(--warning-subtle)] text-[var(--warning-subtle-foreground)]',
    at_risk: 'bg-[var(--danger-subtle)] text-[var(--danger-subtle-foreground)]',
    benchmark: 'bg-[var(--info-subtle)] text-[var(--info-subtle-foreground)]',
  };
  const label = status === 'at_risk' ? 'at risk' : status;
  return (
    <span
      className={`inline-block px-2 py-0.5 rounded-full text-[11px] font-medium uppercase tracking-wider ${styles[status]}`}
    >
      {label}
    </span>
  );
}

export function TierBadge({ tier }: { tier: number }) {
  return (
    <span className="inline-block px-1.5 py-0.5 rounded text-[10px] font-medium uppercase bg-muted text-muted-foreground">
      Tier {tier}
    </span>
  );
}
