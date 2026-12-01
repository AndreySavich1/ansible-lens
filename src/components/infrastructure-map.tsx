import { useEffect, useMemo, useState } from "react";
import { Link } from "@tanstack/react-router";
import { ArrowRight } from "lucide-react";
import {
  ENVIRONMENTS,
  FALLBACK_ENVIRONMENTS,
  type EnvironmentDefinition,
  type EnvironmentId,
  type ProjectId,
} from "@/lib/types";
import { useHosts, useProjectPlaybooks, useRoles } from "@/lib/api/hooks";
import { role_short } from "@/lib/role-utils";
import { cn } from "@/lib/utils";

type NodeKind = "project" | "environment" | "service" | "role" | "host";

interface GNode {
  id: string;
  kind: NodeKind;
  label: string;
  sub?: string;
  tier: number;
  x: number;
  y: number;
  ref: string;
  status?: string;
}

interface GEdge {
  from: string;
  to: string;
}

const TIER_LABELS = ["Project", "Environments", "Playbooks", "Roles", "Hosts"];
const KIND_LABEL: Record<NodeKind, string> = {
  project: "Project",
  environment: "Environments",
  service: "Playbooks",
  role: "Roles",
  host: "Hosts",
};
const NODE_W = 168;
const NODE_H = 46;
const GAP_X = 108;
const GAP_Y = 34;
const MAP_PAD = 56;
const COL_W = NODE_W + GAP_X;
const LABEL_MAX = 20;
const SUB_MAX = 22;

function shortText(value: string | undefined, max: number): string {
  if (!value) return "";
  return value.length > max ? `${value.slice(0, max - 1)}…` : value;
}

export function InfrastructureMap({
  project,
  environment,
  filterEnv,
  detectedEnvironments = [],
  filtersHosts = false,
}: {
  project: ProjectId;
  environment: EnvironmentId;
  filterEnv: boolean;
  detectedEnvironments?: EnvironmentDefinition[];
  filtersHosts?: boolean;
}) {
  const [pinnedId, setPinnedId] = useState<string | null>(null);
  const [hover, setHover] = useState<string | null>(null);
  const { data: playbooks = [] } = useProjectPlaybooks(project);
  const { data: hosts = [] } = useHosts(project);
  const { data: roles = [] } = useRoles();

  const { nodes, edges, width, height } = useMemo(() => {
    const catalog =
      detectedEnvironments.length > 0
        ? detectedEnvironments
        : filtersHosts
          ? FALLBACK_ENVIRONMENTS
          : ENVIRONMENTS;
    const envs = filterEnv ? catalog.filter((e) => e.id === environment) : catalog;
    const roleNames = Array.from(
      new Set(
        playbooks.flatMap((p) => p.roles.map(role_short)).concat(hosts.flatMap((h) => h.roles)),
      ),
    );
    const hostNames = hosts.map((h) => h.name);

    const t0: GNode[] = [];
    const t1: GNode[] = [];
    const t2: GNode[] = [];
    const t3: GNode[] = [];
    const t4: GNode[] = [];
    const edges: GEdge[] = [];

    t0.push({
      id: `project:${project}`,
      kind: "project",
      label: project,
      sub: "project",
      tier: 0,
      x: 0,
      y: 0,
      ref: project,
    });

    envs.forEach((e) => {
      t1.push({
        id: `env:${e.id}`,
        kind: "environment",
        label: e.label,
        sub: e.protected ? "protected" : "env",
        tier: 1,
        x: 0,
        y: 0,
        ref: e.id,
      });
      edges.push({ from: `project:${project}`, to: `env:${e.id}` });
    });

    playbooks.forEach((pb) => {
      const id = `service:${pb.path}`;
      t2.push({
        id,
        kind: "service",
        label: pb.name ?? pb.path.split("/").pop() ?? pb.path,
        sub: pb.hosts_pattern ?? "playbook",
        tier: 2,
        x: 0,
        y: 0,
        ref: pb.path,
      });
      envs.forEach((e) => edges.push({ from: `env:${e.id}`, to: id }));
      pb.roles.map(role_short).forEach((r) => {
        edges.push({ from: id, to: `role:${r}` });
      });
      hosts
        .filter((h) => h.playbooks.includes(pb.path))
        .forEach((h) => edges.push({ from: id, to: `host:${h.name}` }));
    });

    roleNames.forEach((r) => {
      const meta = roles.find((x) => x.short === r);
      t3.push({
        id: `role:${r}`,
        kind: "role",
        label: r,
        sub: meta?.version ?? "role",
        tier: 3,
        x: 0,
        y: 0,
        ref: r,
      });
    });

    hostNames.forEach((name) => {
      const h = hosts.find((x) => x.name === name);
      t4.push({
        id: `host:${name}`,
        kind: "host",
        label: name,
        sub: h?.ip ?? "host",
        tier: 4,
        x: 0,
        y: 0,
        ref: name,
        status: "unknown",
      });
      h?.roles.forEach((r) => edges.push({ from: `role:${r}`, to: `host:${name}` }));
    });

    const tiers = [t0, t1, t2, t3, t4];
    const rowH = NODE_H + GAP_Y;
    const padX = MAP_PAD;
    const padY = MAP_PAD;
    const maxRows = Math.max(1, ...tiers.map((tier) => tier.length));
    const span = (maxRows - 1) * rowH;
    tiers.forEach((tier, ti) => {
      tier.forEach((node, i) => {
        const offset =
          tier.length <= 1 ? span / 2 : (i * span) / Math.max(1, tier.length - 1);
        node.x = padX + ti * COL_W;
        node.y = padY + offset;
      });
    });

    return {
      nodes: tiers.flat(),
      edges,
      width: padX * 2 + (tiers.length - 1) * COL_W + NODE_W,
      height: padY * 2 + maxRows * rowH,
    };
  }, [
    project,
    environment,
    filterEnv,
    playbooks,
    hosts,
    roles,
    detectedEnvironments,
    filtersHosts,
  ]);

  useEffect(() => {
    if (pinnedId && !nodes.some((n) => n.id === pinnedId)) {
      setPinnedId(null);
    }
  }, [nodes, pinnedId]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape" && pinnedId) setPinnedId(null);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [pinnedId]);

  const focusId = pinnedId ?? hover;
  const pinnedNode = pinnedId ? (nodes.find((n) => n.id === pinnedId) ?? null) : null;
  const inspectorOpen = Boolean(pinnedNode);

  const related = useMemo(() => {
    if (!focusId) return new Set<string>();
    const set = new Set<string>([focusId]);
    edges.forEach((e) => {
      if (e.from === focusId || e.to === focusId) {
        set.add(e.from);
        set.add(e.to);
      }
    });
    return set;
  }, [focusId, edges]);

  const neighbors = useMemo(() => {
    if (!pinnedId) return [] as GNode[];
    const ids = new Set<string>();
    edges.forEach((e) => {
      if (e.from === pinnedId) ids.add(e.to);
      if (e.to === pinnedId) ids.add(e.from);
    });
    return nodes.filter((n) => ids.has(n.id));
  }, [pinnedId, edges, nodes]);

  const neighborsByKind = useMemo(() => {
    const order: NodeKind[] = ["project", "environment", "service", "role", "host"];
    return order
      .map((kind) => ({ kind, items: neighbors.filter((n) => n.kind === kind) }))
      .filter((g) => g.items.length > 0);
  }, [neighbors]);

  const pinNode = (node: GNode) => setPinnedId(node.id);
  const clearPin = () => setPinnedId(null);

  const onNodeClick = (node: GNode) => {
    if (pinnedId === node.id) {
      clearPin();
      return;
    }
    pinNode(node);
  };

  if (playbooks.length === 0 && hosts.length === 0) {
    return (
      <div className="rounded-[28px] bg-card p-8 text-sm leading-relaxed text-muted-foreground shadow-soft">
        Connect an Ansible Git repository in Settings to index inventory, playbooks and roles. The
        map stays empty until then.
      </div>
    );
  }

  return (
    <>
      <section className="rounded-[28px] bg-card p-3 shadow-soft">
        <p className="px-3 pb-2 pt-1 text-xs text-muted-foreground">
          Click a node to pin · inspector opens below · Esc to unpin
        </p>
        <div className="overflow-x-auto rounded-3xl bg-surface/50 p-3">
          <svg
            viewBox={`0 0 ${width} ${height}`}
            style={{ maxWidth: width, minWidth: Math.min(width, 880), overflow: "visible" }}
            className="mx-auto block h-auto w-full"
            role="group"
            aria-label="Infrastructure map"
          >
            {TIER_LABELS.map((label, i) => (
              <text
                key={label}
                x={MAP_PAD + i * COL_W}
                y={28}
                className="fill-muted-foreground text-[11px] font-medium uppercase tracking-[0.14em]"
              >
                {label}
              </text>
            ))}
            {edges.map((e) => {
              const a = nodes.find((n) => n.id === e.from);
              const b = nodes.find((n) => n.id === e.to);
              if (!a || !b) return null;
              const lit = related.size === 0 || (related.has(e.from) && related.has(e.to));
              const focused = Boolean(focusId) && lit && related.size > 0;
              if (focused) return null;
              const x1 = a.x + NODE_W;
              const y1 = a.y + NODE_H / 2;
              const x2 = b.x;
              const y2 = b.y + NODE_H / 2;
              const mid = (x1 + x2) / 2;
              const bow = Math.max(-28, Math.min(28, (y2 - y1) * 0.28));
              return (
                <path
                  key={`${e.from}->${e.to}`}
                  d={`M${x1} ${y1} C${mid} ${y1 + bow} ${mid} ${y2 - bow} ${x2} ${y2}`}
                  fill="none"
                  strokeWidth={1.15}
                  className={cn(
                    "stroke-primary/35 transition-opacity",
                    focusId && "opacity-[0.12]",
                  )}
                />
              );
            })}
            {edges.map((e) => {
              const a = nodes.find((n) => n.id === e.from);
              const b = nodes.find((n) => n.id === e.to);
              if (!a || !b) return null;
              const focused =
                Boolean(focusId) && related.has(e.from) && related.has(e.to) && related.size > 0;
              if (!focused) return null;
              const x1 = a.x + NODE_W;
              const y1 = a.y + NODE_H / 2;
              const x2 = b.x;
              const y2 = b.y + NODE_H / 2;
              const mid = (x1 + x2) / 2;
              const bow = Math.max(-28, Math.min(28, (y2 - y1) * 0.28));
              const d = `M${x1} ${y1} C${mid} ${y1 + bow} ${mid} ${y2 - bow} ${x2} ${y2}`;
              return (
                <g key={`${focusId}:${e.from}->${e.to}`}>
                  <path
                    d={d}
                    pathLength={1}
                    fill="none"
                    strokeWidth={4}
                    strokeLinecap="round"
                    className="edge-draw stroke-primary/20"
                  />
                  <path
                    d={d}
                    pathLength={1}
                    fill="none"
                    strokeWidth={1.35}
                    strokeLinecap="round"
                    className="edge-draw stroke-primary"
                  />
                  {pinnedId ? (
                    <path
                      d={d}
                      fill="none"
                      strokeWidth={1.35}
                      className="edge-flow stroke-primary-foreground"
                    />
                  ) : null}
                </g>
              );
            })}
            {nodes.map((n) => {
              const lit = related.size === 0 || related.has(n.id);
              const isPinned = pinnedId === n.id;
              const isHovered = hover === n.id;
              const isRelated = Boolean(focusId) && lit && !isHovered && !isPinned;
              const solid = n.kind === "project";
              const tip = [n.label, n.sub].filter(Boolean).join(" — ");
              return (
                <g
                  key={n.id}
                  transform={`translate(${n.x}, ${n.y})`}
                  className="cursor-pointer"
                  onMouseEnter={() => setHover(n.id)}
                  onMouseLeave={() => setHover(null)}
                  onClick={() => onNodeClick(n)}
                >
                  <title>{tip}</title>
                  <g
                    className={cn(
                      "map-node",
                      (isHovered || isPinned) && "map-node-hover",
                      isRelated && "map-node-related",
                      focusId && !lit && "opacity-40",
                    )}
                  >
                    <rect
                      width={NODE_W}
                      height={NODE_H}
                      rx={15}
                      strokeWidth={isPinned || isHovered ? 1.5 : 1}
                      className={cn(
                        "transition-colors duration-200",
                        solid ? "fill-primary" : "fill-card",
                        isPinned || isHovered
                          ? "stroke-primary"
                          : isRelated
                            ? "stroke-primary/50"
                            : "stroke-border",
                      )}
                    />
                    <text
                      x={14}
                      y={20}
                      className={cn(
                        "text-[12px]",
                        solid ? "fill-primary-foreground" : "fill-foreground",
                      )}
                    >
                      {shortText(n.label, LABEL_MAX)}
                    </text>
                    <text
                      x={14}
                      y={35}
                      className={cn(
                        "text-[10px]",
                        solid ? "fill-primary-foreground/75" : "fill-muted-foreground",
                      )}
                    >
                      {shortText(n.sub, SUB_MAX)}
                    </text>
                  </g>
                </g>
              );
            })}
          </svg>
        </div>
        <div className="flex items-center justify-between px-3 pb-1 pt-3">
          <p className="text-xs text-muted-foreground">
            {nodes.length} nodes · {edges.length} links
          </p>
          <Link
            to="/hosts"
            className="flex items-center gap-1 text-sm font-medium text-primary hover:underline"
          >
            Open hosts <ArrowRight className="size-4" />
          </Link>
        </div>
      </section>

      {inspectorOpen && pinnedNode ? (
        <section className="mt-4 rounded-[28px] bg-card p-3 shadow-soft">
          <header className="flex flex-wrap items-center justify-between gap-3 px-3 pb-3 pt-2">
            <div className="min-w-0">
              <h2 className="truncate text-lg font-semibold tracking-tight">{pinnedNode.label}</h2>
              <p className="mt-0.5 text-xs text-muted-foreground">
                {TIER_LABELS[pinnedNode.tier]} · {pinnedNode.sub}
              </p>
            </div>
            <div className="flex items-center gap-2">
              {pinnedNode.kind === "host" ? (
                <Link
                  to="/hosts/$host"
                  params={{ host: pinnedNode.ref }}
                  className="text-sm font-medium text-primary hover:underline"
                >
                  Open host
                </Link>
              ) : null}
              {pinnedNode.kind === "role" ? (
                <Link
                  to="/roles/$role"
                  params={{ role: pinnedNode.ref }}
                  className="text-sm font-medium text-primary hover:underline"
                >
                  Open role
                </Link>
              ) : null}
              <button
                type="button"
                onClick={clearPin}
                className="h-9 rounded-xl px-3 text-sm text-muted-foreground hover:bg-surface hover:text-primary"
              >
                Unpin
              </button>
            </div>
          </header>
          {neighbors.length === 0 ? (
            <p className="px-3 pb-3 text-sm text-muted-foreground">No direct links.</p>
          ) : (
            <div className="grid gap-3 px-3 pb-3 sm:grid-cols-2 xl:grid-cols-4">
              {neighborsByKind.map((group) => (
                <div key={group.kind} className="rounded-2xl bg-surface p-3">
                  <p className="text-[11px] font-medium uppercase tracking-[0.14em] text-muted-foreground">
                    {KIND_LABEL[group.kind]}
                  </p>
                  <ul className="mt-2 space-y-1 text-[13px]">
                    {group.items.map((n) => (
                      <li key={n.id}>
                        <button
                          type="button"
                          onClick={() => pinNode(n)}
                          className="max-w-full truncate text-left hover:text-primary"
                        >
                          {n.label}
                        </button>
                      </li>
                    ))}
                  </ul>
                </div>
              ))}
            </div>
          )}
        </section>
      ) : null}
    </>
  );
}
