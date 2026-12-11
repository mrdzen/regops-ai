// The agent graph, drawn with React Flow at fixed positions; not draggable or editable. It only draws graphState().
import { Background, MarkerType, Position, ReactFlow, type Edge, type Node } from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import { useMemo } from "react";
import { EDGES, type GraphState } from "@/lib/graph";
import { NODE_LABELS, NODES, type NodeName } from "@/lib/labels";

const POS: Record<NodeName, { x: number; y: number }> = {
  baseline: { x: 120, y: 0 },
  route: { x: 120, y: 80 },
  plan: { x: 0, y: 170 },
  act: { x: 0, y: 250 },
  verify: { x: 0, y: 330 },
  report: { x: 0, y: 420 },
  final_gate: { x: 120, y: 510 },
  persist: { x: 120, y: 590 },
};

// Fixed node size and handle positions: edges are drawn without measuring the DOM. Measured handles were lost when
// a re-render passed new node objects, and the edges then stayed hidden.
const W = 150;
const H = 36;
const HANDLE = 8;
const HANDLES: Node["handles"] = [
  { type: "target", position: Position.Top, x: W / 2 - HANDLE / 2, y: -HANDLE / 2, width: HANDLE, height: HANDLE },
  {
    type: "source",
    position: Position.Bottom,
    x: W / 2 - HANDLE / 2,
    y: H - HANDLE / 2,
    width: HANDLE,
    height: HANDLE,
  },
];

function toNodes(graph: GraphState): Node[] {
  return NODES.map((n) => {
    const visited = graph.visited.includes(n);
    const last = graph.last === n;
    return {
      id: n,
      position: POS[n],
      data: { label: NODE_LABELS[n] },
      sourcePosition: Position.Bottom,
      targetPosition: Position.Top,
      width: W,
      height: H,
      handles: HANDLES,
      draggable: false,
      connectable: false,
      selectable: false,
      className: ["rg-node", visited ? "rg-visited" : "rg-idle", last ? "rg-last" : ""].join(" "),
      style: {
        width: W,
        height: H,
        padding: 0,
        display: "flex",
        alignItems: "center",
        justifyContent: "center",
        fontSize: 12,
        borderRadius: 6,
        border: last ? "2px solid #0f172a" : visited ? "1px solid #0369a1" : "1px dashed #cbd5e1",
        background: visited ? "#e0f2fe" : "#ffffff",
        color: visited ? "#0c4a6e" : "#94a3b8",
      },
      ariaLabel: `${NODE_LABELS[n]}${visited ? " (visited)" : ""}${last ? " (last finished)" : ""}`,
    };
  });
}

function toEdges(graph: GraphState): Edge[] {
  return EDGES.map((id) => {
    const [source = "", target = ""] = id.split("->");
    const taken = graph.edges.includes(id);
    const loop = id === "verify->plan";
    return {
      id,
      source,
      target,
      label: loop && graph.cycles > 0 ? `cycles: ${graph.cycles}` : id === "route->final_gate" ? "no model" : undefined,
      type: loop ? "smoothstep" : "default",
      animated: false,
      markerEnd: { type: MarkerType.ArrowClosed, color: taken ? "#0369a1" : "#cbd5e1" },
      style: { stroke: taken ? "#0369a1" : "#cbd5e1", strokeWidth: taken ? 2 : 1 },
      className: taken ? "rg-edge-taken" : "rg-edge",
    };
  });
}

export function RunGraph({ graph, running }: { graph: GraphState; running: boolean }) {
  const nodes = useMemo(() => toNodes(graph), [graph]);
  const edges = useMemo(() => toEdges(graph), [graph]);
  return (
    <div className="relative h-[660px] rounded-md border border-slate-200 bg-white" data-testid="run-graph">
      <ReactFlow
        nodes={nodes}
        edges={edges}
        fitView
        nodesDraggable={false}
        nodesConnectable={false}
        elementsSelectable={false}
        zoomOnScroll={false}
        panOnDrag={false}
      >
        <Background gap={16} color="#f1f5f9" />
      </ReactFlow>
      {running && (
        <p className="absolute top-2 right-2 rounded bg-sky-50 px-2 py-1 text-xs text-sky-800" role="status">
          running…
        </p>
      )}
    </div>
  );
}
