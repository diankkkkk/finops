/** Decoder ring for the ontology component IDs (O1–O20).
 *
 * The 20 components of a complete Genie Ontology. The Maturity Ladder and the Health
 * scorecard tag rungs/rows with these IDs; this map turns a bare "O7" into a human label + one-liner.
 */
export const COMPONENTS: Record<string, { name: string; blurb: string }> = {
  O1:  { name: "Table & column comments", blurb: "Plain-language descriptions so an agent knows what each field means." },
  O2:  { name: "PK / FK constraints", blurb: "Declared key relationships so joins are correct, not guessed." },
  O3:  { name: "Metric views", blurb: "KPIs defined once in YAML — here, the six named loss-ratio bases." },
  O4:  { name: "Agent metadata", blurb: "Synonyms & display names so jargon like 'AY LR' resolves to the right measure." },
  O5:  { name: "Certification", blurb: "A trust tag marking an asset as vouched-for." },
  O6:  { name: "Deprecation", blurb: "A tag warning an asset is outdated, steering Genie away from it." },
  O7:  { name: "Domains", blurb: "Business-area grouping that scopes an agent to the right assets." },
  O8:  { name: "Subdomains", blurb: "A finer grouping within a domain (e.g. P&C Actuarial)." },
  O9:  { name: "Governed tags", blurb: "The tag primitive domains and subdomains are built on." },
  O10: { name: "Pages", blurb: "The authoritative written definition of a business term, which Genie One cites." },
  O11: { name: "Page synonyms", blurb: "Alternate names/acronyms attached to a Page's concept." },
  O12: { name: "Page related assets", blurb: "The tables & measures a Page links to as its sources." },
  O13: { name: "Genie Agents", blurb: "Curated natural-language interfaces over a specific set of data." },
  O14: { name: "Agent instructions", blurb: "Business rules encoded for the agent (e.g. 'GL is reported on an ultimate basis')." },
  O15: { name: "Verified answers", blurb: "Human-approved question/SQL pairs for the highest-stakes questions." },
  O16: { name: "Eval benchmark", blurb: "A fixed question set with expected answers, so quality is measured, not asserted." },
  O17: { name: "Genie One", blurb: "The single plain-English entry point for business users." },
  O18: { name: "Lineage", blurb: "The traced path from raw tables through to the answer." },
  O19: { name: "ABAC masks / row filters", blurb: "Per-user access controls that hold even through the AI layer." },
  O20: { name: "AI/BI dashboard", blurb: "A governed dashboard reading the same metric views the agents do." },
};

/** Split a rung's component string like "O10, O11, O12" into decoded entries. */
export function decodeComponents(s: string | null | undefined) {
  if (!s) return [];
  return s.split(",").map((t) => t.trim()).filter(Boolean)
    .map((id) => ({ id, ...(COMPONENTS[id] ?? { name: id, blurb: "" }) }));
}
