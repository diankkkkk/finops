/** "Open in Databricks Workspace" — a header dropdown that tucks away every link to the real workspace
 * assets behind the demo, so none of them sits in the flow of the page.
 *
 * Degrades quietly: if the links cannot be built the button simply does not render, and the rest of the
 * app is unaffected. An entry is only listed when its asset is known (the dashboard appears once the
 * build job has registered the dashboard it found by name).
 */
import { useEffect, useRef, useState } from "react";
import { LinksPayload, useApi } from "../api";

const EXT = { target: "_blank", rel: "noreferrer noopener" } as const;

export default function AssetLinks() {
  const { data } = useApi<LinksPayload>("/api/links");
  const [open, setOpen] = useState(false);
  const root = useRef<HTMLDivElement>(null);
  const button = useRef<HTMLButtonElement>(null);

  // Close on an outside click or Escape (and hand focus back to the button), like any menu.
  useEffect(() => {
    if (!open) return;
    const onDown = (e: MouseEvent) => {
      if (root.current && !root.current.contains(e.target as Node)) setOpen(false);
    };
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") { setOpen(false); button.current?.focus(); }
    };
    document.addEventListener("mousedown", onDown);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("mousedown", onDown);
      document.removeEventListener("keydown", onKey);
    };
  }, [open]);

  if (!data || data.error) return null;
  // Ontology-backed agents first, the ungoverned control last, matching the order of the A/B tab.
  const agents = [...(data.agents ?? [])].sort(
    (a, b) => Number(a.kind === "raw") - Number(b.kind === "raw") || a.title.localeCompare(b.title));
  if (!data.genie_one_url && !data.dashboard_url && !data.schema_url && !agents.length) return null;

  const close = () => setOpen(false);

  return (
    <div className="ws-menu" ref={root}>
      <button ref={button} type="button" className="ws-menu-btn" aria-expanded={open}
              aria-controls="ws-menu-panel" onClick={() => setOpen((o) => !o)}>
        Open in Databricks Workspace <span aria-hidden="true">{open ? "▴" : "▾"}</span>
      </button>
      {open && (
        <div id="ws-menu-panel" className="ws-menu-panel">
          {data.genie_one_url && (
            <a href={data.genie_one_url} {...EXT} onClick={close}>Genie One ↗</a>
          )}
          {data.dashboard_url && (
            <a href={data.dashboard_url} {...EXT} onClick={close}>Loss Ratio &amp; Reserve Health dashboard ↗</a>
          )}
          {data.schema_url && (
            <a href={data.schema_url} {...EXT} onClick={close}>Tables &amp; metric views ↗</a>
          )}
          {!!agents.length && <div className="ws-menu-group">Genie Agents</div>}
          {agents.map((a) => (
            <a key={a.url} href={a.url} {...EXT} onClick={close}>
              {a.title} ↗
              <span className="ws-menu-tag">{a.kind === "raw" ? "no semantics" : "ontology-backed"}</span>
            </a>
          ))}
        </div>
      )}
    </div>
  );
}
