import { Badge, Sparkles } from 'lucide-react';

/** The single "agentic" mark used pervasively wherever content is AI-synthesized.
 *  Sparkles is our agentic glyph — reused verbatim so every AI-generated surface
 *  reads as the same capability. Pair it with a card title (or an individual
 *  synthesized item when there is no title) to signal "this was produced by the
 *  agent layer". */
export function AgenticIcon({
  size = 15,
  className = 'text-primary',
  strokeWidth,
}: {
  size?: number;
  className?: string;
  strokeWidth?: number;
}) {
  return <Sparkles size={size} strokeWidth={strokeWidth} className={className} />;
}

/** The "governed agentic" mark: the scalloped seal (Lucide `Badge`) drawn AROUND
 *  the agentic Sparkles glyph. The seal is the boundary/governance ring; the
 *  Sparkles inside is the same agentic mark used everywhere else — together they
 *  read as "AI, bounded by the Meridian Partners Responsible-AI framework". Replaces
 *  the older squiggle-around-a-checkmark so governance clearly wraps the *agent*,
 *  not a generic approval. */
export function GovernedAgenticIcon({
  size = 20,
  className = 'text-[color:var(--logo-brand)]',
  strokeWidth = 1.75,
}: {
  size?: number;
  className?: string;
  strokeWidth?: number;
}) {
  // The Sparkles sits at ~55% of the seal so it nests inside the scalloped ring.
  const inner = Math.round(size * 0.52);
  return (
    <span className="relative inline-flex items-center justify-center" style={{ width: size, height: size }}>
      <Badge size={size} strokeWidth={strokeWidth} className={className} />
      <Sparkles
        size={inner}
        strokeWidth={strokeWidth}
        className={`absolute left-1/2 top-1/2 -translate-x-1/2 -translate-y-1/2 ${className}`}
      />
    </span>
  );
}
