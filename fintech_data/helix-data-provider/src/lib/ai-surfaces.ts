import type { Product } from "./products";

export type AISurfaces = {
  /** Has a curated Genie space — natural-language Q&A in the UI (via the
   *  Conversation API). Genie spaces are NOT a managed MCP surface for
   *  Built-on Databricks; consumption is through the publisher's own UI. */
  genie: boolean;
  /**
   * Has a managed MCP surface — a Vector Search index exposed via the
   * Vector Search MCP server, or a registered UC function exposed via
   * the UC Functions MCP server. These tools are callable from
   * in-workspace agents (notebook agents, the Helix dock, LangChain
   * runtimes). External MCP clients land when the platform's OAuth
   * surface supports them.
   */
  mcp: boolean;
  /** Reachable via the Databricks SQL Statement Execution API, governed by UC grants. */
  rest: boolean;
};

export function getAiSurfaces(product: Product): AISurfaces {
  return {
    genie: !!product.genieUseCaseId,
    // MCP-callable iff the product has a Vector Search index or a
    // registered UC function. A Genie space alone does NOT make a product
    // MCP-callable — Genie isn't a managed MCP surface for built-on.
    mcp: product.id === "analyst-reports",
    rest: true,
  };
}

export const SURFACE_TOOLTIPS: Record<keyof AISurfaces, string> = {
  genie:
    "Genie — natural-language Q&A via a curated Genie space. Consumed in the publisher's UI (the /genie page) via the Conversation API. Not a managed MCP surface for built-on.",
  mcp:
    "MCP — Vector Search MCP and/or UC Functions MCP make this product callable as an agent tool from in-workspace runtimes today. External MCP clients (Claude Desktop, Cursor) land as the platform's OAuth surface supports them.",
  rest:
    "REST — reachable via the Databricks SQL Statement Execution API. Every UC-governed product gets this surface for free.",
};
