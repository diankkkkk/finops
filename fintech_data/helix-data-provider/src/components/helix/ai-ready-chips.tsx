import type { Product } from "@/lib/products";
import { getAiSurfaces, SURFACE_TOOLTIPS, type AISurfaces } from "@/lib/ai-surfaces";

const ORDER: (keyof AISurfaces)[] = ["genie", "mcp", "rest"];
const LABEL: Record<keyof AISurfaces, string> = {
  genie: "Genie",
  mcp: "MCP",
  rest: "REST",
};

const ON_STYLE: Record<keyof AISurfaces, { pill: string; dot: string }> = {
  // Blue — matches the Helix brand and signals natural-language Q&A.
  genie: {
    pill: "border-blue-200 bg-blue-50 text-blue-700",
    dot: "bg-blue-500",
  },
  // Violet — distinct from the brand blue; signals agent/tool callability.
  mcp: {
    pill: "border-violet-200 bg-violet-50 text-violet-700",
    dot: "bg-violet-500",
  },
  // Slate — foundational/always-on, deliberately quieter than the other two.
  rest: {
    pill: "border-slate-200 bg-slate-50 text-slate-700",
    dot: "bg-slate-500",
  },
};

const OFF_STYLE = {
  pill: "border-slate-200 bg-slate-50 text-slate-400",
  dot: "bg-slate-300",
};

/**
 * Tiny chip group indicating which AI access surfaces a product has lit.
 *
 * Renders three pills (Genie · MCP · REST), each colour-coded to its
 * surface — Genie blue, MCP violet, REST slate — with a tooltip per pill.
 * Unlit pills are dimmed slate.
 */
export function AIReadyChips({
  product,
  size = "md",
}: {
  product: Product;
  size?: "sm" | "md";
}) {
  const surfaces = getAiSurfaces(product);
  const padding = size === "sm" ? "px-1.5 py-[1px]" : "px-2 py-0.5";
  const textSize = size === "sm" ? "text-[10px]" : "text-[10.5px]";
  const dotSize = size === "sm" ? "h-1.5 w-1.5" : "h-2 w-2";

  return (
    <span className="inline-flex items-center gap-1">
      {ORDER.map((key) => {
        const on = surfaces[key];
        const style = on ? ON_STYLE[key] : OFF_STYLE;
        return (
          <span
            key={key}
            title={SURFACE_TOOLTIPS[key]}
            className={`inline-flex items-center gap-1 ${padding} ${textSize} font-medium rounded-full border ${style.pill}`}
          >
            <span className={`${dotSize} rounded-full ${style.dot}`} />
            {LABEL[key]}
          </span>
        );
      })}
    </span>
  );
}
