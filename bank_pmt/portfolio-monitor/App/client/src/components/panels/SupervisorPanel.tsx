import { useState } from 'react'
import { Bot, Search, MessageSquare, FileText, ArrowRight, Clock, Cpu, ExternalLink, Network, CheckCircle2 } from 'lucide-react'
import { ResourceRow } from '@/components/shared/ResourceBadge'

import { databricksLinks as links } from '@/lib/databricksLinks'

interface AgentNode {
  id: string
  name: string
  description: string
  icon: typeof Bot
  color: string
  bg: string
  href: string
  capabilities: string[]
}

const SUPERVISOR: AgentNode = {
  id: 'supervisor',
  name: 'Portfolio Supervisor',
  description: 'LangGraph + Opus 4.6 — routes queries to specialist tools',
  icon: Bot,
  color: 'text-accent-400',
  bg: 'bg-accent-400/10',
  href: links.supervisor,
  capabilities: [
    'Routes to KA or Genie based on query intent',
    'Synthesizes multi-tool responses with citations',
    'Maintains conversation context across turns',
    'Enforces PE terminology and formatting',
  ],
}

const TOOLS: AgentNode[] = [
  {
    id: 'ka',
    name: 'Knowledge Assistant',
    description: 'Document RAG over 214 quarterly packages',
    icon: FileText,
    color: 'text-blue-400',
    bg: 'bg-blue-400/10',
    href: links.knowledgeAssistant,
    capabilities: [
      'Vector search over financial statements, compliance certs, management letters',
      'Cites specific documents, pages, and paragraphs',
      'Cross-references management commentary with financial data',
      'Handles credit agreement clause lookup (cure rights, definitions)',
    ],
  },
  {
    id: 'genie',
    name: 'Genie Space',
    description: 'NL-to-SQL over 7 gold tables',
    icon: MessageSquare,
    color: 'text-emerald-400',
    bg: 'bg-emerald-400/10',
    href: links.genie,
    capabilities: [
      'Translates natural language to governed SQL',
      'Queries portfolio KPIs, covenants, fund performance, commentary',
      'Respects Unity Catalog permissions per user',
      'Returns structured data with PE terminology (leverage as "x", margins in bps)',
    ],
  },
]

const EXAMPLE_TRACES = [
  {
    traceId: 'f94a8b2c-1120',
    timestamp: '2026-04-23 14:42:10 UTC',
    query: 'Extract EBITDA add-back definitions from Trident Industrial\'s latest compliance cert and compare to Q1 Scorecard.',
    steps: [
      { tool: 'Knowledge Assistant', action: 'Search: Trident Industrial Compliance Certificate Q1 2026', latency: '2.8s', tokens: 450, spanId: 'sp-1092a' },
      { tool: 'Knowledge Assistant', action: 'Extract: Adjusted EBITDA definitions & add-backs (Section 4.1)', latency: '3.2s', tokens: 620, spanId: 'sp-1092b' },
      { tool: 'Genie', action: 'SQL query: Trident Industrial Q1 2026 Scorecard KPIs (EBITDA, Debt)', latency: '1.5s', tokens: 220, spanId: 'sp-1092c' },
      { tool: 'Supervisor', action: 'Compare: Reconcile extracted add-backs against reported Gold table EBITDA', latency: '4.5s', tokens: 890, spanId: 'sp-1092d' },
    ],
    totalLatency: '12.0s',
    totalTokens: 2180,
    status: 'SUCCESS'
  },
  {
    traceId: 'e71b2d4f-9982',
    timestamp: '2026-04-23 14:48:33 UTC',
    query: 'What caused Titan Aerospace\'s interest coverage decline in Q1? Check management commentary.',
    steps: [
      { tool: 'Genie', action: 'SQL query: Titan Aerospace interest coverage ratio trailing 4Q', latency: '1.4s', tokens: 210, spanId: 'sp-2041a' },
      { tool: 'Knowledge Assistant', action: 'Search: Titan Aerospace Management Letter Q1 2026', latency: '2.9s', tokens: 480, spanId: 'sp-2041b' },
      { tool: 'Knowledge Assistant', action: 'Search: Titan Aerospace Credit Agreement Section 7.4 (Interest Expense)', latency: '2.1s', tokens: 390, spanId: 'sp-2041c' },
      { tool: 'Supervisor', action: 'Synthesize: Identify one-time supply chain event impact on margins', latency: '3.8s', tokens: 760, spanId: 'sp-2041d' },
      { tool: 'Supervisor', action: 'Action: Route to Memo Drafting Agent for Q1 monitoring update', latency: '5.2s', tokens: 1120, spanId: 'sp-2041e' },
    ],
    totalLatency: '15.4s',
    totalTokens: 2960,
    status: 'SUCCESS'
  },
]

export default function SupervisorPanel() {
  const [selectedTrace, setSelectedTrace] = useState(0)
  const trace = EXAMPLE_TRACES[selectedTrace]

  return (
    <div className="space-y-6 animate-fade-in">
      <ResourceRow types={['supervisor', 'genie']} />

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        {/* Topology View */}
        <div className="glass-card flex flex-col p-6">
          <h2 className="mb-6 flex items-center gap-2 text-lg font-semibold text-white">
            <Network className="h-5 w-5 text-accent-400" />
            Agent Topology
          </h2>

          <div className="relative flex flex-1 flex-col items-center justify-center py-8">
            {/* Supervisor Node */}
            <div className={`relative z-10 w-full max-w-sm rounded-xl border border-accent-400/30 ${SUPERVISOR.bg} p-5 shadow-[0_0_30px_rgba(56,189,248,0.1)]`}>
              <div className="mb-3 flex items-start gap-3">
                <div className={`rounded-lg ${SUPERVISOR.bg} p-2 ${SUPERVISOR.color} ring-1 ring-inset ring-accent-400/20`}>
                  <SUPERVISOR.icon className="h-6 w-6" />
                </div>
                <div>
                  <h3 className="font-semibold text-white">{SUPERVISOR.name}</h3>
                  <a href={SUPERVISOR.href} target="_blank" rel="noreferrer" className="mt-1 flex items-center gap-1 text-[10px] text-accent-400 hover:underline">
                    ironshore-portfolio-supervisor <ExternalLink className="h-3 w-3" />
                  </a>
                </div>
              </div>
              <p className="mb-3 text-xs text-slate-300">{SUPERVISOR.description}</p>
              <ul className="space-y-1.5">
                {SUPERVISOR.capabilities.map((cap, i) => (
                  <li key={i} className="flex items-start gap-2 text-[10px] text-slate-400">
                    <div className="mt-1 h-1 w-1 rounded-full bg-accent-400/50" />
                    <span>{cap}</span>
                  </li>
                ))}
              </ul>
            </div>

            {/* Connection Lines */}
            <div className="relative h-16 w-full max-w-sm">
              <div className="absolute left-1/2 top-0 h-8 w-px bg-slate-700" />
              <div className="absolute left-[20%] right-[20%] top-8 h-px bg-slate-700" />
              <div className="absolute left-[20%] top-8 h-8 w-px bg-slate-700" />
              <div className="absolute right-[20%] top-8 h-8 w-px bg-slate-700" />
              {/* Animated pulses */}
              <div className="absolute left-1/2 top-0 h-3 w-px animate-[pulse-down_2s_ease-in-out_infinite] bg-accent-400 shadow-[0_0_8px_#38bdf8]" />
            </div>

            {/* Tool Nodes */}
            <div className="relative z-10 flex w-full max-w-2xl justify-between gap-6">
              {TOOLS.map((tool) => (
                <div key={tool.id} className={`flex-1 rounded-xl border border-white/5 ${tool.bg} p-5`}>
                  <div className="mb-3 flex items-start gap-3">
                    <div className={`rounded-lg ${tool.bg} p-2 ${tool.color} ring-1 ring-inset ring-white/10`}>
                      <tool.icon className="h-5 w-5" />
                    </div>
                    <div>
                      <h3 className="text-sm font-semibold text-white">{tool.name}</h3>
                      <a href={tool.href} target="_blank" rel="noreferrer" className={`mt-1 flex items-center gap-1 text-[10px] ${tool.color} hover:underline`}>
                        {tool.id === 'genie' ? 'genie/rooms/01f144a4592d1feb825f5e6e5d281da3' : tool.id === 'ka' ? 'ml/endpoints/ironshore-portfolio-supervisor' : tool.name} <ExternalLink className="h-3 w-3" />
                      </a>
                    </div>
                  </div>
                  <p className="mb-3 text-xs text-slate-300">{tool.description}</p>
                  <ul className="space-y-1.5">
                    {tool.capabilities.map((cap, i) => (
                      <li key={i} className="flex items-start gap-2 text-[10px] text-slate-400">
                        <div className={`mt-1 h-1 w-1 rounded-full ${tool.color.replace('text-', 'bg-')}`} />
                        <span>{cap}</span>
                      </li>
                    ))}
                  </ul>
                </div>
              ))}
            </div>
          </div>
        </div>

        {/* Traces View */}
        <div className="glass-card flex flex-col overflow-hidden">
          <div className="border-b border-white/5 p-6">
            <div className="flex items-center justify-between">
              <h2 className="flex items-center gap-2 text-lg font-semibold text-white">
                <Search className="h-5 w-5 text-accent-400" />
                MLflow Inference Traces
              </h2>
              <a href={`${links.workspace}/mlflow/experiments`} target="_blank" rel="noreferrer" className="flex items-center gap-1 text-xs text-accent-400 hover:underline">
                View in MLflow <ExternalLink className="h-3 w-3" />
              </a>
            </div>
          </div>

          <div className="flex border-b border-white/5 bg-white/[0.02]">
            {EXAMPLE_TRACES.map((t, i) => (
              <button
                key={i}
                onClick={() => setSelectedTrace(i)}
                className={`flex-1 px-4 py-3 text-left text-xs font-medium transition-colors ${
                  selectedTrace === i
                    ? 'border-b-2 border-accent-400 bg-white/[0.04] text-white'
                    : 'text-slate-400 hover:bg-white/[0.02] hover:text-slate-300'
                }`}
              >
                Trace {t.traceId.split('-')[0]}
              </button>
            ))}
          </div>

          <div className="flex-1 overflow-y-auto p-6">
            <div className="mb-6 rounded-lg border border-white/5 bg-surface-0 p-4">
              <div className="mb-3 flex items-center justify-between border-b border-white/5 pb-3">
                <span className="text-xs font-medium text-slate-400">User Query</span>
                <div className="flex items-center gap-3 text-[10px] text-slate-500 font-mono">
                  <span>Trace ID: {trace.traceId}</span>
                  <span>{trace.timestamp}</span>
                </div>
              </div>
              <p className="text-sm font-medium text-white">"{trace.query}"</p>
              
              <div className="mt-4 flex gap-4 border-t border-white/5 pt-4">
                <div className="flex items-center gap-1.5 text-xs text-slate-400">
                  <Clock className="h-3.5 w-3.5" /> {trace.totalLatency}
                </div>
                <div className="flex items-center gap-1.5 text-xs text-slate-400">
                  <Cpu className="h-3.5 w-3.5" /> {trace.totalTokens} tokens
                </div>
                <div className="flex items-center gap-1.5 text-xs text-emerald-400 ml-auto">
                  <CheckCircle2 className="h-3.5 w-3.5" /> {trace.status}
                </div>
              </div>
            </div>

            <div className="relative pl-4">
              <div className="absolute bottom-0 left-[11px] top-2 w-px bg-slate-700" />
              <div className="space-y-6">
                {trace.steps.map((step, i) => {
                  const isSupervisor = step.tool === 'Supervisor'
                  const isGenie = step.tool === 'Genie'
                  
                  return (
                    <div key={i} className="relative">
                      <div className={`absolute -left-[21px] top-1 h-3 w-3 rounded-full border-2 border-surface-0 ${
                        isSupervisor ? 'bg-accent-400' : isGenie ? 'bg-emerald-400' : 'bg-blue-400'
                      }`} />
                      <div className="rounded-lg border border-white/5 bg-white/[0.02] p-3 transition-colors hover:bg-white/[0.04]">
                        <div className="mb-1.5 flex items-center justify-between">
                          <span className={`text-xs font-semibold ${
                            isSupervisor ? 'text-accent-400' : isGenie ? 'text-emerald-400' : 'text-blue-400'
                          }`}>
                            {step.tool}
                          </span>
                          <div className="flex items-center gap-3 text-[10px] text-slate-500 font-mono">
                            <span>Span: {step.spanId}</span>
                            <span className="flex items-center gap-1"><Clock className="h-3 w-3" /> {step.latency}</span>
                            <span className="flex items-center gap-1"><Cpu className="h-3 w-3" /> {step.tokens}</span>
                          </div>
                        </div>
                        <p className="text-xs text-slate-300">{step.action}</p>
                      </div>
                    </div>
                  )
                })}
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  )
}
