/**
 * Serialize the full Helix ontology — concept definitions, synonyms, parent
 * relationships, and external standard references — into machine-readable
 * formats. Subscribers can ingest these into their own data-modeling and
 * RAG pipelines to align Helix concepts with their internal taxonomy.
 */
import { PRODUCTS, type ProductConcept } from "@/lib/products";
import { METRIC_VIEWS, type MetricView } from "@/lib/metric-views";

const HELIX_NS = "https://helix.example.com/ontology#";

export type FlatConcept = ProductConcept & {
  /** Stable kebab-case URI fragment (e.g., "gics-sector"). */
  slug: string;
  /** Products this concept appears in. */
  appearsIn: { productId: string; productName: string }[];
  /** Certified Metric Views that implement (operationalize) this concept. */
  metricViews: MetricView[];
};

function slugify(s: string): string {
  return s
    .toLowerCase()
    .replace(/[^a-z0-9\s-]/g, "")
    .replace(/\s+/g, "-")
    .replace(/-+/g, "-")
    .replace(/^-|-$/g, "");
}

/** All concepts from all products, deduplicated by term, with appearsIn + metric-view back-refs. */
export function buildFlatConcepts(): FlatConcept[] {
  const map = new Map<string, FlatConcept>();
  for (const p of PRODUCTS) {
    if (!p.concepts) continue;
    for (const c of p.concepts) {
      const existing = map.get(c.term);
      if (existing) {
        if (!existing.appearsIn.some((a) => a.productId === p.id)) {
          existing.appearsIn.push({ productId: p.id, productName: p.name });
        }
      } else {
        map.set(c.term, {
          ...c,
          slug: slugify(c.term),
          appearsIn: [{ productId: p.id, productName: p.name }],
          metricViews: METRIC_VIEWS.filter((m) => m.implementsConcept === c.term),
        });
      }
    }
  }
  return [...map.values()].sort((a, b) => a.term.localeCompare(b.term));
}

/** JSON-LD serialization — SKOS-flavored concept scheme. */
export function toJsonLd(concepts: FlatConcept[]): string {
  const graph = concepts.map((c) => ({
    "@id": `${HELIX_NS}${c.slug}`,
    "@type": "skos:Concept",
    "skos:prefLabel": c.term,
    "skos:definition": c.definition,
    ...(c.aka && c.aka.length > 0 ? { "skos:altLabel": c.aka } : {}),
    ...(c.parent
      ? { "skos:broader": `${HELIX_NS}${slugify(c.parent)}` }
      : {}),
    ...(c.source ? { "dcterms:source": c.source } : {}),
    ...(c.standardRefs && c.standardRefs.length > 0
      ? {
          "skos:exactMatch": c.standardRefs.map((r) =>
            r.url ?? `urn:${r.standard.toLowerCase()}:${r.id}`,
          ),
          "helix:standardRefs": c.standardRefs.map((r) => ({
            "helix:standard": r.standard,
            "helix:id": r.id,
            ...(r.url ? { "helix:url": r.url } : {}),
          })),
        }
      : {}),
    "helix:appearsIn": c.appearsIn.map((a) => ({
      "helix:productId": a.productId,
      "helix:productName": a.productName,
    })),
  }));
  return JSON.stringify(
    {
      "@context": {
        skos: "http://www.w3.org/2004/02/skos/core#",
        dcterms: "http://purl.org/dc/terms/",
        helix: HELIX_NS,
      },
      "@id": `${HELIX_NS}HelixOntology`,
      "@type": "skos:ConceptScheme",
      "skos:prefLabel": "Helix Data Solutions Ontology",
      "skos:definition":
        "Cross-product ontology covering financial concepts surfaced in Helix data products, with mappings to FIBO, GICS, ISO, XBRL US GAAP, FRED, FRB, and other industry standards.",
      "@graph": graph,
    },
    null,
    2,
  );
}

/** RDF Turtle serialization — SKOS concept scheme, machine-readable. */
export function toTurtle(concepts: FlatConcept[]): string {
  const lines: string[] = [
    "@prefix skos: <http://www.w3.org/2004/02/skos/core#> .",
    "@prefix dcterms: <http://purl.org/dc/terms/> .",
    "@prefix helix: <https://helix.example.com/ontology#> .",
    "",
    "helix:HelixOntology",
    "    a skos:ConceptScheme ;",
    '    skos:prefLabel "Helix Data Solutions Ontology" ;',
    '    skos:definition "Cross-product ontology covering financial concepts surfaced in Helix data products, with mappings to FIBO, GICS, ISO, XBRL US GAAP, FRED, FRB, and other industry standards." .',
    "",
  ];

  for (const c of concepts) {
    const id = `helix:${c.slug}`;
    lines.push(`${id}`);
    lines.push(`    a skos:Concept ;`);
    lines.push(`    skos:inScheme helix:HelixOntology ;`);
    lines.push(`    skos:prefLabel ${escapeTurtle(c.term)} ;`);
    lines.push(`    skos:definition ${escapeTurtle(c.definition)} ;`);
    if (c.aka) {
      for (const a of c.aka) {
        lines.push(`    skos:altLabel ${escapeTurtle(a)} ;`);
      }
    }
    if (c.parent) {
      lines.push(`    skos:broader helix:${slugify(c.parent)} ;`);
    }
    if (c.source) {
      lines.push(`    dcterms:source ${escapeTurtle(c.source)} ;`);
    }
    if (c.standardRefs) {
      for (const r of c.standardRefs) {
        const target = r.url ? `<${r.url}>` : escapeTurtle(`urn:${r.standard.toLowerCase()}:${r.id}`);
        lines.push(`    skos:exactMatch ${target} ;`);
      }
    }
    if (c.appearsIn) {
      for (const a of c.appearsIn) {
        lines.push(`    helix:appearsIn helix:product-${a.productId} ;`);
      }
    }
    // Replace trailing semicolon with period.
    const last = lines.pop()!;
    lines.push(last.replace(/;$/, "."));
    lines.push("");
  }

  return lines.join("\n");
}

function escapeTurtle(s: string): string {
  const escaped = s.replace(/\\/g, "\\\\").replace(/"/g, '\\"');
  return `"${escaped}"`;
}
