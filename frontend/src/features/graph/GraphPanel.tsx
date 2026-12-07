import "@xyflow/react/dist/style.css";
import { useQuery } from "@tanstack/react-query";
import { Background, Controls, ReactFlow, type Edge, type Node } from "@xyflow/react";
import { Network } from "lucide-react";
import { useMemo, useState } from "react";
import { useTranslation } from "react-i18next";
import { useNavigate } from "react-router-dom";
import { api } from "../../api/client";
import type { GraphNodeT, SubgraphResponse } from "../../api/types";
import { Skeleton } from "../../components/Common";
import { useTheme } from "../../lib/prefs";

const COL_X = { scheme: 0, document: 330, attribute: 660 } as const;
const ROW_H = 58;

const NODE_STYLE: Record<GraphNodeT["type"], string> = {
  scheme: "border-brand/60 bg-brand/10",
  document: "border-marigold/70 bg-marigold/15",
  attribute: "border-teal/60 bg-teal/10",
};

function layout(data: SubgraphResponse, active: Set<string> | null): { nodes: Node[]; edges: Edge[] } {
  const rows: Record<string, number> = { scheme: 0, document: 0, attribute: 0 };
  const nodes: Node[] = data.nodes.map((n) => {
    const y = rows[n.type]++ * ROW_H;
    const dim = active && !active.has(n.id);
    return {
      id: n.id,
      position: { x: COL_X[n.type], y },
      data: { label: n.label },
      className: `!w-[260px] !rounded-xl !border-2 !px-3 !py-2 !text-left !text-xs !font-medium !text-ink ${NODE_STYLE[n.type]} transition-opacity duration-300 ${dim ? "opacity-25" : "opacity-100"}`,
      style: { background: undefined },
      sourcePosition: "right" as never,
      targetPosition: "left" as never,
      connectable: false,
      ariaLabel: `${n.type}: ${n.label}`,
    };
  });
  // Center shorter columns vertically.
  const maxRows = Math.max(rows.scheme, rows.document, rows.attribute);
  for (const n of nodes) {
    const type = data.nodes.find((x) => x.id === n.id)!.type;
    n.position.y += ((maxRows - rows[type]) * ROW_H) / 2;
  }
  const edges: Edge[] = data.edges.map((e) => {
    const on = active ? active.has(e.source) && active.has(e.target) : false;
    return {
      id: e.id, source: e.source, target: e.target,
      animated: on,
      style: {
        stroke: e.kind === "evidences" ? "rgb(var(--teal))" : e.kind === "requires" ? "rgb(var(--marigold))" : "rgb(var(--brand))",
        strokeWidth: on ? 2.4 : 1.2,
        strokeDasharray: e.requirement_type && e.requirement_type !== "mandatory" ? "4 4" : undefined,
        opacity: active ? (on ? 1 : 0.08) : 0.45,
        transition: "opacity 0.3s, stroke-width 0.3s",
      },
    };
  });
  return { nodes, edges };
}

/** E3: compact scheme ↔ document ↔ condition-attribute graph. Hover or focus a node to highlight its links. */
export default function GraphPanel({ schemeIds, highlightKey }: { schemeIds: string[]; highlightKey?: string | null }) {
  const { t } = useTranslation();
  const theme = useTheme();
  const navigate = useNavigate();
  const ids = schemeIds.slice(0, 25);
  const q = useQuery({ queryKey: ["subgraph", ids], queryFn: () => api.subgraph(ids), enabled: ids.length > 0 });
  const [hover, setHover] = useState<string | null>(null);

  const adjacency = useMemo(() => {
    const m = new Map<string, Set<string>>();
    for (const e of q.data?.edges ?? []) {
      if (!m.has(e.source)) m.set(e.source, new Set());
      if (!m.has(e.target)) m.set(e.target, new Set());
      m.get(e.source)!.add(e.target);
      m.get(e.target)!.add(e.source);
    }
    return m;
  }, [q.data]);

  const focusId = hover ?? (highlightKey ? q.data?.nodes.find((n) => n.type === "document" && n.key === highlightKey)?.id ?? null : null);
  const active = useMemo(() => {
    if (!focusId) return null;
    return new Set<string>([focusId, ...(adjacency.get(focusId) ?? [])]);
  }, [focusId, adjacency]);
  const flow = useMemo(() => (q.data ? layout(q.data, active) : null), [q.data, active]);

  return (
    <section className="card p-5" aria-labelledby="graph-title" data-testid="graph">
      <h2 id="graph-title" className="flex items-center gap-2 text-lg font-semibold"><Network aria-hidden className="h-5 w-5 text-teal" />{t("graph.title")}</h2>
      <p className="mt-1 text-sm text-muted">{t("graph.lead")}</p>
      <ul className="mt-3 flex flex-wrap gap-3 text-xs" aria-label={t("graph.legend")}>
        <li className="flex items-center gap-1.5"><span className="h-3 w-3 rounded border-2 border-brand/60 bg-brand/10" aria-hidden />{t("graph.scheme")}</li>
        <li className="flex items-center gap-1.5"><span className="h-3 w-3 rounded border-2 border-marigold/70 bg-marigold/15" aria-hidden />{t("graph.document")}</li>
        <li className="flex items-center gap-1.5"><span className="h-3 w-3 rounded border-2 border-teal/60 bg-teal/10" aria-hidden />{t("graph.attribute")}</li>
        <li className="flex items-center gap-1.5"><span className="h-0 w-5 border-t-2 border-dashed border-marigold" aria-hidden />{t("graph.optional_edge")}</li>
      </ul>
      {q.isLoading && <Skeleton className="mt-4 h-80" />}
      {flow && (
        <div className="mt-4 h-[26rem] overflow-hidden rounded-xl border border-line bg-bg" data-testid="graph-canvas">
          <ReactFlow
            nodes={flow.nodes} edges={flow.edges} fitView fitViewOptions={{ padding: 0.12 }}
            nodesDraggable={false} nodesConnectable={false} elementsSelectable={false} minZoom={0.2} maxZoom={1.6}
            colorMode={theme} proOptions={{ hideAttribution: true }}
            onNodeMouseEnter={(_, n) => setHover(n.id)} onNodeMouseLeave={() => setHover(null)}
            onNodeClick={(_, n) => {
              const meta = q.data!.nodes.find((x) => x.id === n.id);
              if (meta?.type === "scheme") navigate(`/schemes/${meta.key}?tab=documents`);
              else setHover((h) => (h === n.id ? null : n.id));
            }}
          >
            <Background gap={22} size={1} />
            <Controls showInteractive={false} />
          </ReactFlow>
        </div>
      )}
      {q.data?.truncated && <p className="mt-2 text-xs text-muted">{t("graph.truncated", { shown: q.data.nodes.length, total: q.data.total_nodes })}</p>}
    </section>
  );
}
