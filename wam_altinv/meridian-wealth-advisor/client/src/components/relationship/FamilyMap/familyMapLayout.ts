import { hierarchy, tree, type HierarchyPointNode } from 'd3-hierarchy';
import type { Beneficiary } from './beneficiaryResolve';

export interface LaidOutNode { person_key: string; x: number; y: number; data: Beneficiary; }
export interface LaidOutEdge { id: string; source: string; target: string; }
export interface FamilyLayout { nodes: LaidOutNode[]; edges: LaidOutEdge[]; width: number; height: number; }

interface TreeDatum { key: string; person: Beneficiary | null; }

const VIRTUAL = '__root__';

export function layoutFamily(
  people: Beneficiary[],
  opts: { nodeWidth?: number; nodeHeight?: number; hGap?: number; vGap?: number } = {},
): FamilyLayout {
  if (people.length === 0) return { nodes: [], edges: [], width: 0, height: 0 };

  // Must match PersonNode's rendered width (w-[220px]) or sibling spacing under-/over-shoots.
  const nodeWidth = opts.nodeWidth ?? 220;
  const nodeHeight = opts.nodeHeight ?? 84;
  const hGap = opts.hGap ?? 32;
  const vGap = opts.vGap ?? 64;

  const byKey = new Map(people.map((p) => [p.person_key, p]));
  const childrenOf = new Map<string, Beneficiary[]>();
  const roots: Beneficiary[] = [];
  for (const p of people) {
    if (p.parent_key && byKey.has(p.parent_key)) {
      const arr = childrenOf.get(p.parent_key) ?? [];
      arr.push(p); childrenOf.set(p.parent_key, arr);
    } else {
      roots.push(p);
    }
  }

  const root: TreeDatum = { key: VIRTUAL, person: null };
  const h = hierarchy<TreeDatum>(root, (d) => {
    if (d.key === VIRTUAL) return roots.map((r) => ({ key: r.person_key, person: r }));
    return (childrenOf.get(d.key) ?? []).map((c) => ({ key: c.person_key, person: c }));
  });

  const layout = tree<TreeDatum>().nodeSize([nodeWidth + hGap, nodeHeight + vGap]);
  const positioned = layout(h);

  const nodes: LaidOutNode[] = [];
  positioned.each((n: HierarchyPointNode<TreeDatum>) => {
    if (n.data.key === VIRTUAL || !n.data.person) return;
    nodes.push({ person_key: n.data.key, x: n.x, y: n.y, data: n.data.person });
  });

  // normalize so min x/y = 0
  const minX = Math.min(...nodes.map((n) => n.x));
  const minY = Math.min(...nodes.map((n) => n.y));
  for (const n of nodes) { n.x -= minX; n.y -= minY; }

  const edges: LaidOutEdge[] = [];
  for (const p of people) {
    if (p.parent_key && byKey.has(p.parent_key)) {
      edges.push({ id: `${p.parent_key}->${p.person_key}`, source: p.parent_key, target: p.person_key });
    }
  }

  const width = Math.max(...nodes.map((n) => n.x)) + nodeWidth;
  const height = Math.max(...nodes.map((n) => n.y)) + nodeHeight;
  return { nodes, edges, width, height };
}
