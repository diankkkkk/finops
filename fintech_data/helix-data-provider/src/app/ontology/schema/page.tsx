import Link from "next/link";
import { Download, FileCode2 } from "lucide-react";
import { ModulePage, SectionCard } from "@/components/helix/module-page";
import { WhyDatabricks } from "@/components/helix/why-databricks";
import { BrandedText } from "@/components/helix/branded-text";
import {
  ONTOLOGY_META,
  PREFIXES,
  OBJECT_PROPERTIES,
  DATATYPE_PROPERTIES,
  ANNOTATION_PROPERTIES,
  CLASSES,
} from "@/lib/ontology-schema";
import {
  MetaRow,
  PropertyCard,
  AnnotationCard,
  ClassCard,
} from "@/components/helix/ontology-schema-cards";

/**
 * Formal W3C OWL ontology documentation. Mirrors the structure tools like
 * LODE / Widoco / Pylode produce: Overview, Prefixes, Object Properties,
 * DataType Properties, Annotation Properties, Classes.
 *
 * The live catalog (concept instances + certified metrics) lives at
 * /ontology — link is in the toolbar.
 */
export default function OntologySchemaPage() {
  return (
      <ModulePage
        breadcrumb={[
          { label: "Ontology", href: "/ontology" },
          { label: "Schema" },
        ]}
        title="Helix Ontology Schema"
        blurb="Formal W3C OWL documentation for the Helix Data Solutions Ontology. Browse the classes, object and datatype properties, and namespace prefixes — or download the full ontology as JSON-LD or RDF Turtle."
        toolbar={
          <div className="flex items-center gap-2">
            <WhyDatabricks sectionId="ontology" />
            <Link
              href="/ontology"
              className="h-8 px-3 inline-flex items-center gap-1.5 text-[12.5px] rounded border border-slate-300 hover:bg-slate-50 text-slate-700"
            >
              View Catalog
            </Link>
            <a
              href="/api/ontology/json-ld"
              className="h-8 px-3 inline-flex items-center gap-1.5 text-[12.5px] rounded border border-slate-300 hover:bg-slate-50 text-slate-700"
            >
              <FileCode2 className="h-3.5 w-3.5" />
              JSON-LD
              <Download className="h-3 w-3 text-slate-400" />
            </a>
            <a
              href="/api/ontology/turtle"
              className="h-8 px-3 inline-flex items-center gap-1.5 text-[12.5px] rounded border border-slate-300 hover:bg-slate-50 text-slate-700"
            >
              <FileCode2 className="h-3.5 w-3.5" />
              RDF Turtle
              <Download className="h-3 w-3 text-slate-400" />
            </a>
          </div>
        }
      >
        {/* Ontology Overview */}
        <div className="mb-5">
          <SectionCard title="Ontology Overview">
            <div className="grid grid-cols-1 lg:grid-cols-[1fr_320px] gap-6">
              <div>
                <p className="text-[13px] text-slate-700 leading-relaxed mb-3">
                  <BrandedText>{ONTOLOGY_META.description}</BrandedText>
                </p>
                <p className="text-[12.5px] text-slate-600 leading-relaxed">
                  <BrandedText>The ontology is published as a governed Unity Catalog object (Delta-backed) and serialized to JSON-LD + RDF Turtle for downstream consumers. Concepts carry FIBO / GICS / ISO mappings (human + machine alignment) and are linked to the certified UC Metric Views that operationalize them — so &quot;YTD return&quot; means the same thing in Helix Genie, an AI/BI dashboard tile, or a subscriber&apos;s own SQL.</BrandedText>
                </p>
              </div>
              <dl className="text-[12px] space-y-1.5 bg-slate-50 border border-slate-200 rounded-md p-4 h-fit">
                <MetaRow k="IRI"            v={<span className="font-mono text-[11px] break-all">{ONTOLOGY_META.iri}</span>} />
                <MetaRow k="Version IRI"    v={<span className="font-mono text-[11px] break-all">{ONTOLOGY_META.versionIri}</span>} />
                <MetaRow k="Version"        v={ONTOLOGY_META.versionInfo} />
                <MetaRow k="Created"        v={ONTOLOGY_META.created} />
                <MetaRow k="Last modified"  v={ONTOLOGY_META.modified} />
                <MetaRow k="Creator"        v={<BrandedText>{ONTOLOGY_META.creator}</BrandedText>} />
                <MetaRow k="License"        v={ONTOLOGY_META.license} />
                <MetaRow
                  k="Imports"
                  v={
                    <div className="flex flex-col gap-0.5">
                      {ONTOLOGY_META.imports.map((imp) => (
                        <span key={imp.compact} className="font-mono text-[11px] break-all">
                          {imp.compact}{" "}
                          <a
                            href={imp.iri}
                            target="_blank"
                            rel="noopener noreferrer"
                            className="text-[color:var(--brand-topbar)] hover:underline break-all"
                          >
                            {imp.iri}
                          </a>
                        </span>
                      ))}
                    </div>
                  }
                />
              </dl>
            </div>
          </SectionCard>
        </div>

        {/* Prefixes */}
        <div className="mb-5">
          <SectionCard title="Prefixes Used">
            <div className="overflow-x-auto">
              <table className="w-full text-[12px]">
                <thead>
                  <tr className="text-left text-[10.5px] font-semibold uppercase tracking-wide text-slate-500 border-b border-slate-200">
                    <th className="py-2 pr-3">Prefix</th>
                    <th className="py-2 pr-3">Namespace IRI</th>
                    <th className="py-2 pr-3">Description</th>
                  </tr>
                </thead>
                <tbody>
                  {PREFIXES.map((p) => (
                    <tr key={p.prefix} className="border-b border-slate-100">
                      <td className="py-1.5 pr-3 font-mono font-semibold text-slate-900">
                        {p.prefix}:
                      </td>
                      <td className="py-1.5 pr-3 font-mono text-[11px] text-slate-700 break-all">
                        {p.uri}
                      </td>
                      <td className="py-1.5 pr-3 text-slate-600">{p.description}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </SectionCard>
        </div>

        {/* Object Properties */}
        <div className="mb-5">
          <SectionCard
            title="Object Properties"
            action={
              <span className="text-[11px] text-slate-500">
                Relations between classes — e.g., a Concept hasMetricView a MetricView.
              </span>
            }
          >
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-3">
              {OBJECT_PROPERTIES.map((p) => (
                <PropertyCard key={p.iri} prop={p} />
              ))}
            </div>
          </SectionCard>
        </div>

        {/* DataType Properties */}
        <div className="mb-5">
          <SectionCard
            title="DataType Properties"
            action={
              <span className="text-[11px] text-slate-500">
                Properties whose value is a literal (string, date, number).
              </span>
            }
          >
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-3">
              {DATATYPE_PROPERTIES.map((p) => (
                <PropertyCard key={p.iri} prop={p} />
              ))}
            </div>
          </SectionCard>
        </div>

        {/* Annotation Properties */}
        <div className="mb-5">
          <SectionCard
            title="Annotation Properties"
            action={
              <span className="text-[11px] text-slate-500">
                Metadata about the ontology and its elements.
              </span>
            }
          >
            <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
              {ANNOTATION_PROPERTIES.map((a) => (
                <AnnotationCard key={a.iri} ann={a} />
              ))}
            </div>
          </SectionCard>
        </div>

        {/* Classes */}
        <div className="mb-5">
          <SectionCard
            title="Classes"
            action={
              <span className="text-[11px] text-slate-500">
                {CLASSES.length} classes ·{" "}
                <Link href="/ontology" className="text-[color:var(--brand-topbar)] hover:underline">
                  see instances in the Catalog
                </Link>
              </span>
            }
          >
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-3">
              {CLASSES.map((c) => (
                <ClassCard key={c.iri} cls={c} />
              ))}
            </div>
          </SectionCard>
        </div>
      </ModulePage>
  );
}
