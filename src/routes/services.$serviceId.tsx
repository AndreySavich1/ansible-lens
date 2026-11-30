import { createFileRoute, Link } from "@tanstack/react-router";
import { Chip, KeyVal, PageHeader, Panel } from "@/components/primitives";
import { useAppState } from "@/lib/app-state";
import { useHosts, useProjectPlaybooks } from "@/lib/api/hooks";
import { playbookPathFromServiceId } from "@/components/command-palette";
import { role_short } from "@/lib/role-utils";

export const Route = createFileRoute("/services/$serviceId")({
  head: ({ params }) => ({
    meta: [{ title: `${params.serviceId} — Ansible Lens` }],
  }),
  component: ServiceDetailPage,
});

function ServiceDetailPage() {
  const { serviceId } = Route.useParams();
  const path = playbookPathFromServiceId(serviceId);
  const { project } = useAppState();
  const { data: playbooks = [], isLoading } = useProjectPlaybooks(project);
  const { data: hosts = [] } = useHosts(project);
  const pb = playbooks.find((p) => p.path === path);

  if (isLoading) return <div className="text-[12px] text-muted-foreground">Loading…</div>;
  if (!pb) return <div className="text-[12px] text-destructive">Playbook not found: {path}</div>;

  const matched = hosts.filter((h) => h.playbooks.includes(pb.path));

  return (
    <>
      <PageHeader
        title={pb.name ?? pb.path}
        subtitle={pb.path}
        meta={
          <>
            <Chip tone="primary">{project}</Chip>
            <Chip tone="muted">{pb.hosts_pattern ?? "—"}</Chip>
          </>
        }
      />
      <div className="grid gap-3 lg:grid-cols-2">
        <Panel title="Roles">
          <div className="flex flex-wrap gap-1.5">
            {pb.roles.map((r) => {
              const short = role_short(r);
              return (
                <Link key={r} to="/roles/$role" params={{ role: short }}>
                  <Chip tone="primary">{r}</Chip>
                </Link>
              );
            })}
          </div>
        </Panel>
        <Panel title="Details">
          <KeyVal k="Hosts pattern" v={pb.hosts_pattern ?? "—"} />
          <KeyVal k="Matched hosts" v={String(matched.length)} />
        </Panel>
        <Panel title="Hosts" className="lg:col-span-2" bodyClassName="p-0">
          {matched.map((h) => (
            <Link
              key={h.name}
              to="/hosts/$host"
              params={{ host: h.name }}
              className="mono flex items-center gap-2 border-b border-border/60 px-3 py-1.5 text-[12px] last:border-0 hover:bg-surface-2/60"
            >
              {h.name}
              <span className="ml-auto text-muted-foreground">{h.ip ?? "—"}</span>
            </Link>
          ))}
          {matched.length === 0 ? (
            <div className="px-3 py-2 text-[12px] text-muted-foreground">
              No hosts matched for this playbook.
            </div>
          ) : null}
        </Panel>
      </div>
    </>
  );
}
