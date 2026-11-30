import { useEffect, useMemo, useState } from "react";
import { Link } from "@tanstack/react-router";
import { Pin, PinOff, X } from "lucide-react";
import {
  ENVIRONMENTS,
  FALLBACK_ENVIRONMENTS,
  type EnvironmentDefinition,
  type EnvironmentId,
  type ProjectId,
} from "@/lib/types";
import { useHosts, useProjectPlaybooks, useRoles } from "@/lib/api/hooks";
import { role_short } from "@/lib/role-utils";
import { Chip, KeyVal, StatusDot } from "@/components/primitives";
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
const NODE_W = 148;
const NODE_H = 40;
const COL_W = 208;
const LABEL_MAX = 18;
const SUB_MAX = 20;
const MAP_H = "min(72vh, 760px)";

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
    const rowH = 56;
    const padX = 40;
    const padY = 36;
    let maxRows = 1;
    tiers.forEach((tier, ti) => {
      maxRows = Math.max(maxRows, tier.length);
      tier.forEach((node, i) => {
        node.x = padX + ti * COL_W;
        node.y = padY + i * rowH;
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
      <div className="panel p-6 text-[13px] leading-relaxed text-muted-foreground">
        Connect an Ansible Git repository in Settings to index inventory, playbooks and roles. The
        map stays empty until then.
      </div>
    );
  }

  return (
    <div className="panel relative flex flex-col overflow-hidden p-0" style={{ height: MAP_H }}>
      <div className="flex h-9 shrink-0 items-center justify-between gap-2 border-b border-border px-2">
        <div className="flex min-w-0 flex-1 items-center gap-2 overflow-hidden">
          {pinnedNode ? (
            <>
              <Chip tone="primary" className="shrink-0">
                <span className="inline-flex items-center gap-1">
                  <Pin className="size-3" />
                  pinned
                </span>
              </Chip>
              <span className="mono min-w-0 truncate text-[12px]">{pinnedNode.label}</span>
              <span className="hidden shrink-0 text-[11px] text-muted-foreground sm:inline">
                {neighbors.length} links
              </span>
            </>
          ) : (
            <span className="truncate text-[11.5px] text-muted-foreground">
              Click a node to pin · inspector opens below · Esc to unpin
            </span>
          )}
        </div>
        {pinnedNode ? (
          <button
            type="button"
            onClick={clearPin}
            className="inline-flex h-6 items-center gap-1 rounded-sm border border-border px-2 text-[11px] hover:border-border-strong"
          >
            <PinOff className="size-3" />
            Unpin
          </button>
        ) : null}
      </div>

      {/* Map always full-size inside remaining space — never scaled by inspector */}
      <div className="min-h-0 min-w-0 flex-1 overflow-auto">
        <div className="relative" style={{ width, height, minWidth: "100%" }}>
          <svg width={width} height={height} className="block">
            {TIER_LABELS.map((label, i) => (
              <text
                key={label}
                x={40 + i * COL_W}
                y={18}
                className="fill-muted-foreground text-[10px] uppercase tracking-[0.14em]"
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
              return (
                <line
                  key={`${e.from}->${e.to}`}
                  x1={a.x + NODE_W}
                  y1={a.y + NODE_H / 2}
                  x2={b.x}
                  y2={b.y + NODE_H / 2}
                  className={cn(
                    focused
                      ? "stroke-primary/70"
                      : lit
                        ? "stroke-border-strong"
                        : "stroke-border/25",
                  )}
                  strokeWidth={focused ? 1.75 : 1}
                />
              );
            })}
            {nodes.map((n) => {
              const lit = related.size === 0 || related.has(n.id);
              const isPinned = pinnedId === n.id;
              const tip = [n.label, n.sub].filter(Boolean).join(" — ");
              return (
                <g
                  key={n.id}
                  transform={`translate(${n.x}, ${n.y})`}
                  className="cursor-pointer"
                  onMouseEnter={() => setHover(n.id)}
                  onMouseLeave={() => setHover(null)}
                  onClick={() => onNodeClick(n)}
                  opacity={lit ? 1 : 0.18}
                >
                  <title>{tip}</title>
                  <rect
                    width={NODE_W}
                    height={NODE_H}
                    rx={3}
                    className={cn(
                      "stroke-border",
                      n.kind === "project" && "fill-primary/15 stroke-primary/50",
                      n.kind === "environment" &&
                        "fill-[color-mix(in_oklch,var(--chart-4)_18%,transparent)]",
                      n.kind === "service" &&
                        "fill-[color-mix(in_oklch,var(--chart-2)_18%,transparent)]",
                      n.kind === "role" &&
                        "fill-[color-mix(in_oklch,var(--chart-3)_18%,transparent)]",
                      n.kind === "host" &&
                        "fill-[color-mix(in_oklch,var(--chart-1)_20%,transparent)] stroke-[color-mix(in_oklch,var(--chart-1)_45%,transparent)]",
                      isPinned && "stroke-primary stroke-[1.5]",
                    )}
                  />
                  {isPinned ? (
                    <circle cx={NODE_W - 10} cy={10} r={3.5} className="fill-primary" />
                  ) : null}
                  <text x={8} y={16} className="fill-foreground mono text-[11px]">
                    {shortText(n.label, LABEL_MAX)}
                  </text>
                  <text x={8} y={30} className="fill-muted-foreground text-[9px]">
                    {shortText(n.sub, SUB_MAX)}
                  </text>
                </g>
              );
            })}
          </svg>
        </div>
      </div>

      {/* Bottom inspector — overlays map, does not reflow/scale the graph */}
      <div
        className={cn(
          "absolute inset-x-0 bottom-0 z-30 border-t border-border bg-background/95 shadow-[0_-8px_24px_rgba(0,0,0,0.18)] backdrop-blur-sm transition-transform duration-200 ease-out",
          inspectorOpen ? "translate-y-0" : "translate-y-full pointer-events-none",
        )}
        style={{ height: "min(42%, 220px)" }}
        aria-hidden={!inspectorOpen}
      >
        {pinnedNode ? (
          <div className="flex h-full min-h-0 flex-col">
            <div className="flex h-9 shrink-0 items-center justify-between gap-2 border-b border-border px-3">
              <div className="flex min-w-0 flex-1 flex-wrap items-center gap-x-2 gap-y-1">
                <span className="mono min-w-0 max-w-full truncate text-[12px] font-medium">
                  {pinnedNode.label}
                </span>
                <Chip tone="muted" className="shrink-0">
                  {pinnedNode.kind}
                </Chip>
                <Chip tone="muted" className="shrink-0">
                  {neighbors.length} links
                </Chip>
              </div>
              <button
                type="button"
                onClick={clearPin}
                className="rounded-sm p-1 text-muted-foreground hover:text-foreground"
                aria-label="Close inspector"
              >
                <X className="size-3.5" />
              </button>
            </div>

            <div className="grid min-h-0 flex-1 gap-4 overflow-y-auto p-3 sm:grid-cols-[minmax(0,240px)_minmax(0,1fr)]">
              <div className="min-w-0 space-y-2">
                <KeyVal k="Ref" v={pinnedNode.ref} />
                {pinnedNode.sub ? <KeyVal k="Detail" v={pinnedNode.sub} /> : null}
                {pinnedNode.kind === "host" ? (
                  <Link
                    to="/hosts/$host"
                    params={{ host: pinnedNode.ref }}
                    className="inline-block text-[12px] text-primary"
                  >
                    Open host →
                  </Link>
                ) : null}
                {pinnedNode.kind === "role" ? (
                  <Link
                    to="/roles/$role"
                    params={{ role: pinnedNode.ref }}
                    className="inline-block text-[12px] text-primary"
                  >
                    Open role →
                  </Link>
                ) : null}
                {pinnedNode.status ? (
                  <div className="flex items-center gap-2 text-[12px]">
                    <StatusDot status={pinnedNode.status} />
                    <Chip tone="muted">{pinnedNode.status}</Chip>
                  </div>
                ) : null}
              </div>

              <div className="min-w-0">
                <div className="mb-2 text-[11px] font-semibold uppercase tracking-[0.12em] text-muted-foreground">
                  Connections
                </div>
                {neighbors.length === 0 ? (
                  <p className="text-[12px] text-muted-foreground">No direct links.</p>
                ) : (
                  <div className="space-y-3">
                    {neighborsByKind.map((group) => (
                      <div key={group.kind} className="min-w-0">
                        <div className="mb-1 text-[11px] text-muted-foreground">{group.kind}</div>
                        <div className="flex flex-wrap gap-1.5">
                          {group.items.map((n) => (
                            <button
                              key={n.id}
                              type="button"
                              onClick={() => pinNode(n)}
                              className="inline-flex max-w-full min-w-0 items-center gap-1.5 rounded-sm border border-border px-2 py-1 text-left hover:border-border-strong"
                              title={`Pin ${n.label}`}
                            >
                              <Pin className="size-3 shrink-0 text-muted-foreground" />
                              <span className="mono min-w-0 truncate text-[12px]">{n.label}</span>
                            </button>
                          ))}
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </div>
          </div>
        ) : null}
      </div>
    </div>
  );
}
