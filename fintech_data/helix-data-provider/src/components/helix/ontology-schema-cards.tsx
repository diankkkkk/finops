import type {
  PropertyDecl,
  AnnotationDecl,
  ClassDecl,
} from "@/lib/ontology-schema";

/**
 * Reusable presentational cards for the W3C OWL ontology schema page.
 * Rendered server-side; no client state, so safe to import from any page.
 */

/** Two-column key/value row used in the Ontology Overview metadata panel. */
export function MetaRow({ k, v }: { k: string; v: React.ReactNode }) {
  return (
    <div className="grid grid-cols-[110px_1fr] gap-2 items-baseline">
      <dt className="text-[10.5px] uppercase tracking-wide font-semibold text-slate-500">{k}</dt>
      <dd className="text-slate-800 break-words">{v}</dd>
    </div>
  );
}

export function DomainRange({ label, items }: { label: string; items: string[] }) {
  return (
    <div>
      <div className="uppercase tracking-wide font-semibold text-slate-500 mb-0.5">{label}</div>
      <div className="flex flex-wrap gap-1">
        {items.map((it) => (
          <span
            key={it}
            className="font-mono text-[10.5px] px-1.5 py-0.5 rounded bg-slate-100 text-slate-700"
          >
            {it}
          </span>
        ))}
      </div>
    </div>
  );
}

export function PropertyCard({ prop }: { prop: PropertyDecl }) {
  return (
    <div className="border border-slate-200 rounded-md bg-white p-3">
      <div className="font-mono text-[12px] font-semibold text-slate-900">{prop.name}</div>
      <div className="font-mono text-[10px] text-slate-400 break-all mb-1.5">{prop.iri}</div>
      <p className="text-[11.5px] text-slate-600 leading-snug mb-2">{prop.definition}</p>
      <div className="grid grid-cols-2 gap-2 text-[10.5px]">
        <DomainRange label="Domain" items={prop.domain} />
        <DomainRange label="Range"  items={prop.range} />
      </div>
      {(prop.inverseOf || prop.equivalentTo) && (
        <div className="mt-2 pt-2 border-t border-slate-100 text-[10.5px] text-slate-500 space-y-0.5">
          {prop.inverseOf && (
            <div>
              <span className="uppercase tracking-wide font-semibold mr-1">Inverse of:</span>
              <span className="font-mono text-slate-700">{prop.inverseOf}</span>
            </div>
          )}
          {prop.equivalentTo && prop.equivalentTo.length > 0 && (
            <div>
              <span className="uppercase tracking-wide font-semibold mr-1">Equivalent:</span>
              <span className="font-mono text-slate-700">{prop.equivalentTo.join(", ")}</span>
            </div>
          )}
        </div>
      )}
    </div>
  );
}

export function AnnotationCard({ ann }: { ann: AnnotationDecl }) {
  return (
    <div className="border border-slate-200 rounded-md bg-white p-3">
      <div className="font-mono text-[12px] font-semibold text-slate-900">{ann.name}</div>
      <div className="font-mono text-[10px] text-slate-400 break-all mb-1.5">{ann.iri}</div>
      <p className="text-[11.5px] text-slate-600 leading-snug mb-2">{ann.definition}</p>
      <DomainRange label="Range" items={ann.range} />
    </div>
  );
}

export function ClassCard({ cls }: { cls: ClassDecl }) {
  return (
    <div className="border border-slate-200 rounded-md bg-white p-3">
      <div className="font-mono text-[12px] font-semibold text-slate-900">{cls.name}</div>
      <div className="font-mono text-[10px] text-slate-400 break-all mb-1.5">{cls.iri}</div>
      <p className="text-[11.5px] text-slate-600 leading-snug mb-2">{cls.definition}</p>
      {cls.subClassOf && cls.subClassOf.length > 0 && (
        <div className="text-[10.5px] mb-1.5">
          <span className="uppercase tracking-wide font-semibold text-slate-500 mr-1">
            Subclass of:
          </span>
          {cls.subClassOf.map((s) => (
            <span
              key={s}
              className="font-mono text-[10.5px] px-1.5 py-0.5 rounded bg-slate-100 text-slate-700 mr-1"
            >
              {s}
            </span>
          ))}
        </div>
      )}
      {cls.domainOf && cls.domainOf.length > 0 && (
        <div className="text-[10.5px]">
          <span className="uppercase tracking-wide font-semibold text-slate-500 mr-1">
            In domain of:
          </span>
          <div className="flex flex-wrap gap-1 mt-0.5">
            {cls.domainOf.map((p) => (
              <span
                key={p}
                className="font-mono text-[10.5px] px-1.5 py-0.5 rounded bg-blue-50 text-[color:var(--brand-topbar)]"
              >
                {p}
              </span>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
