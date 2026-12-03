import { useState } from 'react'
import { ExternalLink, Database, BarChart3, Bot, MessageSquare, FileText, Server, ArrowRight, Zap, Shield, ChevronDown, ChevronUp, EyeOff, Eye, Lock, Unlock, RefreshCw } from 'lucide-react'
import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
  LineChart,
  Line,
  Legend,
} from 'recharts'
import { useLegacyFundPerformance, useLegacyClientAccounts, useFederationCrossJoin, useToggleColumnMasking } from '@/hooks/useDataQuery'
import ChartTooltip from '@/components/shared/ChartTooltip'
import { ResourceRow } from '@/components/shared/ResourceBadge'
import { formatCurrency } from '@/lib/utils'

import { databricksLinks as links } from '@/lib/databricksLinks'

/* ── Full Platform Architecture (SVG) ─────────────────────────────── */

/*
  Layout (top-to-bottom, left-to-right):

  Row 1 — Source Systems (external)
  Row 2 — Ingestion (DLT pipelines, UC Volumes)
  Row 3 — Medallion layers (Bronze → Silver → Gold) + Federation foreign catalog
  Row 4 — ML & AI (feature table, model, serving endpoints, KA, supervisor)
  Row 5 — Consumption (Dashboard, Genie, App) + Jobs

  Each clickable box is an <a> with an href.
*/

function PlatformArchDiagram() {
  // Reusable helpers
  const box = (
    x: number, y: number, w: number, h: number,
    fill: string, stroke: string, rx = 6, strokeDash?: string
  ) => (
    <rect x={x} y={y} width={w} height={h} rx={rx} fill={fill} stroke={stroke} strokeWidth="1" strokeDasharray={strokeDash} />
  )

  const label = (x: number, y: number, text: string, cls: string, size = 8, anchor: 'middle' | 'start' | 'end' = 'middle', weight = '500') => (
    <text x={x} y={y} textAnchor={anchor} className={cls} fontSize={size} fontWeight={weight}>{text}</text>
  )

  const arrow = (x1: number, y1: number, x2: number, y2: number, color = '#475569', dash?: string) => (
    <line x1={x1} y1={y1} x2={x2} y2={y2} stroke={color} strokeWidth="1.5" markerEnd={`url(#arr-${color.replace('#', '')})`} strokeDasharray={dash} />
  )

  // Dimensions
  const W = 1100
  const H = 780

  return (
    <div className="glass-card p-5 overflow-hidden">
      <div className="flex items-center justify-between mb-4">
        <div>
          <h4 className="text-sm font-semibold text-white">PE Portfolio Monitor — Platform Architecture</h4>
          <p className="text-[10px] text-slate-500 mt-0.5">Click any asset to open in workspace</p>
        </div>
        <div className="flex items-center gap-4 text-[9px] text-slate-500">
          <span className="flex items-center gap-1"><span className="h-2 w-2 rounded bg-blue-500/60"></span>Source Systems</span>
          <span className="flex items-center gap-1"><span className="h-2 w-2 rounded bg-amber-500/60"></span>Lakehouse</span>
          <span className="flex items-center gap-1"><span className="h-2 w-2 rounded bg-purple-500/60"></span>AI / ML</span>
          <span className="flex items-center gap-1"><span className="h-2 w-2 rounded bg-emerald-500/60"></span>Consumption</span>
        </div>
      </div>

      <div className="overflow-x-auto">
        <svg viewBox={`0 0 ${W} ${H}`} className="w-full" style={{ minWidth: 900 }}>
          <defs>
            {['475569', '366A91', '22c55e', 'f59e0b', '8b5cf6', 'ef4444', '0078d4'].map((c) => (
              <marker key={c} id={`arr-${c}`} markerWidth="7" markerHeight="5" refX="7" refY="2.5" orient="auto">
                <path d="M0,0 L7,2.5 L0,5" fill={`#${c}`} />
              </marker>
            ))}
            <linearGradient id="g-src" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor="#3b82f6" stopOpacity="0.08" />
              <stop offset="100%" stopColor="#3b82f6" stopOpacity="0.02" />
            </linearGradient>
            <linearGradient id="g-lh" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor="#f59e0b" stopOpacity="0.06" />
              <stop offset="100%" stopColor="#f59e0b" stopOpacity="0.02" />
            </linearGradient>
            <linearGradient id="g-ai" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor="#8b5cf6" stopOpacity="0.06" />
              <stop offset="100%" stopColor="#8b5cf6" stopOpacity="0.02" />
            </linearGradient>
            <linearGradient id="g-con" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor="#22c55e" stopOpacity="0.06" />
              <stop offset="100%" stopColor="#22c55e" stopOpacity="0.02" />
            </linearGradient>
            <linearGradient id="g-fed" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor="#0078d4" stopOpacity="0.10" />
              <stop offset="100%" stopColor="#0078d4" stopOpacity="0.03" />
            </linearGradient>
          </defs>

          {/* ═══════════ ROW 1: SOURCE SYSTEMS ═══════════ */}
          <rect x="10" y="10" width="1080" height="95" rx="10" fill="url(#g-src)" stroke="#3b82f6" strokeWidth="0.5" strokeOpacity="0.3" />
          {label(550, 30, 'SOURCE SYSTEMS', 'fill-blue-400', 9, 'middle', '700')}

          {/* Source boxes */}
          {[
            { x: 25, name: 'Fund Accounting', sub: '(SEI, Geneva, Investran, etc.)' },
            { x: 155, name: 'Market Data', sub: '(Bloomberg, ICE, FactSet, etc.)' },
            { x: 285, name: 'OMS / Compliance', sub: '(Aladdin, Charles River, etc.)' },
            { x: 435, name: 'Security Master', sub: '(GoldenSource, Asset Control, etc.)' },
            { x: 565, name: 'Portfolio Reporting', sub: '(Addepar, Clearwater, Eagle, etc.)' },
            { x: 695, name: 'CRM / Deal Pipeline', sub: '(Salesforce, DealCloud, Dynamo, etc.)' },
            { x: 825, name: 'Document AI', sub: '(Databricks Document Intelligence)' },
            { x: 965, name: 'UC Volumes', sub: 'Quarterly Packages' },
          ].map((s) => (
            <g key={s.name}>
              {box(s.x, 40, 120, 52, '#1e293b', '#334155')}
              {label(s.x + 60, 60, s.name, 'fill-blue-300', 9)}
              {label(s.x + 60, 75, s.sub, 'fill-slate-500', 7)}
            </g>
          ))}

          {/* ═══════════ ROW 2: DLT PIPELINES ═══════════ */}
          {/* Down arrows from sources */}
          {[85, 215, 345, 495, 625, 755, 885].map((x) => arrow(x, 92, x, 120, '#475569'))}

          <rect x="10" y="120" width="840" height="60" rx="10" fill="url(#g-lh)" stroke="#f59e0b" strokeWidth="0.5" strokeOpacity="0.3" />
          {label(430, 138, 'LAKEFLOW DECLARATIVE PIPELINES (DLT)', 'fill-amber-400', 9, 'middle', '700')}

          <a href={links.pipeline} target="_blank" rel="noopener noreferrer">
            {box(25, 145, 320, 28, '#1e293b', '#f59e0b', 6)}
            {label(185, 163, 'Lakehouse Pipeline — 14 Bronze → 13 Silver → 12 Gold', 'fill-amber-300', 8)}
          </a>

          <a href={links.aiPipeline} target="_blank" rel="noopener noreferrer">
            {box(360, 145, 230, 28, '#1e293b', '#f59e0b', 6)}
            {label(475, 163, 'AI Enrichment Pipeline — Doc Parsing', 'fill-amber-300', 8)}
          </a>

          {/* UC Volumes arrow goes directly to KA later */}
          {arrow(1025, 92, 1025, 460, '#475569', '4,3')}
          {label(1035, 280, 'PDFs', 'fill-slate-600', 7, 'start')}

          {/* ═══════════ ROW 3: MEDALLION + FEDERATION ═══════════ */}
          {/* Down arrows from pipelines */}
          {arrow(185, 180, 185, 210, '#f59e0b')}
          {arrow(475, 180, 475, 210, '#f59e0b')}

          {/* Bronze */}
          {box(25, 210, 200, 105, '#1e293b', '#f97316', 8)}
          {label(125, 230, 'BRONZE', 'fill-orange-400', 9, 'middle', '700')}
          {label(125, 244, '14 Streaming Tables', 'fill-slate-400', 7)}
          {[
            'sei_fund_accounting', 'bloomberg_reference', 'charles_river_positions',
            'goldensource_securities', 'addepar_portfolios', 'salesforce_deals',
          ].map((t, i) => label(35, 260 + i * 11, t, 'fill-orange-300/60', 6.5, 'start'))}

          {/* Arrow Bronze → Silver */}
          {arrow(225, 262, 260, 262, '#f97316')}

          {/* Silver */}
          {box(260, 210, 200, 105, '#1e293b', '#94a3b8', 8)}
          {label(360, 230, 'SILVER', 'fill-slate-300', 9, 'middle', '700')}
          {label(360, 244, '13 Tables (incl. SCD2)', 'fill-slate-400', 7)}
          {[
            'securities_master', 'positions', 'fund_accounting',
            'portfolio_kpis', 'portfolio_companies', 'compliance_checks',
          ].map((t, i) => label(270, 260 + i * 11, t, 'fill-slate-400/60', 6.5, 'start'))}

          {/* Arrow Silver → Gold */}
          {arrow(460, 262, 495, 262, '#94a3b8')}

          {/* Gold */}
          {box(495, 210, 220, 105, '#1e293b', '#eab308', 8)}
          {label(605, 230, 'GOLD', 'fill-yellow-400', 9, 'middle', '700')}
          {label(605, 244, '7 Materialized Views', 'fill-slate-400', 7)}
          {[
            'portfolio_health_scorecard', 'portfolio_kpis_quarterly',
            'covenant_compliance', 'fund_performance',
            'position_intelligence', 'mgmt_commentary_themes',
          ].map((t, i) => label(505, 260 + i * 11, t, 'fill-yellow-300/60', 6.5, 'start'))}

          {/* ── Federation Zone (right side, same row) ── */}
          <rect x="740" y="195" width="350" height="140" rx="10" fill="url(#g-fed)" stroke="#0078d4" strokeWidth="0.7" strokeOpacity="0.4" />
          {label(915, 215, 'LAKEHOUSE FEDERATION', 'fill-blue-400', 9, 'middle', '700')}

          {/* Legacy PostgreSQL external box */}
          {box(755, 225, 155, 95, '#0f172a', '#0078d4', 6, '4,2')}
          {label(832, 242, 'Legacy Warehouse', 'fill-blue-300', 8)}
          {label(832, 255, '(PostgreSQL)', 'fill-slate-500', 6.5)}
          {box(763, 264, 140, 18, '#0f172a', '#334155', 4)}
          {label(833, 277, 'historical_fund_performance', 'fill-blue-200/60', 6)}
          {box(763, 288, 140, 18, '#0f172a', '#334155', 4)}
          {label(833, 301, 'client_accounts', 'fill-blue-200/60', 6)}

          {/* Arrow Lakebase → Legacy Schema */}
          {arrow(910, 275, 940, 275, '#0078d4', '4,2')}

          {/* Federated Schema */}
          <a href={links.legacyDw} target="_blank" rel="noopener noreferrer">
            {box(940, 225, 138, 95, '#1e293b', '#0078d4', 6, '4,2')}
            {label(1009, 242, 'Federated Schema', 'fill-blue-400', 8)}
            {label(1009, 255, 'legacy_dw', 'fill-slate-400', 6.5)}
            {box(948, 264, 122, 18, '#0f172a', '#334155', 4)}
            {label(1009, 277, 'historical_fund_performance', 'fill-blue-200/60', 6)}
            {box(948, 288, 122, 18, '#0f172a', '#334155', 4)}
            {label(1009, 301, 'client_accounts', 'fill-blue-200/60', 6)}
          </a>

          {/* Cross-catalog join indicator */}
          <path d="M715,280 C730,280 735,275 740,275" stroke="#22c55e" strokeWidth="1.5" fill="none" markerEnd="url(#arr-22c55e)" />
          <path d="M940,295 C920,310 780,310 730,290" stroke="#22c55e" strokeWidth="1" fill="none" strokeDasharray="3,2" />
          {label(830, 325, 'Cross-Catalog JOIN', 'fill-emerald-400', 7)}

          {/* ═══════════ ROW 4: ML & AI ═══════════ */}
          {/* Down arrows from Gold */}
          {arrow(555, 315, 555, 350, '#eab308')}
          {arrow(650, 315, 650, 350, '#eab308')}

          <rect x="10" y="350" width="1080" height="120" rx="10" fill="url(#g-ai)" stroke="#8b5cf6" strokeWidth="0.5" strokeOpacity="0.3" />
          {label(550, 370, 'AI / ML / MODEL SERVING', 'fill-purple-400', 9, 'middle', '700')}

          {/* ML Feature Table */}
          {box(25, 385, 155, 70, '#1e293b', '#8b5cf6', 6)}
          {label(102, 402, 'Feature Engineering', 'fill-purple-300', 8)}
          {label(102, 416, 'credit_risk_features', 'fill-slate-400', 7)}
          {label(102, 429, '224 rows | 45 features', 'fill-slate-500', 6.5)}
          {label(102, 442, 'Materialized View in DLT', 'fill-slate-600', 6)}

          {/* Arrow Features → Model */}
          {arrow(180, 420, 210, 420, '#8b5cf6')}

          {/* Credit Risk Model */}
          <a href={links.modelServing} target="_blank" rel="noopener noreferrer">
            {box(210, 385, 165, 70, '#1e293b', '#8b5cf6', 6)}
            {label(292, 402, 'Credit Risk Scorer', 'fill-purple-300', 8)}
            {label(292, 416, 'LightGBM | AUC 0.878', 'fill-slate-400', 7)}
            {label(292, 429, 'Model Serving Endpoint', 'fill-slate-500', 6.5)}
            {label(292, 442, 'Scale-to-zero | Pyfunc', 'fill-slate-600', 6)}
          </a>

          {/* Arrow Model → Predictions */}
          {arrow(375, 420, 405, 420, '#8b5cf6')}

          {/* Predictions table */}
          {box(405, 385, 145, 70, '#1e293b', '#8b5cf6', 6)}
          {label(477, 402, 'Scored Predictions', 'fill-purple-300', 8)}
          {label(477, 416, 'credit_risk_predictions', 'fill-slate-400', 7)}
          {label(477, 429, '14 companies / quarter', 'fill-slate-500', 6.5)}
          {label(477, 442, 'Red / Yellow / Green bands', 'fill-slate-600', 6)}

          {/* Knowledge Assistant */}
          <a href={links.knowledgeAssistant} target="_blank" rel="noopener noreferrer">
            {box(580, 385, 155, 70, '#1e293b', '#8b5cf6', 6)}
            {label(657, 402, 'Knowledge Assistant', 'fill-purple-300', 8)}
            {label(657, 416, 'Document RAG', 'fill-slate-400', 7)}
            {label(657, 429, '896 docs indexed', 'fill-slate-500', 6.5)}
            {label(657, 442, 'Vector Search + Serving', 'fill-slate-600', 6)}
          </a>

          {/* Supervisor Agent */}
          <a href={links.supervisor} target="_blank" rel="noopener noreferrer">
            {box(765, 385, 155, 70, '#1e293b', '#a855f7', 6)}
            {label(842, 402, 'Supervisor Agent', 'fill-purple-300', 8)}
            {label(842, 416, 'LangGraph + Claude Opus 4.6', 'fill-slate-400', 7)}
            {label(842, 429, 'Orchestrates KA + Genie', 'fill-slate-500', 6.5)}
            {label(842, 442, 'Multi-agent (ChatAgent)', 'fill-slate-600', 6)}
          </a>

          {/* Quant Analytics */}
          {box(950, 385, 130, 70, '#1e293b', '#8b5cf6', 6)}
          {label(1015, 402, 'Quant Analytics', 'fill-purple-300', 8)}
          {label(1015, 416, 'Risk Attribution', 'fill-slate-400', 7)}
          {label(1015, 429, 'Stress Tests / HHI', 'fill-slate-500', 6.5)}
          {label(1015, 442, 'Plotly + pyspark.pandas', 'fill-slate-600', 6)}

          {/* ═══════════ ROW 5: CONSUMPTION ═══════════ */}
          {/* Down arrows from AI layer */}
          {arrow(292, 455, 292, 495, '#8b5cf6')}
          {arrow(657, 455, 657, 495, '#8b5cf6')}
          {arrow(842, 455, 842, 495, '#8b5cf6')}

          <rect x="10" y="495" width="750" height="120" rx="10" fill="url(#g-con)" stroke="#22c55e" strokeWidth="0.5" strokeOpacity="0.3" />
          {label(390, 515, 'CONSUMPTION LAYER', 'fill-emerald-400', 9, 'middle', '700')}

          {/* AI/BI Dashboard */}
          <a href={links.dashboard} target="_blank" rel="noopener noreferrer">
            {box(25, 530, 165, 70, '#1e293b', '#22c55e', 6)}
            {label(107, 547, 'AI/BI Dashboard', 'fill-emerald-300', 8)}
            {label(107, 561, 'Portfolio Health Scorecard', 'fill-slate-400', 7)}
            {label(107, 574, 'Lakeview | 8 datasets', 'fill-slate-500', 6.5)}
            {label(107, 587, 'Serverless PRO Warehouse', 'fill-slate-600', 6)}
          </a>

          {/* Genie Space */}
          <a href={links.genie} target="_blank" rel="noopener noreferrer">
            {box(210, 530, 165, 70, '#1e293b', '#22c55e', 6)}
            {label(292, 547, 'Genie Space', 'fill-emerald-300', 8)}
            {label(292, 561, 'NL SQL over Gold Tables', 'fill-slate-400', 7)}
            {label(292, 574, '12 gold tables registered', 'fill-slate-500', 6.5)}
            {label(292, 587, 'Custom terminology', 'fill-slate-600', 6)}
          </a>

          {/* Portfolio Monitor App */}
          <a href="https://ironshore-portfolio-monitor-7474646409772402.aws.databricksapps.com" target="_blank" rel="noopener noreferrer">
            {box(395, 530, 175, 70, '#1e293b', '#22c55e', 6)}
            {label(482, 547, 'Portfolio Monitor Hub', 'fill-emerald-300', 8)}
            {label(482, 561, 'Databricks App', 'fill-slate-400', 7)}
            {label(482, 574, 'React + FastAPI | 9 tabs', 'fill-slate-500', 6.5)}
            {label(482, 587, 'Live gold + ML queries', 'fill-slate-600', 6)}
          </a>

          {/* SQL Warehouse */}
          <a href={links.sqlWarehouse} target="_blank" rel="noopener noreferrer">
            {box(590, 530, 155, 70, '#1e293b', '#22c55e', 6)}
            {label(667, 547, 'SQL Warehouse', 'fill-emerald-300', 8)}
            {label(667, 561, 'Serverless Starter Warehouse', 'fill-slate-400', 7)}
            {label(667, 574, 'Serverless PRO | Small', 'fill-slate-500', 6.5)}
            {label(667, 587, 'Powers all queries', 'fill-slate-600', 6)}
          </a>

          {/* ── Jobs (right side of row 5) ── */}
          <rect x="780" y="495" width="310" height="120" rx="10" fill="#0f172a" stroke="#06b6d4" strokeWidth="0.5" strokeOpacity="0.3" />
          {label(935, 515, 'LAKEFLOW JOBS', 'fill-cyan-400', 9, 'middle', '700')}

          <a href={links.dailyRefreshJob} target="_blank" rel="noopener noreferrer">
            {box(795, 530, 138, 32, '#1e293b', '#06b6d4', 5)}
            {label(864, 546, 'Quarterly Data Load', 'fill-cyan-300', 7.5)}
            {label(864, 557, 'Orchestration Job', 'fill-slate-500', 6)}
          </a>

          <a href={links.batchScoringJob} target="_blank" rel="noopener noreferrer">
            {box(940, 530, 138, 32, '#1e293b', '#06b6d4', 5)}
            {label(1009, 546, 'Batch Credit Risk Scoring', 'fill-cyan-300', 7.5)}
            {label(1009, 557, 'On-demand Job', 'fill-slate-500', 6)}
          </a>

          <a href={links.quantAnalyticsJob} target="_blank" rel="noopener noreferrer">
            {box(795, 572, 138, 32, '#1e293b', '#06b6d4', 5)}
            {label(864, 588, 'Quant Analytics', 'fill-cyan-300', 7.5)}
            {label(864, 599, 'Risk Assessment Job', 'fill-slate-500', 6)}
          </a>

          {box(940, 572, 138, 32, '#1e293b', '#06b6d4', 5)}
          {label(1009, 588, 'DLT Pipeline Refresh', 'fill-cyan-300', 7.5)}
          {label(1009, 599, 'Triggered by Data Load', 'fill-slate-500', 6)}

          {/* ═══════════ GOVERNANCE FOOTER ═══════════ */}
          <rect x="10" y="635" width="1080" height="35" rx="8" fill="#0f172a" stroke="#8b5cf6" strokeWidth="0.5" strokeOpacity="0.2" />
          {label(550, 657, 'UNITY CATALOG  —  Governance  |  Lineage  |  Access Control  |  Data Discovery  |  Audit', 'fill-purple-400/60', 8, 'middle', '600')}

          {/* ═══════════ STATS BAR ═══════════ */}
          {[
            { x: 50, v: '14', l: 'Bronze Tables' },
            { x: 170, v: '13', l: 'Silver Tables' },
            { x: 280, v: '12', l: 'Gold Tables' },
            { x: 380, v: '3', l: 'ML Tables' },
            { x: 480, v: '3', l: 'Serving Endpoints' },
            { x: 610, v: '3', l: 'Lakeflow Jobs' },
            { x: 730, v: '896', l: 'Documents' },
            { x: 850, v: '2', l: 'DLT Pipelines' },
            { x: 970, v: '1', l: 'Foreign Catalog' },
          ].map((s) => (
            <g key={s.l}>
              {label(s.x, 700, s.v, 'fill-white', 13, 'middle', '700')}
              {label(s.x, 714, s.l, 'fill-slate-500', 7)}
            </g>
          ))}

          {/* ═══════════ CONNECTING FLOW ARROWS (gold layer → AI → consumption) ═══════════ */}
          {/* Gold → Features */}
          <path d="M555,315 L555,340 L102,340 L102,385" stroke="#eab308" strokeWidth="1" fill="none" markerEnd="url(#arr-f59e0b)" />
          {/* Gold → KA */}
          <path d="M615,315 L615,340 L657,340 L657,385" stroke="#eab308" strokeWidth="1" fill="none" markerEnd="url(#arr-f59e0b)" />
          {/* Gold → Supervisor (via Genie) */}
          <path d="M680,315 L680,340 L842,340 L842,385" stroke="#eab308" strokeWidth="1" fill="none" markerEnd="url(#arr-f59e0b)" />
          {/* Gold → Quant */}
          <path d="M700,315 L700,338 L1015,338 L1015,385" stroke="#eab308" strokeWidth="1" fill="none" markerEnd="url(#arr-f59e0b)" />

          {/* Predictions → Dashboard */}
          <path d="M477,455 L477,480 L107,480 L107,530" stroke="#8b5cf6" strokeWidth="1" fill="none" markerEnd="url(#arr-8b5cf6)" />
          {/* Supervisor → App (chat) */}
          <path d="M842,455 L842,480 L482,480 L482,530" stroke="#8b5cf6" strokeWidth="1" fill="none" markerEnd="url(#arr-8b5cf6)" />
        </svg>
      </div>
    </div>
  )
}

/* ── SQL Preview Block ────────────────────────────────────────────── */

const CROSS_JOIN_SQL = `SELECT g.ACCOUNT_ID AS fund_id, g.fund_name, g.AS_OF_DATE AS quarter,
       g.total_nav AS lakehouse_nav, l.total_nav AS legacy_nav,
       g.total_nav - l.total_nav AS nav_delta,
       g.pe_moic AS lakehouse_moic, l.moic AS legacy_moic
FROM   ironshore_capital_catalog.gold.fund_performance g
JOIN   ironshore_capital_catalog.legacy_dw.historical_fund_performance l
  ON   UPPER(TRIM(g.fund_name)) = UPPER(TRIM(l.fund_name))
 AND   CAST(g.AS_OF_DATE AS DATE) = CAST(l.reporting_date AS DATE)`

function SqlPreview() {
  const [expanded, setExpanded] = useState(false)
  return (
    <div className="glass-card overflow-hidden">
      <button
        onClick={() => setExpanded(!expanded)}
        className="flex w-full items-center justify-between border-b border-white/5 px-5 py-3 hover:bg-white/[0.02] transition-colors"
      >
        <div className="flex items-center gap-2">
          <div className="flex h-6 w-6 items-center justify-center rounded bg-emerald-500/10">
            <Zap className="h-3.5 w-3.5 text-emerald-400" />
          </div>
          <span className="text-sm font-semibold text-white">Cross-Catalog SQL</span>
          <span className="rounded-full bg-emerald-500/10 px-2 py-0.5 text-[9px] font-medium uppercase tracking-wider text-emerald-400 border border-emerald-500/20">
            Live Query
          </span>
        </div>
        {expanded ? <ChevronUp className="h-4 w-4 text-slate-400" /> : <ChevronDown className="h-4 w-4 text-slate-400" />}
      </button>
      {expanded && (
        <pre className="overflow-x-auto bg-[#0a0e17] px-5 py-4 text-[11px] leading-relaxed font-mono">
          <code>
            {CROSS_JOIN_SQL.split('\n').map((line, i) => {
              const highlighted = line
                .replace(/(SELECT|FROM|JOIN|ON|AND|AS|CAST|DATE|ROUND)/g, '<kw>$1</kw>')
                .replace(/(ironshore_capital_catalog\.gold\.\w+)/g, '<gold>$1</gold>')
                .replace(/(ironshore_capital_catalog\.legacy_dw\.\w+)/g, '<leg>$1</leg>')
              return (
                <span key={i} className="block">
                  <span className="inline-block w-6 text-right mr-3 text-slate-600 select-none">{i + 1}</span>
                  <span dangerouslySetInnerHTML={{
                    __html: highlighted
                      .replace(/<kw>/g, '<span class="text-purple-400 font-semibold">')
                      .replace(/<\/kw>/g, '</span>')
                      .replace(/<gold>/g, '<span class="text-amber-300">')
                      .replace(/<\/gold>/g, '</span>')
                      .replace(/<leg>/g, '<span class="text-blue-300">')
                      .replace(/<\/leg>/g, '</span>')
                  }} />
                </span>
              )
            })}
          </code>
        </pre>
      )}
    </div>
  )
}

/* ── Main Panel ───────────────────────────────────────────────────── */

export default function PlatformPanel() {
  const { data: legacyFunds, isLoading: loadingFunds, isFetching: fetchingFunds, refetch: refetchFunds } = useLegacyFundPerformance()
  const { data: legacyClients, isLoading: loadingClients, isFetching: fetchingClients, refetch: refetchClients } = useLegacyClientAccounts()
  const { data: crossJoin, isLoading: loadingCross, isFetching: fetchingCross, refetch: refetchCross } = useFederationCrossJoin()
  const toggleMask = useToggleColumnMasking()
  const [maskActive, setMaskActive] = useState(true)
  const [maskError, setMaskError] = useState('')

  const isLoading = loadingFunds || loadingClients

  // Latest fund performance from federation
  const latestFunds = (() => {
    if (!legacyFunds?.length) return []
    const byFund: Record<string, typeof legacyFunds[0]> = {}
    for (const f of legacyFunds) {
      if (!byFund[f.fund_id] || f.reporting_date > byFund[f.fund_id].reporting_date) {
        byFund[f.fund_id] = f
      }
    }
    return Object.values(byFund).sort((a, b) => b.total_nav - a.total_nav)
  })()

  // Cross-join: latest quarter per fund for the summary cards
  const crossJoinLatest = (() => {
    if (!crossJoin?.length) return []
    const byFund: Record<string, typeof crossJoin[0]> = {}
    for (const r of crossJoin) {
      if (!byFund[r.fund_id] || r.quarter > byFund[r.fund_id].quarter) {
        byFund[r.fund_id] = r
      }
    }
    return Object.values(byFund).sort((a, b) => b.lakehouse_nav - a.lakehouse_nav)
  })()

  // Cross-join: NAV over time for chart (pick one fund with most data points)
  const crossJoinTimeSeries = (() => {
    if (!crossJoin?.length) return []
    const counts: Record<string, number> = {}
    for (const r of crossJoin) counts[r.fund_id] = (counts[r.fund_id] ?? 0) + 1
    const bestFund = Object.entries(counts).sort((a, b) => b[1] - a[1])[0]?.[0]
    if (!bestFund) return []
    return crossJoin
      .filter((r) => r.fund_id === bestFund)
      .map((r) => ({
        ...r,
        quarter_label: r.quarter.slice(0, 7),
      }))
  })()

  function refreshFederationData() {
    void refetchCross()
    void refetchClients()
    void refetchFunds()
  }

  return (
    <div className="space-y-6 animate-fade-in">
      <ResourceRow types={['sql', 'pipeline', 'dashboard', 'genie', 'supervisor']} />

      {/* Full Platform Architecture */}
      <PlatformArchDiagram />

      {/* ── Federation Demo ───────────────────────────────────────── */}
      <div className="space-y-4">
        <div className="flex items-center gap-3">
          <h3 className="text-sm font-semibold text-white">Lakehouse Federation — Live Demo</h3>
          <span className="rounded-full bg-blue-500/10 px-2.5 py-0.5 text-[9px] font-medium uppercase tracking-wider text-blue-400 border border-blue-500/20">
            Cross-Catalog Queries
          </span>
        </div>

        {/* Connection metadata cards */}
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
          <div className="glass-card p-4">
            <div className="flex items-center gap-2 mb-2">
              <Database className="h-4 w-4 text-blue-400" />
              <span className="text-xs font-semibold text-white">Source System</span>
            </div>
            <p className="text-[11px] text-slate-300">Lakebase PostgreSQL</p>
            <p className="text-[10px] text-slate-500 font-mono mt-1">legacy-datawarehouse | us-east-2</p>
            <div className="mt-2 flex items-center gap-1.5">
              <span className="h-1.5 w-1.5 rounded-full bg-emerald-500"></span>
              <span className="text-[9px] text-emerald-400">Connected</span>
            </div>
          </div>
          <div className="glass-card p-4">
            <div className="flex items-center gap-2 mb-2">
              <ArrowRight className="h-4 w-4 text-purple-400" />
              <span className="text-xs font-semibold text-white">Connection</span>
            </div>
            <p className="text-[11px] text-slate-300">ironshore_legacy_lakebase_connection</p>
            <p className="text-[10px] text-slate-500 mt-1">Type: POSTGRESQL (Lakebase)</p>
            <div className="mt-2 flex items-center gap-1.5">
              <Shield className="h-3 w-3 text-purple-400" />
              <span className="text-[9px] text-purple-400">UC Governed</span>
            </div>
          </div>
          <div className="glass-card p-4">
            <div className="flex items-center gap-2 mb-2">
              <Database className="h-4 w-4 text-amber-400" />
              <span className="text-xs font-semibold text-white">Legacy Schema</span>
            </div>
            <p className="text-[11px] text-slate-300">ironshore_capital_catalog.legacy_dw</p>
            <p className="text-[10px] text-slate-500 mt-1">2 tables | synced from Lakebase</p>
            <div className="mt-2 flex items-center gap-1.5">
              <Zap className="h-3 w-3 text-amber-400" />
              <span className="text-[9px] text-amber-400">Zero-Copy Reads</span>
            </div>
          </div>
        </div>

        {/* SQL Preview */}
        <SqlPreview />

        {/* Cross-Catalog JOIN Results */}
        <div className="glass-card overflow-hidden">
          <div className="border-b border-white/5 px-5 py-3 flex justify-between items-center">
            <div className="flex items-center gap-2">
              <h4 className="text-sm font-semibold text-white">Cross-Catalog JOIN Results</h4>
              <span className="text-[10px] text-slate-500">
                gold.fund_performance ⨝ ironshore_capital_catalog.legacy_dw.historical_fund_performance
              </span>
            </div>
            <div className="flex items-center gap-3">
              {!fetchingCross && crossJoin && (
                <span className="text-[10px] text-slate-500">{crossJoin.length} rows</span>
              )}
              <button
                onClick={refreshFederationData}
                className="inline-flex items-center gap-1.5 rounded-md border border-emerald-500/20 bg-emerald-500/10 px-2.5 py-1 text-[10px] font-medium text-emerald-400 transition-colors hover:bg-emerald-500/15"
              >
                <RefreshCw className={`h-3 w-3 ${fetchingCross ? 'animate-spin' : ''}`} />
                Run Query
              </button>
            </div>
          </div>

          {loadingCross && !crossJoin ? (
            <div className="flex h-32 items-center justify-center">
              <div className="h-8 w-8 animate-spin rounded-full border-2 border-emerald-400 border-t-transparent" />
            </div>
          ) : (
            <>
              {/* Summary cards for latest quarter */}
              {crossJoinLatest.length > 0 && (
                <div className="grid grid-cols-1 gap-3 p-5 sm:grid-cols-3">
                  {crossJoinLatest.map((f) => (
                    <div key={f.fund_id} className="rounded-lg border border-white/5 bg-white/[0.02] p-4">
                      <p className="text-xs font-semibold text-white truncate">{f.fund_name}</p>
                      <p className="text-[10px] text-slate-500 mb-3">Latest: {f.quarter}</p>
                      <div className="grid grid-cols-2 gap-x-4 gap-y-2">
                        <div>
                          <p className="text-[9px] uppercase tracking-wider text-amber-400">Lakehouse NAV</p>
                          <p className="text-sm font-mono font-semibold text-white">{formatCurrency(f.lakehouse_nav, true)}</p>
                        </div>
                        <div>
                          <p className="text-[9px] uppercase tracking-wider text-blue-400">Legacy NAV</p>
                          <p className="text-sm font-mono font-semibold text-white">{formatCurrency(f.legacy_nav, true)}</p>
                        </div>
                        <div>
                          <p className="text-[9px] uppercase tracking-wider text-slate-400">Delta</p>
                          <p className={`text-sm font-mono font-semibold ${f.nav_delta >= 0 ? 'text-emerald-400' : 'text-red-400'}`}>
                            {f.nav_delta >= 0 ? '+' : ''}{formatCurrency(f.nav_delta, true)}
                          </p>
                        </div>
                        <div>
                          <p className="text-[9px] uppercase tracking-wider text-slate-400">MOIC (LH / Leg)</p>
                          <p className="text-sm font-mono font-semibold text-white">
                            {f.lakehouse_moic?.toFixed(2)}x / {f.legacy_moic?.toFixed(2)}x
                          </p>
                        </div>
                      </div>
                    </div>
                  ))}
                </div>
              )}

              {/* NAV comparison chart */}
              {crossJoinTimeSeries.length > 1 && (
                <div className="px-5 pb-5">
                  <h5 className="mb-3 text-xs font-semibold text-slate-300">
                    NAV Over Time — {crossJoinTimeSeries[0]?.fund_name ?? 'Fund'}
                    <span className="ml-2 text-[10px] font-normal text-slate-500">(Lakehouse vs Legacy)</span>
                  </h5>
                  <ResponsiveContainer width="100%" height={220}>
                    <LineChart data={crossJoinTimeSeries} margin={{ left: 10, right: 20 }}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                      <XAxis dataKey="quarter_label" tick={{ fontSize: 9, fill: '#94a3b8' }} />
                      <YAxis tickFormatter={(v) => formatCurrency(v, true)} tick={{ fontSize: 9, fill: '#94a3b8' }} />
                      <Tooltip
                        content={({ active, payload, label }) => (
                          <ChartTooltip active={active} payload={payload as any} label={label} formatter={(v) => formatCurrency(v)} />
                        )}
                      />
                      <Legend wrapperStyle={{ fontSize: 10 }} />
                      <Line type="monotone" dataKey="lakehouse_nav" name="Lakehouse (Gold)" stroke="#f59e0b" strokeWidth={2} dot={false} />
                      <Line type="monotone" dataKey="legacy_nav" name="Legacy DW" stroke="#3b82f6" strokeWidth={2} dot={false} strokeDasharray="5,3" />
                    </LineChart>
                  </ResponsiveContainer>
                </div>
              )}

              {/* Full results table */}
              <div className="border-t border-white/5">
                <div className="overflow-x-auto max-h-[320px] overflow-y-auto">
                  <table className="w-full text-left text-sm">
                    <thead className="sticky top-0 bg-surface-1">
                      <tr className="border-b border-white/5 text-[10px] uppercase tracking-wider text-slate-400">
                        <th className="px-4 py-2 font-medium">Fund</th>
                        <th className="px-4 py-2 font-medium">Quarter</th>
                        <th className="px-4 py-2 font-medium text-right">
                          <span className="text-amber-400">Lakehouse</span> NAV
                        </th>
                        <th className="px-4 py-2 font-medium text-right">
                          <span className="text-blue-400">Legacy</span> NAV
                        </th>
                        <th className="px-4 py-2 font-medium text-right">Delta</th>
                        <th className="px-4 py-2 font-medium text-right">LH MOIC</th>
                        <th className="px-4 py-2 font-medium text-right">Leg MOIC</th>
                        <th className="px-4 py-2 font-medium text-right">Positions</th>
                      </tr>
                    </thead>
                    <tbody>
                      {(crossJoin ?? []).slice(-24).map((r, i) => (
                        <tr key={i} className="border-b border-white/[0.03] hover:bg-white/[0.02]">
                          <td className="px-4 py-2 text-xs font-medium text-white whitespace-nowrap">{r.fund_name}</td>
                          <td className="px-4 py-2 text-xs text-slate-300 font-mono">{r.quarter}</td>
                          <td className="px-4 py-2 text-right text-xs font-mono text-amber-300">{formatCurrency(r.lakehouse_nav, true)}</td>
                          <td className="px-4 py-2 text-right text-xs font-mono text-blue-300">{formatCurrency(r.legacy_nav, true)}</td>
                          <td className={`px-4 py-2 text-right text-xs font-mono ${r.nav_delta >= 0 ? 'text-emerald-400' : 'text-red-400'}`}>
                            {r.nav_delta >= 0 ? '+' : ''}{formatCurrency(r.nav_delta, true)}
                          </td>
                          <td className="px-4 py-2 text-right text-xs font-mono text-slate-300">{r.lakehouse_moic?.toFixed(2)}x</td>
                          <td className="px-4 py-2 text-right text-xs font-mono text-slate-300">{r.legacy_moic?.toFixed(2)}x</td>
                          <td className="px-4 py-2 text-right text-xs font-mono text-slate-300">{r.num_positions}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            </>
          )}
        </div>
      </div>

      {/* Legacy DW Direct Queries */}
      <div>
        <h3 className="mb-3 text-sm font-semibold text-white">
          Legacy Data Warehouse — Direct Federation Queries
          <span className="ml-2 text-[10px] font-normal text-slate-500">
            (live queries against Lakebase PostgreSQL legacy DW — synthetic data)
          </span>
        </h3>

        {isLoading ? (
          <div className="flex h-32 items-center justify-center">
            <div className="h-8 w-8 animate-spin rounded-full border-2 border-accent-400 border-t-transparent" />
          </div>
        ) : (
          <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
            {/* Fund NAV Chart */}
            {latestFunds.length > 0 && (
              <div className="glass-card p-5">
                <h4 className="mb-4 text-sm font-semibold text-white">Fund NAV (Latest)</h4>
                <ResponsiveContainer width="100%" height={280}>
                  <BarChart data={latestFunds} layout="vertical" margin={{ left: 120, right: 20 }}>
                    <CartesianGrid strokeDasharray="3 3" />
                    <XAxis type="number" tickFormatter={(v) => formatCurrency(v, true)} />
                    <YAxis type="category" dataKey="fund_name" width={115} tick={{ fontSize: 10 }} />
                    <Tooltip
                      content={({ active, payload, label }) => (
                        <ChartTooltip active={active} payload={payload as any} label={label} formatter={(v) => formatCurrency(v)} />
                      )}
                    />
                    <Bar dataKey="total_nav" name="NAV" fill="#366A91" radius={[0, 4, 4, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            )}

            {/* Client Accounts Table */}
            <div className="glass-card overflow-hidden">
              <div className="border-b border-white/5 px-5 py-3 flex justify-between items-center">
                <h4 className="text-sm font-semibold text-white">Client Accounts (Active)</h4>
                <div className="flex items-center gap-3">
                  <button
                    onClick={refreshFederationData}
                    className="inline-flex items-center gap-1.5 rounded-md border border-blue-500/20 bg-blue-500/10 px-2.5 py-1 text-[10px] font-medium text-blue-400 transition-colors hover:bg-blue-500/15"
                  >
                    <RefreshCw className={`h-3 w-3 ${fetchingClients ? 'animate-spin' : ''}`} />
                    Refresh
                  </button>
                  <button
                    onClick={() => {
                      const action = maskActive ? 'unset' : 'set'
                      setMaskError('')
                      toggleMask.mutate(action, {
                        onSuccess: () => setMaskActive(!maskActive),
                        onError: (error) => {
                          const message = error instanceof Error ? error.message : `Failed to ${action} masks`
                          setMaskError(message)
                        },
                      })
                    }}
                    disabled={toggleMask.isPending}
                    className={`inline-flex items-center gap-1.5 rounded-md border px-3 py-1 text-[10px] font-semibold uppercase tracking-wider transition-all ${
                      toggleMask.isPending
                        ? 'border-slate-500/20 bg-slate-500/10 text-slate-400 cursor-wait'
                        : maskActive
                          ? 'border-red-500/30 bg-red-500/10 text-red-400 hover:bg-red-500/20'
                          : 'border-emerald-500/30 bg-emerald-500/10 text-emerald-400 hover:bg-emerald-500/20'
                    }`}
                  >
                    {toggleMask.isPending ? (
                      <RefreshCw className="h-3 w-3 animate-spin" />
                    ) : maskActive ? (
                      <Unlock className="h-3 w-3" />
                    ) : (
                      <Lock className="h-3 w-3" />
                    )}
                    {toggleMask.isPending
                      ? 'Updating...'
                      : maskActive
                        ? 'Remove Masks'
                        : 'Apply Masks'}
                  </button>
                  <div className={`inline-flex items-center gap-1.5 rounded-full border px-2 py-0.5 ${
                    maskActive
                      ? 'border-purple-500/20 bg-purple-500/10'
                      : 'border-amber-500/20 bg-amber-500/10'
                  }`}>
                    {maskActive ? (
                      <EyeOff className="h-3 w-3 text-purple-400" />
                    ) : (
                      <Eye className="h-3 w-3 text-amber-400" />
                    )}
                    <span className={`text-[9px] font-medium uppercase tracking-wider ${
                      maskActive ? 'text-purple-400' : 'text-amber-400'
                    }`}>
                      {maskActive ? 'PII Masked' : 'PII Visible'}
                    </span>
                  </div>
                  <a
                    href={links.goldClientAccounts}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="inline-flex items-center gap-1.5 rounded-full border border-emerald-500/20 bg-emerald-500/10 px-2 py-0.5 transition-colors hover:bg-emerald-500/20"
                  >
                    <span className="h-1.5 w-1.5 rounded-full bg-emerald-500"></span>
                    <span className="text-[9px] font-medium uppercase tracking-wider text-emerald-400">View in Catalog</span>
                    <ExternalLink className="h-2.5 w-2.5 text-emerald-400/60" />
                  </a>
                </div>
              </div>
              {maskError && (
                <div className="mx-5 mt-3 rounded-md border border-red-500/20 bg-red-500/10 px-3 py-2 text-xs text-red-300">
                  <span className="font-semibold text-red-400">Mask update failed:</span> {maskError}
                </div>
              )}
              <div className="overflow-y-auto max-h-[320px]">
                {loadingClients ? (
                  <div className="px-4 py-10 text-center text-xs text-slate-400">Loading client accounts…</div>
                ) : !legacyClients?.length ? (
                  <div className="px-4 py-10 text-center">
                    <div className="text-sm font-medium text-white">No active client accounts returned</div>
                    <div className="mt-1 text-xs text-slate-400">
                      Refresh the query or verify <span className="font-mono text-slate-300">{links.goldClientAccounts}</span> has active rows.
                    </div>
                  </div>
                ) : (
                  <table className="w-full text-left text-sm">
                    <thead className="sticky top-0 bg-surface-1">
                      <tr className="border-b border-white/5 text-xs uppercase tracking-wider text-slate-400">
                        <th className="px-4 py-2 font-medium">Client</th>
                        <th className="px-4 py-2 font-medium">Strategy</th>
                        <th className="px-4 py-2 font-medium">
                          <span className="flex items-center gap-1">
                            SSN
                            {maskActive
                              ? <EyeOff className="h-3 w-3 text-purple-400" />
                              : <Eye className="h-3 w-3 text-amber-400" />}
                          </span>
                        </th>
                        <th className="px-4 py-2 font-medium">
                          <span className="flex items-center gap-1">
                            Tax ID
                            {maskActive
                              ? <EyeOff className="h-3 w-3 text-purple-400" />
                              : <Eye className="h-3 w-3 text-amber-400" />}
                          </span>
                        </th>
                        <th className="px-4 py-2 font-medium text-right">AUM</th>
                      </tr>
                    </thead>
                    <tbody>
                      {legacyClients.slice(0, 20).map((c, i) => (
                        <tr key={i} className="border-b border-white/[0.03] hover:bg-white/[0.02]">
                          <td className="px-4 py-2">
                            <div className="font-medium text-white text-xs">{c.client_name}</div>
                            <div className="text-[10px] text-slate-500">{c.client_type}</div>
                          </td>
                          <td className="px-4 py-2 text-xs text-slate-300">{c.strategy}</td>
                          <td className="px-4 py-2 text-xs font-mono text-purple-300/70">{c.ssn ?? '—'}</td>
                          <td className="px-4 py-2 text-xs font-mono text-purple-300/70">{c.tax_id ?? '—'}</td>
                          <td className="px-4 py-2 text-right text-xs font-mono text-slate-300">
                            {formatCurrency(c.aum, true)}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                )}
              </div>
            </div>
          </div>
        )}
      </div>
    </div>
  )
}
