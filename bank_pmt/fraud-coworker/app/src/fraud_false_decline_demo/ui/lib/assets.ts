// The provenance chips' links (Gateway links_to_assets). A chip names one real asset; its href is built from the map the
// backend serves at /api/assets, never from a literal. With no served host (mock data, or the runtime has none) there is
// no href, so the chip shows unlinked.
import type { AssetsOut } from "@/lib/api";

/** One asset a chip can name. `table` is "schema.table" in the served catalog; the others are the app's own objects. */
export type AssetRef =
  | { kind: "table"; name: string }
  | { kind: "endpoint" }
  | { kind: "genie" }
  | { kind: "lakebase" };

const enc = (part: string) => encodeURIComponent(part);

/** The Catalog Explorer, model-serving, Genie and Lakebase pages on the served workspace. Undefined when any part is unknown. */
export function assetHref(served: AssetsOut | undefined, ref: AssetRef): string | undefined {
  const host = served?.workspace_host;
  if (!host) return undefined;
  switch (ref.kind) {
    case "table": {
      const catalog = served?.catalog;
      const [schema, table, ...rest] = ref.name.split(".");
      if (!catalog || !schema || !table || rest.length) return undefined;
      return `${host}/explore/data/${enc(catalog)}/${enc(schema)}/${enc(table)}`;
    }
    case "endpoint":
      return served?.scoring_endpoint ? `${host}/ml/endpoints/${enc(served.scoring_endpoint)}` : undefined;
    case "genie":
      return served?.genie_space_id ? `${host}/genie/rooms/${enc(served.genie_space_id)}` : undefined;
    case "lakebase":
      return served?.lakebase_project_id ? `${host}/lakebase/projects/${enc(served.lakebase_project_id)}` : undefined;
  }
}
