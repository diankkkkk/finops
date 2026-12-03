import { useMemo } from 'react';
import { useTheme } from 'next-themes';
import { ReactFlow, Background, Controls, type ColorMode, type Node, type Edge, type NodeTypes } from '@xyflow/react';
import '@xyflow/react/dist/style.css';
import { layoutFamily } from './familyMapLayout';
import { PersonNode, RELATIONSHIP_COLORS } from './PersonNode';
import type { Beneficiary } from './beneficiaryResolve';

const nodeTypes: NodeTypes = { person: PersonNode };

export function FamilyMapCanvas({
  people,
  highlightedKeys,
  onOpenPerson,
}: {
  people: Beneficiary[];
  highlightedKeys: Set<string>;
  onOpenPerson: (key: string) => void;
}) {
  const { resolvedTheme } = useTheme();
  const colorMode: ColorMode = resolvedTheme === 'dark' ? 'dark' : 'light';

  const { nodes, edges } = useMemo(() => {
    const layout = layoutFamily(people.filter((p) => p.status !== 'Removed'));
    const rfNodes: Node[] = layout.nodes.map((n) => ({
      id: n.person_key,
      type: 'person',
      position: { x: n.x, y: n.y },
      data: { beneficiary: n.data, highlighted: highlightedKeys.has(n.person_key), onOpen: onOpenPerson },
    }));
    const rfEdges: Edge[] = layout.edges.map((e) => {
      const hot = highlightedKeys.has(e.target);
      return {
        id: e.id,
        source: e.source,
        target: e.target,
        animated: hot,
        style: { stroke: hot ? RELATIONSHIP_COLORS.trustee : 'var(--border)', strokeWidth: hot ? 2.5 : 1.5 },
      };
    });
    return { nodes: rfNodes, edges: rfEdges };
  }, [people, highlightedKeys, onOpenPerson]);

  return (
    <div className="h-[520px] w-full rounded-md border border-border bg-muted/20">
      <ReactFlow
        nodes={nodes}
        edges={edges}
        nodeTypes={nodeTypes}
        colorMode={colorMode}
        fitView
        fitViewOptions={{ padding: 0.2 }}
        minZoom={0.2}
        maxZoom={2}
        proOptions={{ hideAttribution: true }}
      >
        <Background gap={20} />
        <Controls showInteractive={false} />
      </ReactFlow>
    </div>
  );
}
