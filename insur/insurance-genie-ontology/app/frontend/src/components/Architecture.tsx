/** Detailed architecture for the Background tab, driven live by /api/architecture:
 *   - ErDiagram     : the medallion star schema as an ER diagram. Four columns (bronze → silver →
 *                     gold facts → gold dimensions), solid arrows for the real foreign keys, dotted
 *                     grey arrows for bronze→silver lineage, and a toggleable overlay of dotted edges
 *                     from each metric view to the source tables it reads (parsed server-side from
 *                     the view YAML — so "which tables back this metric view" is answered, not guessed).
 *   - DomainMatrix  : an asset × domain/subdomain grid, using the same ◆ diamond + color as the ER
 *                     boxes for consistency.
 *
 * Table boxes use <foreignObject> so names wrap inside the box (no bleeding) and use the theme font.
 */
import { useState } from "react";
import { useApi } from "../api";
import { Card, ErrorState, Loading } from "./Common";

interface ArchPayload {
  tables: { name: string; layer: string; table_type: string; comment: string;
            domains: string[]; subdomains: string[] }[];
  fks: { child_table: string; child_col: string; parent_table: string; parent_col: string }[];
  metric_views: { name: string; certification: string | null; sources: string[] }[];
  pages_count: number;
  pages_by_asset: Record<string, string[]>;
  errors?: string[];
}

const subLabel = (t: string) => t.split("/").pop()!.replace(/^P&C\s*/, "");
const SUB_COLOR: Record<string, string> = {
  Actuarial: "var(--nw-green)",
  Claims: "var(--nw-blue)",
  Underwriting: "var(--nw-amber)",
  Reinsurance: "#b78cf0",
};
const tagColor = (t: { domains: string[]; subdomains: string[] }) => {
  const s = t.subdomains[0];
  if (s) return SUB_COLOR[subLabel(s)] ?? "var(--nw-muted)";
  if (t.domains.length) return "var(--nw-blue)";
  return "var(--nw-line)";
};

/* ------------------------------------------------------------------ ER diagram */

const COL_OF = (n: string) =>
  n.startsWith("brz_") ? 0 : n.startsWith("slv_") ? 1
  : n.startsWith("gld_fact_") ? 2 : n.startsWith("gld_dim_") ? 3 : -1;

const COL_X = [14, 266, 520, 790];     // left x per column (viewBox units)
const COL_LABEL = ["Bronze (raw)", "Silver (conformed)", "Gold — facts", "Gold — dimensions"];
const BOX_W = 232, BOX_H = 50, ROW_H = 60;
// Two bands sit above the tables: Pages (top) and metric views (below Pages).
const PAGES_Y = 8, PAGES_H = 34;
const MV_Y = PAGES_Y + PAGES_H + 16, MV_H = 40, BAND_GAP = 26;
const TOP = MV_Y + MV_H + BAND_GAP + 20;     // first table row y (room for column labels)
const VBW = 1040;

type Rect = { x: number; y: number; w: number; h: number };

function ErDiagram({ data }: { data: ArchPayload }) {
  // Overlay selector. null = clean ER; "all" = all metric-view links; "pages" = Page references;
  // otherwise a single metric-view name.
  const [mvSel, setMvSel] = useState<string | null>(null);
  const pageActive = mvSel === "pages";

  // Lay out ER tables: group by column, sort, assign a row index each.
  const erTables = data.tables.filter((t) => COL_OF(t.name) >= 0);
  const byCol: Record<number, typeof erTables> = { 0: [], 1: [], 2: [], 3: [] };
  erTables.forEach((t) => byCol[COL_OF(t.name)].push(t));
  Object.values(byCol).forEach((list) => list.sort((a, b) => a.name.localeCompare(b.name)));

  const rect: Record<string, Rect> = {};
  Object.entries(byCol).forEach(([c, list]) =>
    list.forEach((t, i) => {
      rect[t.name] = { x: COL_X[+c], y: TOP + i * ROW_H, w: BOX_W, h: BOX_H };
    }));

  const maxRows = Math.max(...Object.values(byCol).map((l) => l.length), 1);
  const tablesBottom = TOP + maxRows * ROW_H;
  const height = tablesBottom + 16;

  // Metric-view band positions (evenly across the top).
  const mvs = data.metric_views;
  const mvW = Math.min(196, (VBW - 20) / mvs.length - 8);
  const mvRect: Record<string, Rect> = {};
  mvs.forEach((v, i) => {
    const x = 10 + i * ((VBW - 20) / mvs.length) + ((VBW - 20) / mvs.length - mvW) / 2;
    mvRect[v.name] = { x, y: MV_Y, w: mvW, h: MV_H };
  });

  const cx = (r: Rect) => r.x + r.w / 2;
  const cy = (r: Rect) => r.y + r.h / 2;

  // FK edge: horizontal, routed by column order; same-column edges bend out to the left.
  const fkPath = (c: string, p: string) => {
    const a = rect[c], b = rect[p];
    if (!a || !b) return null;
    if (COL_OF(c) === COL_OF(p)) {
      const bend = a.x - 20;
      return `M${a.x},${cy(a)} C${bend},${cy(a)} ${bend},${cy(b)} ${b.x},${cy(b)}`;
    }
    const l2r = COL_OF(p) > COL_OF(c);
    const x1 = l2r ? a.x + a.w : a.x, x2 = l2r ? b.x : b.x + b.w;
    const mx = (x1 + x2) / 2;
    return `M${x1},${cy(a)} C${mx},${cy(a)} ${mx},${cy(b)} ${x2},${cy(b)}`;
  };

  // Bronze → silver lineage (and brz_agency → the agency dimension), dotted.
  const lineage: [string, string][] = [];
  byCol[0].forEach((t) => {
    const slv = "slv_" + t.name.slice(4);
    if (rect[slv]) lineage.push([t.name, slv]);
    else if (t.name === "brz_agency" && rect["gld_dim_agency"]) lineage.push([t.name, "gld_dim_agency"]);
  });

  // Metric view → source table, vertical dotted edge from mv bottom to table top.
  // Vertical dotted edge from a top-band node's bottom to a target box's top.
  const vEdge = (a: Rect, b: Rect, fromX?: number) => {
    const x1 = fromX ?? cx(a), y1 = a.y + a.h, x2 = cx(b), y2 = b.y;
    const my = (y1 + y2) / 2;
    return `M${x1},${y1} C${x1},${my} ${x2},${my} ${x2},${y2}`;
  };
  const activeMvs = mvSel === "all" ? mvs.map((v) => v.name)
    : (mvSel && mvSel !== "pages") ? [mvSel] : [];

  // Pages band: a single node that references governed assets. Page bodies name some assets without
  // the gld_ prefix (e.g. "dim_cat_event"), so resolve each to a real box by exact or suffix match.
  const pagesRect: Rect = { x: COL_X[0], y: PAGES_Y, w: 320, h: PAGES_H };
  const allRects: Record<string, Rect> = { ...mvRect, ...rect };
  const pageTargets = new Set<string>();
  Object.keys(data.pages_by_asset).forEach((a) => {
    const hit = Object.keys(allRects).find((k) => k === a || k.endsWith(a));
    if (hit) pageTargets.add(hit);
  });

  const Box = ({ t }: { t: typeof erTables[number] }) => {
    const r = rect[t.name], col = tagColor(t);
    const sub = t.subdomains[0] ? subLabel(t.subdomains[0]) : (t.domains[0] ? "Acme Mutual" : null);
    const dim =
      (activeMvs.length > 0 &&
        !activeMvs.some((m) => data.metric_views.find((v) => v.name === m)?.sources.includes(t.name)))
      || (pageActive && !pageTargets.has(t.name));
    return (
      <foreignObject x={r.x} y={r.y} width={r.w} height={r.h} style={{ opacity: dim ? 0.3 : 1 }}>
        <div className="er-box" style={{ borderColor: col }}>
          <span className="er-accent" style={{ background: col }} />
          {/* Insert a zero-width space after each underscore so a long name wraps at a token boundary
              ("…result_ / monthly") instead of mid-word ("…result_mo / nthly"). */}
          <span className="er-name">{t.name.replace(/_/g, "_​")}</span>
          {sub && <span className="er-sub" style={{ color: col }}>◆ {sub}</span>}
        </div>
      </foreignObject>
    );
  };

  return (
    <>
      {/* overlay controls */}
      <div style={{ display: "flex", gap: 6, flexWrap: "wrap", alignItems: "center", marginBottom: 10 }}>
        <span className="kpi-label" style={{ marginRight: 4 }}>Show links</span>
        <button className="ghost" aria-pressed={mvSel === null} onClick={() => setMvSel(null)}>off</button>
        <button className="ghost" aria-pressed={mvSel === "all"} onClick={() => setMvSel("all")}>all metric views</button>
        <button className="ghost" aria-pressed={pageActive} onClick={() => setMvSel(pageActive ? null : "pages")}>
          Page references
        </button>
        <span className="small muted" style={{ margin: "0 2px" }}>·</span>
        {mvs.map((v) => (
          <button key={v.name} className="ghost" aria-pressed={mvSel === v.name}
                  onClick={() => setMvSel(mvSel === v.name ? null : v.name)}
                  style={{ fontFamily: "var(--mono)", fontSize: 12 }}>
            {v.name.replace(/^mv_/, "")}
          </button>
        ))}
      </div>

      {/* Scales to fit the card; if the card is narrower than the min-width the text would get too
          small, so we keep a readable floor and let the container scroll horizontally instead. */}
      <div style={{ overflowX: "auto" }}>
      <svg viewBox={`0 0 ${VBW} ${height}`}
           style={{ width: "100%", minWidth: 940, height: "auto", display: "block" }}
           role="img" aria-label="Entity-relationship diagram of the medallion star schema">
        <defs>
          <marker id="fk-arrow" markerWidth="7" markerHeight="7" refX="6" refY="3" orient="auto">
            <path d="M0,0 L6,3 L0,6 Z" fill="var(--nw-blue)" fillOpacity="0.8" />
          </marker>
        </defs>

        {/* column headers */}
        {COL_LABEL.map((lab, i) => (
          <text key={i} x={COL_X[i]} y={TOP - 10} className="er-col-label">{lab}</text>
        ))}

        {/* bronze → silver lineage (dotted grey) */}
        {lineage.map(([c, p], i) => {
          const path = fkPath(c, p);
          return path && <path key={`ln${i}`} d={path} fill="none" stroke="var(--nw-muted)"
            strokeWidth={1.3} strokeDasharray="2 3" strokeOpacity={0.6} vectorEffect="non-scaling-stroke" />;
        })}

        {/* foreign keys (solid blue, arrowed) */}
        {data.fks.map((f, i) => {
          const path = fkPath(f.child_table, f.parent_table);
          const faded = activeMvs.length > 0 || pageActive;
          return path && <path key={`fk${i}`} d={path} fill="none" stroke="var(--nw-blue)"
            strokeWidth={1.5} strokeOpacity={faded ? 0.2 : 0.6}
            vectorEffect="non-scaling-stroke" markerEnd="url(#fk-arrow)" />;
        })}

        {/* metric-view → source edges (dotted green) */}
        {activeMvs.flatMap((m) => {
          const v = data.metric_views.find((x) => x.name === m);
          return (v?.sources ?? []).map((s, i) => {
            const path = rect[s] && vEdge(mvRect[m], rect[s]);
            return path && <path key={`mv${m}${i}`} d={path} fill="none" stroke="var(--nw-green)"
              strokeWidth={1.6} strokeDasharray="4 3" strokeOpacity={0.85} vectorEffect="non-scaling-stroke" />;
          });
        })}

        {/* Page → referenced-asset edges (dotted purple), fanned across the Pages node's bottom edge */}
        {pageActive && [...pageTargets].map((k, i) => {
          const b = allRects[k];
          const fromX = Math.max(pagesRect.x + 12, Math.min(cx(b), pagesRect.x + pagesRect.w - 12));
          return <path key={`pg${i}`} d={vEdge(pagesRect, b, fromX)} fill="none" stroke="#b78cf0"
            strokeWidth={1.5} strokeDasharray="4 3" strokeOpacity={0.85} vectorEffect="non-scaling-stroke" />;
        })}

        {/* Pages band (single node) */}
        <foreignObject x={pagesRect.x} y={pagesRect.y} width={pagesRect.w} height={pagesRect.h}>
          <div className="er-pages" data-on={pageActive}
               onClick={() => setMvSel(pageActive ? null : "pages")}>
            ◆ {data.pages_count} Pages — governed definitions
          </div>
        </foreignObject>

        {/* metric-view band */}
        {mvs.map((v) => {
          const r = mvRect[v.name];
          const on = mvSel === "all" || mvSel === v.name;
          // Under Page-references mode, dim metric views that no Page cites.
          const dim = pageActive && !pageTargets.has(v.name);
          return (
            <foreignObject key={v.name} x={r.x} y={r.y} width={r.w} height={r.h}
                           style={{ opacity: dim ? 0.3 : 1 }}>
              <div className="er-mv" data-on={on}
                   onClick={() => setMvSel(mvSel === v.name ? null : v.name)}>
                {v.name}
              </div>
            </foreignObject>
          );
        })}

        {/* table boxes */}
        {erTables.map((t) => <Box key={t.name} t={t} />)}
      </svg>
      </div>

      <div className="small muted" style={{ marginTop: 10, display: "flex", gap: 18, flexWrap: "wrap" }}>
        <span>→ <strong style={{ color: "var(--nw-blue)" }}>solid</strong> = foreign key ({data.fks.length})</span>
        <span>⋯ <strong style={{ color: "var(--nw-muted)" }}>grey</strong> = bronze→silver lineage</span>
        <span>⋯ <strong style={{ color: "var(--nw-green)" }}>green</strong> = metric view reads table</span>
        <span>⋯ <strong style={{ color: "#b78cf0" }}>purple</strong> = Page references asset</span>
        <span>◆ = subdomain the asset is tagged into</span>
      </div>
    </>
  );
}

/* ------------------------------------------------------------------ domain assignment matrix */

function DomainMatrix({ data }: { data: ArchPayload }) {
  const subs = ["Underwriting", "Claims", "Actuarial", "Reinsurance"];
  const tagged = data.tables
    .filter((t) => t.domains.length || t.subdomains.length)
    .sort((a, b) => a.name.localeCompare(b.name));
  return (
    <table className="data">
      <thead>
        <tr>
          <th>Asset</th><th style={{ textAlign: "center" }}>Acme Mutual</th>
          {subs.map((s) => <th key={s} style={{ textAlign: "center" }}>P&amp;C {s}</th>)}
        </tr>
      </thead>
      <tbody>
        {tagged.map((t) => (
          <tr key={t.name}>
            <td className="mono">{t.name}</td>
            <td style={{ textAlign: "center", color: t.domains.length ? "var(--nw-blue)" : "transparent",
                         fontWeight: 700 }}>◆</td>
            {subs.map((s) => (
              <td key={s} style={{ textAlign: "center", fontWeight: 700,
                   color: t.subdomains.some((x) => subLabel(x) === s) ? SUB_COLOR[s] : "var(--nw-line)" }}>
                {t.subdomains.some((x) => subLabel(x) === s) ? "◆" : "·"}
              </td>
            ))}
          </tr>
        ))}
      </tbody>
    </table>
  );
}

/* ------------------------------------------------------------------ the tab section */

export function DetailedArchitecture() {
  const { data, loading, error, reload } = useApi<ArchPayload>("/api/architecture");

  if (loading) return <Card title="Entity relationships & architecture"><Loading rows={8} /></Card>;
  if (error) return <Card title="Entity relationships & architecture"><ErrorState error={error} onRetry={reload} /></Card>;
  if (!data) return null;

  return (
    <>
      <Card title="Entity relationships — the medallion star schema"
            lede="Every governed table, the foreign keys that connect them, the bronze→silver lineage, and
                  (toggle it on) the dotted links from each metric view down to the tables it reads. All
                  read live from Unity Catalog.">
        <ErDiagram data={data} />
      </Card>

      <Card title="Domain assignment — what is tagged where"
            lede={`A ◆ means the asset carries that governed tag. The parent "Acme Mutual" tag and each
                   "P&C …" subdomain are independent tags, so an asset can sit in a subdomain without the
                   parent and still show up in the parent's browse. ${data.pages_count} Pages also
                   reference these assets as their sources.`}>
        <DomainMatrix data={data} />
      </Card>
    </>
  );
}
