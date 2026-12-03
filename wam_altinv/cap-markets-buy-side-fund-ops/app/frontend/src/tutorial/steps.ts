// Ordered steps for the guided product tour. Each step switches to `tab`
// (via the navigate-tab CustomEvent) and spotlights the element carrying the
// matching `data-tour` attribute. `selector` is the data-tour value; when null
// the step is centered (used for the intro).
export interface TourStep {
  tab: string;
  selector: string | null;
  title: string;
  body: string;
  placement?: 'top' | 'bottom' | 'left' | 'right';
}

export const TOUR_STEPS: TourStep[] = [
  {
    tab: 'dashboard',
    selector: null,
    title: 'Welcome to the Fund Operations Hub',
    body: "A quick tour of how Summit Harbor runs NAV, reconciliation, attribution, and investor reporting on one governed platform. Use Next / Back to move through — Skip or Esc to exit anytime.",
  },
  {
    tab: 'dashboard',
    selector: 'morning-brief',
    title: 'Morning Brief',
    body: 'Start the day with an AI brief: the most material breaks and KPIs to action, summarized from the governed data.',
    placement: 'bottom',
  },
  {
    tab: 'dashboard',
    selector: 'kpi-row',
    title: 'Integrity KPIs',
    body: 'Total NAV, reconciliation variance, AUM reconciled, open breaks, and active return — each card opens a detail view with an embedded assistant.',
    placement: 'bottom',
  },
  {
    tab: 'breaks',
    selector: 'break-queue',
    title: 'AI break detection & resolution',
    body: 'Reconciliation breaks are auto-classified with an AI-proposed fix. Review a break, approve it, or let straight-through resolution clear it — with a full audit trail.',
    placement: 'top',
  },
  {
    tab: 'attribution',
    selector: 'attribution-funds',
    title: 'Performance attribution',
    body: 'Allocation / selection / interaction vs benchmark, per fund, drilling to sector and security level — with an AI narrative, all on the same governed dataset as NAV.',
    placement: 'right',
  },
  {
    tab: 'nav-calc',
    selector: 'nav-asof',
    title: 'Point-in-time NAV — Delta Lake time travel',
    body: 'Pick any reporting date to reconstruct the NAV build-up exactly as it stood then — governed history for SEC 17a-4 / FINRA recordkeeping.',
    placement: 'bottom',
  },
  {
    tab: 'lp-reports',
    selector: 'lp-letter',
    title: 'LP investor letters',
    body: 'Generate a quarterly investor letter grounded in the fund’s NAV and capital activity, edit it in-app, and export a PDF on company letterhead.',
    placement: 'bottom',
  },
  {
    tab: 'nav-pack',
    selector: 'nav-pack',
    title: 'Audit-ready NAV packs',
    body: 'Month-end packs assemble the NAV, lineage summary, and break log for four-eyes approval and governed distribution — no manual extraction.',
    placement: 'top',
  },
  {
    tab: 'lineage',
    selector: 'lineage',
    title: 'Governed data & lineage',
    body: 'Every figure traces from source feed → Delta table → governed view → displayed NAV in Unity Catalog. The Unity Catalog tab browses the same governed estate.',
    placement: 'top',
  },
  {
    tab: 'dashboard',
    selector: 'ask-ai',
    title: 'Ask FundOps AI',
    body: 'Ask anything about NAV, breaks, or attribution in natural language — grounded in the live governed data. That’s the tour!',
    placement: 'right',
  },
];
