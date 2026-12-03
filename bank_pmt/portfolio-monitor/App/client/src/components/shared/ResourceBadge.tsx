import { ExternalLink } from 'lucide-react'
import { databricksLinks as links } from '@/lib/databricksLinks'

const RESOURCES = {
  sql: {
    label: 'DB SQL',
    href: links.sqlWarehouse,
    color: 'text-blue-400/60',
    bg: 'bg-blue-400/[0.06]',
    border: 'border-blue-400/10',
  },
  pipeline: {
    label: 'Lakehouse Pipeline',
    href: links.pipeline,
    color: 'text-amber-400/60',
    bg: 'bg-amber-400/[0.06]',
    border: 'border-amber-400/10',
  },
  'ai-pipeline': {
    label: 'AI Enrichment Pipeline',
    href: links.aiPipeline,
    color: 'text-purple-400/60',
    bg: 'bg-purple-400/[0.06]',
    border: 'border-purple-400/10',
  },
  'model-serving': {
    label: 'Model Serving',
    href: links.modelServing,
    color: 'text-purple-400/60',
    bg: 'bg-purple-400/[0.06]',
    border: 'border-purple-400/10',
  },
  supervisor: {
    label: 'Supervisor Agent',
    href: links.supervisor,
    color: 'text-cyan-400/60',
    bg: 'bg-cyan-400/[0.06]',
    border: 'border-cyan-400/10',
  },
  ka: {
    label: 'Knowledge Assistant',
    href: links.knowledgeAssistant,
    color: 'text-purple-400/60',
    bg: 'bg-purple-400/[0.06]',
    border: 'border-purple-400/10',
  },
  genie: {
    label: 'Genie Space',
    href: links.genie,
    color: 'text-emerald-400/60',
    bg: 'bg-emerald-400/[0.06]',
    border: 'border-emerald-400/10',
  },
  dashboard: {
    label: 'AI/BI Dashboard',
    href: links.dashboard,
    color: 'text-rose-400/60',
    bg: 'bg-rose-400/[0.06]',
    border: 'border-rose-400/10',
  },
  volume: {
    label: 'UC Volumes',
    href: links.volumeRoot,
    color: 'text-slate-400/60',
    bg: 'bg-slate-400/[0.06]',
    border: 'border-slate-400/10',
  },
  'batch-scoring': {
    label: 'Batch Scoring Job',
    href: links.batchScoringJob,
    color: 'text-emerald-400/60',
    bg: 'bg-emerald-400/[0.06]',
    border: 'border-emerald-400/10',
  },
  'quant-analytics': {
    label: 'Quant Analytics Job',
    href: links.quantAnalyticsJob,
    color: 'text-amber-400/60',
    bg: 'bg-amber-400/[0.06]',
    border: 'border-amber-400/10',
  },
  'gold-covenants': {
    label: 'Gold Table',
    href: links.goldCovenants,
    color: 'text-teal-400/60',
    bg: 'bg-teal-400/[0.06]',
    border: 'border-teal-400/10',
  },
} as const

type ResourceType = keyof typeof RESOURCES

export default function ResourceBadge({ type }: { type: ResourceType }) {
  const r = RESOURCES[type]
  return (
    <a
      href={r.href}
      target="_blank"
      rel="noopener noreferrer"
      className={`inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-[10px] font-medium tracking-wide transition-opacity hover:opacity-100 opacity-50 ${r.color} ${r.bg} ${r.border}`}
    >
      {r.label}
      <ExternalLink className="h-2.5 w-2.5" />
    </a>
  )
}

export function ResourceRow({ types }: { types: ResourceType[] }) {
  return (
    <div className="flex items-center gap-1.5">
      {types.map((t) => (
        <ResourceBadge key={t} type={t} />
      ))}
    </div>
  )
}
