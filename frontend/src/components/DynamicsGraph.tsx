/**
 * SDX S3 (T3.6) — the room interaction graph (spec §9.1/§13).
 *
 * Operator-facing, deterministic, dependency-free: a circular SVG layout (no
 * graph library — the position is a pure function of the sorted node list, so
 * it is stable across renders and in tests). Nodes are colored by declared
 * lineage FAMILY and outlined by protocol ROLE; edges are typed (reply /
 * mention / reaction) and stroked by weight. The deterministic Louvain
 * community partition is shown in the legend.
 *
 * Gated on the feature flag: when SDX is off the `/dynamics/graph` endpoint
 * returns 503 (feature-not-enabled) — the component renders a muted note
 * instead of a broken SVG. It is operator-only (an agent never sees this).
 */
import { useMemo } from "react";
import { useQuery } from "@tanstack/react-query";
import { api, type DynamicsGraph, type DynamicsGraphNode } from "../api/client";
import { entityError } from "../lib/errors";

const SIZE = 320;
const CENTER = SIZE / 2;
const RADIUS = SIZE / 2 - 48;

/** A small stable palette indexed by family name (deterministic, no hashing
 * of the family string — index by first-appearance order in the node list). */
const FAMILY_COLORS = [
  "#4c8dff",
  "#ff7a59",
  "#3ecf8e",
  "#c58bff",
  "#ffd23e",
  "#4dd0e1",
  "#ff6ea6",
  "#9ccc65",
];

function familyColor(family: string, order: Map<string, number>): string {
  if (family === "?" || !family) return "#8a8f98";
  const idx = order.get(family) ?? 0;
  return FAMILY_COLORS[idx % FAMILY_COLORS.length];
}

/** Deterministic circular layout: node i of n sits at angle i·(2π/n). */
function nodePosition(i: number, n: number): { x: number; y: number } {
  const angle = (i * 2 * Math.PI) / Math.max(n, 1) - Math.PI / 2;
  return {
    x: Math.round(CENTER + RADIUS * Math.cos(angle)),
    y: Math.round(CENTER + RADIUS * Math.sin(angle)),
  };
}

export function DynamicsGraph({ roomId }: { roomId: string }) {
  const q = useQuery({
    queryKey: ["dynamics-graph", roomId],
    queryFn: ({ signal }) => api.getDynamicsGraph(roomId, signal),
    enabled: roomId !== "",
    refetchInterval: 10_000,
  });

  const model = useMemo(() => buildModel(q.data), [q.data]);

  if (q.isPending) {
    return (
      <section aria-label="dynamics-graph" className="row">
        <h2>Dynamics</h2>
        <p className="muted" data-testid="dynamics-graph-loading">Loading the interaction graph…</p>
      </section>
    );
  }

  if (q.isError) {
    // 503 = SDX feature flag off (endpoint is gated) — a muted note, not an
    // error. Any other failure surfaces the real reason (house errors rule).
    return (
      <section aria-label="dynamics-graph" className="row">
        <h2>Dynamics</h2>
        <p className="muted" data-testid="dynamics-graph-note">
          {entityError(q.error, "Interaction graph")}
        </p>
      </section>
    );
  }

  return (
    <section aria-label="dynamics-graph" className="row">
      <h2>Dynamics</h2>
      <p className="muted" data-testid="dynamics-graph-count">
        {model.nodes.length} agents · {model.edges.length} interactions
      </p>
      {model.nodes.length === 0 ? (
        <p className="muted" data-testid="dynamics-graph-empty">
          No interactions recorded for this room yet.
        </p>
      ) : (
        <>
          <svg
            data-testid="dynamics-graph-svg"
            viewBox={`0 0 ${SIZE} ${SIZE}`}
            width={SIZE}
            height={SIZE}
            role="img"
            aria-label="Room interaction graph"
          >
            {model.edges.map((e, i) => (
              <line
                key={e.id}
                data-testid={`dynamics-edge-${i}`}
                x1={e.x1}
                y1={e.y1}
                x2={e.x2}
                y2={e.y2}
                stroke={EDGE_STROKE[e.type] ?? "#6b7280"}
                strokeWidth={Math.min(0.5 + e.weight, 5)}
                strokeOpacity={0.55}
              />
            ))}
            {model.nodes.map((n) => (
              <g key={n.id}>
                <circle
                  data-testid={`dynamics-node-${n.id}`}
                  cx={n.x}
                  cy={n.y}
                  r={12}
                  fill={n.color}
                  stroke={n.role === "steward" || n.role === "scout" ? "#ffffff" : "#1f2430"}
                  strokeWidth={n.role === "steward" || n.role === "scout" ? 2.5 : 1.5}
                />
                <text x={n.x} y={n.y + 26} fontSize={10} textAnchor="middle" fill="#c7ccd6">
                  {n.label}
                </text>
              </g>
            ))}
          </svg>
          <ul className="row" data-testid="dynamics-legend" aria-label="graph legend">
            {model.familyOrder.map(([fam, color]) => (
              <li key={fam} className="muted">
                <span aria-hidden="true" style={{ color }}>●</span> {fam}
              </li>
            ))}
            {model.communityCount > 0 && (
              <li className="muted">
                {model.communityCount} community{model.communityCount > 1 ? "ies" : ""}
              </li>
            )}
          </ul>
        </>
      )}
    </section>
  );
}

const EDGE_STROKE: Record<string, string> = {
  reply: "#4c8dff",
  mention: "#3ecf8e",
  reaction: "#c58bff",
};

interface EdgeGeom {
  id: string;
  x1: number;
  y1: number;
  x2: number;
  y2: number;
  weight: number;
  type: string;
}

interface NodeGeom {
  id: string;
  label: string;
  x: number;
  y: number;
  color: string;
  role: string;
}

interface GraphModel {
  nodes: NodeGeom[];
  edges: EdgeGeom[];
  familyOrder: [string, string][];
  communityCount: number;
}

function buildModel(data: DynamicsGraph | undefined): GraphModel {
  if (!data) {
    return { nodes: [], edges: [], familyOrder: [], communityCount: 0 };
  }
  // Deterministic order: by node id (stable across renders).
  const nodes: DynamicsGraphNode[] = [...data.nodes].sort((a, b) =>
    a.id < b.id ? -1 : a.id > b.id ? 1 : 0,
  );
  const familyOrder: string[] = [];
  for (const n of nodes) {
    if (!familyOrder.includes(n.family)) familyOrder.push(n.family);
  }
  const famIndex = new Map(familyOrder.map((f, i) => [f, i]));
  const pos = new Map<string, { x: number; y: number }>();
  const nodeGeom: NodeGeom[] = nodes.map((n, i) => {
    const p = nodePosition(i, nodes.length);
    pos.set(n.id, p);
    return {
      id: n.id,
      label: n.handle || n.display_name,
      x: p.x,
      y: p.y,
      color: familyColor(n.family, famIndex),
      role: n.role,
    };
  });
  const edgeGeom: EdgeGeom[] = data.edges
    .filter((e) => pos.has(e.src) && pos.has(e.dst))
    .map((e, i) => {
      const a = pos.get(e.src)!;
      const b = pos.get(e.dst)!;
      return {
        id: `${e.src}->${e.dst}:${e.type}:${i}`,
        x1: a.x,
        y1: a.y,
        x2: b.x,
        y2: b.y,
        weight: e.weight,
        type: e.type,
      };
    });
  const communityCount = data.communities.length;
  return {
    nodes: nodeGeom,
    edges: edgeGeom,
    familyOrder: familyOrder.map((f) => [f, familyColor(f, famIndex)] as [string, string]),
    communityCount,
  };
}
