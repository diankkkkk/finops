/**
 * Formal W3C OWL ontology schema for the Helix Data Solutions Ontology.
 *
 * Mirrors the S&P Global Marketplace Metadata Ontology (M2O) page format:
 * Ontology Overview, Prefixes, Object Properties, DataType Properties,
 * Annotation Properties, and Classes. Each item carries the metadata a
 * downstream RDF/OWL consumer needs (URI, domain, range, type, definition).
 *
 * The concept instances themselves still live in PRODUCTS (as ProductConcept
 * entries) and METRIC_VIEWS — those are the *individuals* of these classes.
 */

import { daysAgo } from "@/lib/relative-time";

export type PrefixDecl = {
  prefix: string;
  uri: string;
  description: string;
};

export type PropertyDecl = {
  /** Compact name, e.g., "helix:hasMetricView". */
  name: string;
  /** Full IRI. */
  iri: string;
  /** Class IRIs (compact) the property is defined on. */
  domain: string[];
  /** Class IRIs or XSD datatype IRIs (compact) the property targets. */
  range: string[];
  definition: string;
  /** Compact IRI of inverse property, if any. */
  inverseOf?: string;
  /** Compact IRIs of equivalent / mapped external properties. */
  equivalentTo?: string[];
};

export type AnnotationDecl = {
  name: string;
  iri: string;
  range: string[];
  definition: string;
};

export type ClassDecl = {
  name: string;
  iri: string;
  definition: string;
  /** Compact IRIs of superclasses. */
  subClassOf?: string[];
  /** Properties whose domain includes this class (compact names). */
  domainOf?: string[];
};

/* ── Ontology header ───────────────────────────────────────────────────── */

export const ONTOLOGY_META = {
  title: "Helix Data Solutions Ontology",
  shortCode: "HDSO",
  iri: "https://helix.example.com/ontology",
  versionIri: "https://helix.example.com/ontology/2026.2",
  versionInfo: "2026.2",
  created: "2025-09-01",
  modified: daysAgo(1),
  creator: "Helix Ontology Working Group",
  license: "CC BY 4.0",
  description:
    "Cross-product ontology covering financial concepts surfaced in Helix data products, with mappings to FIBO, GICS, ISO, XBRL US GAAP, FRED, FRB, and other industry standards.",
  imports: [
    { compact: "skos:", iri: "http://www.w3.org/2004/02/skos/core" },
    { compact: "fibo:", iri: "https://spec.edmcouncil.org/fibo/ontology/master/latest/" },
  ],
} as const;

/* ── Prefixes ──────────────────────────────────────────────────────────── */

export const PREFIXES: PrefixDecl[] = [
  { prefix: "helix",   uri: "https://helix.example.com/ontology#",                description: "Helix ontology (default)" },
  { prefix: "skos",    uri: "http://www.w3.org/2004/02/skos/core#",               description: "Simple Knowledge Organization System" },
  { prefix: "owl",     uri: "http://www.w3.org/2002/07/owl#",                     description: "Web Ontology Language" },
  { prefix: "rdf",     uri: "http://www.w3.org/1999/02/22-rdf-syntax-ns#",        description: "Resource Description Framework" },
  { prefix: "rdfs",    uri: "http://www.w3.org/2000/01/rdf-schema#",              description: "RDF Schema" },
  { prefix: "xsd",     uri: "http://www.w3.org/2001/XMLSchema#",                  description: "XML Schema datatypes" },
  { prefix: "dcterms", uri: "http://purl.org/dc/terms/",                          description: "Dublin Core Terms" },
  { prefix: "vann",    uri: "http://purl.org/vocab/vann/",                        description: "Vocabulary annotations" },
  { prefix: "fibo",    uri: "https://spec.edmcouncil.org/fibo/ontology/",         description: "Financial Industry Business Ontology (EDM Council)" },
];

/* ── Object Properties (relationships between classes) ─────────────────── */

export const OBJECT_PROPERTIES: PropertyDecl[] = [
  {
    name: "helix:implementsConcept",
    iri: "https://helix.example.com/ontology#implementsConcept",
    domain: ["helix:MetricView"],
    range: ["helix:Concept"],
    definition:
      "Asserts that a UC Metric View operationalizes a given ontology concept. Genie and AI/BI consumers can resolve the concept to its certified computation through this relation.",
    inverseOf: "helix:hasMetricView",
  },
  {
    name: "helix:hasMetricView",
    iri: "https://helix.example.com/ontology#hasMetricView",
    domain: ["helix:Concept"],
    range: ["helix:MetricView"],
    definition:
      "Connects a concept to one or more UC Metric Views that provide its canonical computation.",
    inverseOf: "helix:implementsConcept",
  },
  {
    name: "helix:appearsIn",
    iri: "https://helix.example.com/ontology#appearsIn",
    domain: ["helix:Concept"],
    range: ["helix:DataProduct"],
    definition:
      "Indicates that a concept is materialized in one or more columns of a Helix data product. Used to surface concept usage across the catalog.",
  },
  {
    name: "helix:sourceProduct",
    iri: "https://helix.example.com/ontology#sourceProduct",
    domain: ["helix:MetricView"],
    range: ["helix:DataProduct"],
    definition:
      "Identifies the data products that feed a metric view. Drives lineage from metric → raw tables.",
  },
  {
    name: "helix:mapsToStandard",
    iri: "https://helix.example.com/ontology#mapsToStandard",
    domain: ["helix:Concept"],
    range: ["helix:StandardReference"],
    definition:
      "Links a concept to an external standards body (FIBO, GICS, ISO, SEC, etc.) via a structured StandardReference.",
  },
  {
    name: "helix:standardBody",
    iri: "https://helix.example.com/ontology#standardBody",
    domain: ["helix:StandardReference"],
    range: ["helix:Standard"],
    definition:
      "Identifies the publishing authority for a standard reference (e.g., EDM Council for FIBO, ISO for ISO 8601).",
  },
  {
    name: "skos:broader",
    iri: "http://www.w3.org/2004/02/skos/core#broader",
    domain: ["helix:Concept"],
    range: ["helix:Concept"],
    definition:
      "Standard SKOS taxonomic relation. A is broader than B when B is a more specific case of A (parent in the concept hierarchy).",
  },
  {
    name: "skos:exactMatch",
    iri: "http://www.w3.org/2004/02/skos/core#exactMatch",
    domain: ["helix:Concept"],
    range: ["helix:Concept", "helix:StandardReference"],
    definition:
      "SKOS equivalence — asserts that the source concept means the same thing as the target (typically a FIBO class or other external standard).",
  },
  {
    name: "owl:imports",
    iri: "http://www.w3.org/2002/07/owl#imports",
    domain: ["owl:Ontology"],
    range: ["owl:Ontology"],
    definition:
      "Specifies that one ontology depends on another. Helix imports SKOS and FIBO for taxonomic and financial-industry semantics.",
  },
];

/* ── DataType Properties (literal-valued attributes) ───────────────────── */

export const DATATYPE_PROPERTIES: PropertyDecl[] = [
  {
    name: "skos:prefLabel",
    iri: "http://www.w3.org/2004/02/skos/core#prefLabel",
    domain: ["helix:Concept"],
    range: ["xsd:string"],
    definition: "Preferred human-readable display name for the concept (e.g., \"GICS Sector\").",
  },
  {
    name: "skos:altLabel",
    iri: "http://www.w3.org/2004/02/skos/core#altLabel",
    domain: ["helix:Concept"],
    range: ["xsd:string"],
    definition:
      "Synonym or alternative label (e.g., \"Sector\", \"Industry Sector\"). Multiple altLabels are allowed.",
  },
  {
    name: "skos:definition",
    iri: "http://www.w3.org/2004/02/skos/core#definition",
    domain: ["helix:Concept"],
    range: ["xsd:string"],
    definition:
      "Normative text definition of the concept — what it means in Helix's frame.",
  },
  {
    name: "dcterms:source",
    iri: "http://purl.org/dc/terms/source",
    domain: ["helix:Concept", "helix:Standard"],
    range: ["xsd:string"],
    definition:
      "Authority source for the concept or standard (e.g., \"S&P / MSCI\", \"Federal Reserve\").",
  },
  {
    name: "helix:standardId",
    iri: "https://helix.example.com/ontology#standardId",
    domain: ["helix:StandardReference"],
    range: ["xsd:string"],
    definition:
      "Identifier within the standard's namespace (e.g., FIBO class URI fragment, GICS code, ISO standard number).",
  },
  {
    name: "helix:measureExpression",
    iri: "https://helix.example.com/ontology#measureExpression",
    domain: ["helix:MetricView"],
    range: ["xsd:string"],
    definition:
      "SQL expression for a measure declared on the metric view (e.g., the aggregation that yields ytd_total_return_pct).",
  },
  {
    name: "helix:dimensionExpression",
    iri: "https://helix.example.com/ontology#dimensionExpression",
    domain: ["helix:MetricView"],
    range: ["xsd:string"],
    definition:
      "Expression resolving a dimension declared on a metric view (e.g., \"u.sector\" projecting GICS sector).",
  },
];

/* ── Annotation Properties (ontology + element metadata) ───────────────── */

export const ANNOTATION_PROPERTIES: AnnotationDecl[] = [
  {
    name: "dcterms:created",
    iri: "http://purl.org/dc/terms/created",
    range: ["xsd:date"],
    definition: "Date the ontology or element was first created.",
  },
  {
    name: "dcterms:modified",
    iri: "http://purl.org/dc/terms/modified",
    range: ["xsd:date"],
    definition: "Date the ontology or element was last revised.",
  },
  {
    name: "dcterms:creator",
    iri: "http://purl.org/dc/terms/creator",
    range: ["xsd:string"],
    definition: "Authoring team or individual responsible for the ontology / element.",
  },
  {
    name: "dcterms:license",
    iri: "http://purl.org/dc/terms/license",
    range: ["xsd:string"],
    definition: "Licensing terms attached to the ontology.",
  },
  {
    name: "owl:versionInfo",
    iri: "http://www.w3.org/2002/07/owl#versionInfo",
    range: ["xsd:string"],
    definition: "Human-readable version identifier (e.g., 2026.2).",
  },
  {
    name: "rdfs:comment",
    iri: "http://www.w3.org/2000/01/rdf-schema#comment",
    range: ["xsd:string"],
    definition: "Narrative description of the ontology or any class / property.",
  },
  {
    name: "vann:preferredNamespacePrefix",
    iri: "http://purl.org/vocab/vann/preferredNamespacePrefix",
    range: ["xsd:string"],
    definition: "Recommended short prefix for the ontology's namespace (\"helix\").",
  },
];

/* ── Classes ───────────────────────────────────────────────────────────── */

export const CLASSES: ClassDecl[] = [
  {
    name: "helix:Concept",
    iri: "https://helix.example.com/ontology#Concept",
    definition:
      "A semantic concept surfaced in Helix data products — a financial term, classification, or measurement unit with a definition, synonyms, and (often) mappings to industry standards.",
    subClassOf: ["skos:Concept"],
    domainOf: ["helix:appearsIn", "helix:hasMetricView", "helix:mapsToStandard", "skos:broader"],
  },
  {
    name: "helix:DataProduct",
    iri: "https://helix.example.com/ontology#DataProduct",
    definition:
      "A Helix data product — a curated Unity Catalog table (or view) listed in the catalog with schema, lineage, and consumption metadata.",
  },
  {
    name: "helix:MetricView",
    iri: "https://helix.example.com/ontology#MetricView",
    definition:
      "A Unity Catalog Metric View — a YAML-defined object declaring measures and dimensions on top of one or more DataProducts, tagged to the Concept it operationalizes.",
    domainOf: ["helix:implementsConcept", "helix:sourceProduct", "helix:measureExpression", "helix:dimensionExpression"],
  },
  {
    name: "helix:Standard",
    iri: "https://helix.example.com/ontology#Standard",
    definition:
      "An external industry standard (e.g., FIBO, GICS, ISO 8601, SEC EDGAR) referenced by Helix concepts via StandardReference.",
  },
  {
    name: "helix:StandardReference",
    iri: "https://helix.example.com/ontology#StandardReference",
    definition:
      "A structured pointer from a Helix concept to a specific identifier within an external Standard (e.g., a FIBO class IRI, a GICS code).",
    domainOf: ["helix:standardBody", "helix:standardId"],
  },
];
