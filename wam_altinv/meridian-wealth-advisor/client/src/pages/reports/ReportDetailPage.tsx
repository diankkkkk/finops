import type { ReactNode } from 'react';
import { useNavigate, useParams } from 'react-router';
import { useAnalyticsQuery, Card, CardContent, CardHeader, CardTitle } from '@databricks/appkit-ui/react';
import { ArrowLeft, FileText, LayoutDashboard } from 'lucide-react';
import { useAdvisor } from '../../contexts/AdvisorContext';
import { fmtDate } from '../../lib/format';
import { EmptyState, CardSkeleton, KpiCard, TONE_CLASSES } from '../../components/relationship/RelationshipPrimitives';
import { reportBadgeTone, type ReportRow } from './ReportsPage';

/**
 * Pure, testable selector for the client-side report template.
 * Dashboard reports render an analytics layout; everything else renders a document.
 */
export function reportTemplateKind(format: string, _reportType: string): 'dashboard' | 'document' {
  return (format ?? '').toLowerCase() === 'dashboard' ? 'dashboard' : 'document';
}

/** Chooses the document body copy variant from the report type. */
type DocKind = 'trust' | 'compliance' | 'analytics';
function docKind(reportType: string): DocKind {
  const t = (reportType ?? '').toLowerCase();
  if (t.includes('compliance')) return 'compliance';
  if (t.includes('trust')) return 'trust';
  return 'analytics';
}

export function ReportDetailPage() {
  const { reportId } = useParams();
  const navigate = useNavigate();
  const { params: advisorParams } = useAdvisor();
  const { data, loading } = useAnalyticsQuery('saved_reports', advisorParams);
  const rows = (data ?? []) as unknown as ReportRow[];
  const report = rows.find((r) => r.report_id === reportId);

  const backButton = (
    <button
      type="button"
      onClick={() => void navigate('/reports')}
      className="flex items-center gap-1.5 text-sm text-muted-foreground hover:text-foreground cursor-pointer"
    >
      <ArrowLeft size={15} strokeWidth={1.75} /> Back to Reports
    </button>
  );

  if (loading) {
    return (
      <div className="space-y-4">
        {backButton}
        <CardSkeleton rows={5} />
      </div>
    );
  }

  if (!report) {
    return (
      <div className="space-y-4">
        {backButton}
        <Card className="shadow-sm">
          <CardContent className="py-8">
            <EmptyState message="Report not found." />
          </CardContent>
        </Card>
      </div>
    );
  }

  const badge = TONE_CLASSES[reportBadgeTone(report.report_type)].badge;
  const isDashboard = (report.format ?? '').toLowerCase() === 'dashboard';
  const HeaderIcon = isDashboard ? LayoutDashboard : FileText;
  const kind = reportTemplateKind(report.format, report.report_type);

  return (
    <div className="space-y-5">
      {backButton}

      {/* Header — mirrors the launching gallery card. */}
      <div className="flex items-start justify-between gap-4">
        <div className="flex items-start gap-3">
          <div className="w-10 h-10 rounded-lg bg-primary/10 flex items-center justify-center text-primary flex-shrink-0">
            <HeaderIcon size={20} strokeWidth={1.75} />
          </div>
          <div>
            <div className="flex items-center gap-2 flex-wrap">
              <h2 className="text-2xl font-semibold tracking-tight text-foreground">{report.title}</h2>
              <span className={`text-[10px] px-2 py-0.5 rounded border font-medium ${badge}`}>
                {report.report_type}
              </span>
            </div>
            <p className="text-sm text-muted-foreground mt-0.5">{report.scope_label}</p>
            <p className="text-xs text-muted-foreground mt-1">
              Updated {fmtDate(report.updated_at)} · <span className="uppercase tracking-wider">{report.format}</span>
            </p>
          </div>
        </div>
      </div>

      {kind === 'dashboard' ? (
        <DashboardBody report={report} />
      ) : (
        <DocumentBody report={report} kind={docKind(report.report_type)} />
      )}
    </div>
  );
}

/* ------------------------------- Dashboard ------------------------------- */

function DashboardBody({ report }: { report: ReportRow }) {
  return (
    <div className="space-y-5">
      <div className="grid gap-4 grid-cols-2 xl:grid-cols-4">
        <KpiCard label="Total AUM" value="$14.2B" sub="+4.8% QoQ" tone="positive" />
        <KpiCard label="Net New Assets" value="$820M" sub="Trailing 90 days" tone="neutral" />
        <KpiCard label="Households" value="42" sub="6 flagged for review" tone="warning" />
        <KpiCard label="Realized Return" value="7.9%" sub="Blended, YTD" tone="positive" />
      </div>

      <div className="grid gap-5 lg:grid-cols-2">
        <ChartPanel title="Trend" subtitle="AUM by month">
          <BarRow bars={[52, 58, 61, 57, 66, 72, 78, 74, 83, 88, 92, 96]} />
        </ChartPanel>
        <ChartPanel title="Breakdown" subtitle="Allocation by asset class">
          <div className="space-y-3">
            <LabeledBar label="Equities" pct={46} tone="positive" />
            <LabeledBar label="Fixed Income" pct={27} tone="neutral" />
            <LabeledBar label="Alternatives" pct={15} tone="warning" />
            <LabeledBar label="Cash & Equivalents" pct={12} tone="neutral" />
          </div>
        </ChartPanel>
      </div>

      <Card className="shadow-sm">
        <CardHeader className="pb-2">
          <CardTitle className="text-sm font-semibold">About this dashboard</CardTitle>
        </CardHeader>
        <CardContent>
          <p className="text-sm text-muted-foreground leading-relaxed">
            {report.title} aggregates live book metrics for {report.scope_label}. Figures shown are representative demo
            values refreshed on the firm&rsquo;s analytics cadence. Drill into individual households from the
            Relationship Hub for line-item detail.
          </p>
        </CardContent>
      </Card>
    </div>
  );
}

function ChartPanel({ title, subtitle, children }: { title: string; subtitle: string; children: ReactNode }) {
  return (
    <Card className="shadow-sm">
      <CardHeader className="pb-2">
        <CardTitle className="text-sm font-semibold">{title}</CardTitle>
        <p className="text-xs text-muted-foreground">{subtitle}</p>
      </CardHeader>
      <CardContent>{children}</CardContent>
    </Card>
  );
}

function BarRow({ bars }: { bars: number[] }) {
  const max = Math.max(...bars, 1);
  return (
    <div className="flex items-end gap-1.5 h-40">
      {bars.map((b, i) => (
        <div key={i} className="flex-1 rounded-t bg-primary/70" style={{ height: `${(b / max) * 100}%` }} />
      ))}
    </div>
  );
}

function LabeledBar({ label, pct, tone }: { label: string; pct: number; tone: 'positive' | 'warning' | 'neutral' }) {
  const bg = tone === 'positive' ? 'bg-emerald-500' : tone === 'warning' ? 'bg-amber-500' : 'bg-primary/60';
  return (
    <div>
      <div className="flex items-center justify-between text-xs mb-1">
        <span className="text-foreground">{label}</span>
        <span className="text-muted-foreground tabular-nums">{pct}%</span>
      </div>
      <div className="h-2 rounded-full bg-muted overflow-hidden">
        <div className={`h-full rounded-full ${bg}`} style={{ width: `${pct}%` }} />
      </div>
    </div>
  );
}

/* ------------------------------- Document -------------------------------- */

const DOC_COPY: Record<DocKind, { summary: string; sections: Array<{ heading: string; body: string }> }> = {
  trust: {
    summary:
      'This trust summary consolidates fiduciary structures, beneficiary designations, and estate ' +
      'planning milestones across the relationship. It surfaces upcoming distribution events and ' +
      'flags documents that require advisor attention before the next family review.',
    sections: [
      {
        heading: 'Fiduciary Structure',
        body:
          'The relationship spans multiple trust entities, including revocable and irrevocable vehicles ' +
          'with layered trustee arrangements. Governance responsibilities are distributed across family ' +
          'members and Meridian Partners as corporate trustee, providing continuity across generations.',
      },
      {
        heading: 'Beneficiary Designations',
        body:
          'Current beneficiary designations align with the family’s stated intent. Contingent beneficiaries ' +
          'are documented for each entity, and no conflicts were detected between trust instruments and ' +
          'ancillary account titling during the latest reconciliation.',
      },
      {
        heading: 'Upcoming Milestones',
        body:
          'A scheduled distribution and a trustee succession event fall within the next twelve months. ' +
          'Advisors should confirm liquidity availability and review updated valuations ahead of both events.',
      },
    ],
  },
  compliance: {
    summary:
      'This compliance review evaluates the relationship against firm policy, regulatory obligations, and ' +
      'internal controls. It documents open items, remediation status, and residual risk to support the ' +
      'next supervisory sign-off.',
    sections: [
      {
        heading: 'Regulatory Posture',
        body:
          'Account documentation, suitability records, and disclosures were reviewed against current ' +
          'regulatory requirements. Core obligations are satisfied, with two low-severity items pending ' +
          'refresh in the ordinary review cycle.',
      },
      {
        heading: 'Control Testing',
        body:
          'Key controls covering client identification, transaction monitoring, and restricted-access ' +
          'handling operated effectively over the review period. No control failures were escalated to ' +
          'the risk committee.',
      },
      {
        heading: 'Open Items & Remediation',
        body:
          'Outstanding items are tracked with named owners and target dates. None are past due, and the ' +
          'aggregate residual risk for the relationship is assessed as low.',
      },
    ],
  },
  analytics: {
    summary:
      'This report summarizes portfolio performance, asset allocation, and relationship growth for the ' +
      'selected scope. It highlights drivers of return and areas of opportunity to inform the next ' +
      'advisor conversation.',
    sections: [
      {
        heading: 'Performance Overview',
        body:
          'Blended returns tracked ahead of the relevant benchmarks over the trailing period, driven ' +
          'primarily by equity and alternatives exposure. Drawdowns remained within the household’s ' +
          'stated risk tolerance.',
      },
      {
        heading: 'Allocation & Positioning',
        body:
          'The current allocation is broadly diversified across public equities, fixed income, and ' +
          'alternatives. A modest cash overweight provides flexibility for near-term liquidity needs and ' +
          'opportunistic deployment.',
      },
      {
        heading: 'Growth Opportunities',
        body:
          'Held-away balances and an upcoming liquidity event represent the largest expansion opportunities. ' +
          'Consolidating reporting and consolidating held-away assets would improve both wallet share and ' +
          'planning precision.',
      },
    ],
  },
};

const DOC_TABLE: Record<DocKind, { columns: string[]; rows: string[][] }> = {
  trust: {
    columns: ['Entity', 'Type', 'Trustee', 'Status'],
    rows: [
      ['Family Revocable Trust', 'Revocable', 'Co-Trustee', 'Active'],
      ['Dynasty Trust', 'Irrevocable', 'Corporate', 'Active'],
      ['Marital (QTIP) Trust', 'Irrevocable', 'Corporate', 'Review'],
      ['Charitable Remainder Trust', 'Split-Interest', 'Co-Trustee', 'Active'],
    ],
  },
  compliance: {
    columns: ['Control', 'Owner', 'Last Reviewed', 'Status'],
    rows: [
      ['Client Identification (KYC)', 'Compliance', '2025-04-30', 'Pass'],
      ['Suitability Documentation', 'Advisor', '2025-05-02', 'Pass'],
      ['Transaction Monitoring', 'Compliance', '2025-05-05', 'Pass'],
      ['Restricted-Access Handling', 'Supervision', '2025-05-06', 'Refresh'],
    ],
  },
  analytics: {
    columns: ['Asset Class', 'Allocation', 'Return (YTD)', 'Trend'],
    rows: [
      ['Equities', '46%', '+11.2%', 'Up'],
      ['Fixed Income', '27%', '+3.4%', 'Flat'],
      ['Alternatives', '15%', '+8.7%', 'Up'],
      ['Cash & Equivalents', '12%', '+1.1%', 'Flat'],
    ],
  },
};

function DocumentBody({ report, kind }: { report: ReportRow; kind: DocKind }) {
  const copy = DOC_COPY[kind];
  const table = DOC_TABLE[kind];
  return (
    <Card className="shadow-sm">
      <CardContent className="pt-6 pb-6 max-w-3xl space-y-6">
        <section>
          <h3 className="text-xs font-semibold uppercase tracking-wider text-muted-foreground mb-2">
            Executive Summary
          </h3>
          <p className="text-sm text-foreground leading-relaxed">{copy.summary}</p>
        </section>

        {copy.sections.map((s) => (
          <section key={s.heading}>
            <h3 className="text-base font-semibold text-foreground mb-1.5">{s.heading}</h3>
            <p className="text-sm text-muted-foreground leading-relaxed">{s.body}</p>
          </section>
        ))}

        <section>
          <h3 className="text-base font-semibold text-foreground mb-2">Detail</h3>
          <div className="rounded-lg border border-border overflow-hidden">
            <table className="w-full text-sm">
              <thead>
                <tr className="bg-muted/50 text-muted-foreground">
                  {table.columns.map((c) => (
                    <th key={c} className="text-left font-medium px-3 py-2">
                      {c}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {table.rows.map((row, i) => (
                  <tr key={i} className="border-t border-border">
                    {row.map((cell, j) => (
                      <td
                        key={j}
                        className={`px-3 py-2 ${j === 0 ? 'text-foreground font-medium' : 'text-muted-foreground'}`}
                      >
                        {cell}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="text-xs text-muted-foreground mt-3">
            Prepared for {report.scope_label}. Figures are representative demo values.
          </p>
        </section>
      </CardContent>
    </Card>
  );
}
