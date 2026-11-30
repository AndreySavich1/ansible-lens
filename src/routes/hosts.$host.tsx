import { createFileRoute, Link } from "@tanstack/react-router";
import { useMemo } from "react";
import { Chip, PageHeader, Panel } from "@/components/primitives";
import { VariableTracePanel } from "@/components/variable-trace-panel";
import { useHost, useRoles, useVariableTrace, useVariables } from "@/lib/api/hooks";
import { useAppState } from "@/lib/app-state";
import { useT } from "@/lib/i18n";

export const Route = createFileRoute("/hosts/$host")({
  head: ({ params }) => ({
    meta: [{ title: `${params.host} — Ansible Lens` }],
  }),
  component: HostDetailPage,
});

function HostDetailPage() {
  const { host } = Route.useParams();
  const { project } = useAppState();
  const t = useT();
  const { data, isLoading, error } = useHost(project, host);
  const { data: roles = [] } = useRoles();
  const { data: variables = [] } = useVariables(project);

  const hostVars = useMemo(
    () =>
      variables
        .map((v) => {
          const hit = v.hosts.find((h) => h.host === host);
          if (!hit) return null;
          return {
            name: v.name,
            effective: hit.effectiveValue,
            scope: hit.scope,
            is_secret: v.is_secret,
          };
        })
        .filter(Boolean) as Array<{
        name: string;
        effective: unknown;
        scope: string | null;
        is_secret: boolean;
      }>,
    [variables, host],
  );

  const highlight =
    hostVars.find((v) => v.name === "grafana_port")?.name ?? hostVars[0]?.name ?? "";
  const { data: trace } = useVariableTrace(project, host, highlight);

  if (isLoading) return <div className="text-[12px] text-muted-foreground">Loading host…</div>;
  if (error || !data)
    return <div className="text-[12px] text-destructive">Host not found in {project}.</div>;

  return (
    <>
      <PageHeader
        title={data.name}
        subtitle={data.ip ?? "no ansible_host"}
        meta={
          <>
            <Chip tone="primary">{data.project}</Chip>
            <Chip tone="muted">{data.groups.length} groups</Chip>
          </>
        }
      />
      <div className="grid gap-3 lg:grid-cols-2">
        <Panel title="Membership">
          <div className="flex flex-wrap gap-1.5">
            {data.groups.map((g) => (
              <Chip key={g}>{g}</Chip>
            ))}
          </div>
        </Panel>
        <Panel title="Roles">
          <div className="flex flex-wrap gap-1.5">
            {data.roles.map((short) => {
              const role = roles.find((r) => r.short === short);
              return (
                <Link key={short} to="/roles/$role" params={{ role: short }}>
                  <Chip tone="primary">{role?.name ?? short}</Chip>
                </Link>
              );
            })}
            {data.roles.length === 0 ? (
              <span className="text-[12px] text-muted-foreground">
                No roles resolved from playbooks.
              </span>
            ) : null}
          </div>
        </Panel>
        <Panel title="Playbooks" bodyClassName="p-0">
          {data.playbooks.map((p) => (
            <div
              key={p}
              className="mono border-b border-border/60 px-3 py-1.5 text-[12px] last:border-0"
            >
              {p}
            </div>
          ))}
        </Panel>
        <Panel title="Resolved variables" bodyClassName="p-0">
          {hostVars.length === 0 ? (
            <div className="px-3 py-2 text-[12px] text-muted-foreground">
              No variables resolved for this host.
            </div>
          ) : (
            hostVars.slice(0, 40).map((v) => (
              <Link
                key={v.name}
                to="/variables"
                search={{ name: v.name, host }}
                className="flex items-center gap-2 border-b border-border/60 px-3 py-1.5 last:border-0 hover:bg-surface-2/60"
              >
                <span className="mono text-[12px]">{v.name}</span>
                <Chip tone="muted">{v.scope ?? "—"}</Chip>
                <span className="mono ml-auto max-w-[50%] shrink-0 truncate text-[11.5px] text-muted-foreground">
                  {shownValue(v.is_secret, v.effective)}
                </span>
              </Link>
            ))
          )}
        </Panel>
        {trace && trace.chain.length > 0 ? (
          <Panel title={`Trace · ${trace.name}`} className="lg:col-span-2">
            <VariableTracePanel trace={trace} />
            <Link
              to="/variables"
              search={{ name: trace.name, host }}
              className="mt-3 inline-block text-[12px] text-primary"
            >
              {t("variables.title")} →
            </Link>
          </Panel>
        ) : null}
      </div>
    </>
  );
}

function formatValue(value: unknown): string {
  if (value === null || value === undefined) return "—";
  if (typeof value === "string") return value;
  try {
    return JSON.stringify(value);
  } catch {
    return String(value);
  }
}

function shownValue(isSecret: boolean, value: unknown): string {
  const text = formatValue(value);
  if (!isSecret) return text;
  if (
    !text ||
    text === "[ SECRET ]" ||
    text.includes("$ANSIBLE_VAULT") ||
    text.trim().startsWith("!vault")
  ) {
    return "[ SECRET ]";
  }
  return text;
}
