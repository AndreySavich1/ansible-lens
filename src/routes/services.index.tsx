import { createFileRoute, Link } from "@tanstack/react-router";
import { Chip, PageHeader, Panel } from "@/components/primitives";
import { useAppState } from "@/lib/app-state";
import { useHosts, useProjectPlaybooks } from "@/lib/api/hooks";
import { playbookServiceId } from "@/components/command-palette";
import { role_short } from "@/lib/role-utils";

export const Route = createFileRoute("/services/")({
  head: () => ({
    meta: [{ title: "Services — Ansible Lens" }],
  }),
  component: ServicesPage,
});

function ServicesPage() {
  const { project } = useAppState();
  const { data: playbooks = [], isLoading, error } = useProjectPlaybooks(project);
  const { data: hosts = [] } = useHosts(project);

  return (
    <>
      <PageHeader
        title="Services"
        subtitle="Derived from project playbooks (Phase 1). Dedicated service model arrives in Phase 2."
        meta={<Chip tone="primary">{project}</Chip>}
      />
      {isLoading ? (
        <div className="text-[12px] text-muted-foreground">Loading…</div>
      ) : error ? (
        <div className="text-[12px] text-destructive">Failed to load playbooks.</div>
      ) : (
        <div className="grid gap-3 md:grid-cols-2">
          {playbooks.map((pb) => {
            const shorts = pb.roles.map(role_short);
            const matchedHosts = hosts.filter((h) => h.playbooks.includes(pb.path));
            return (
              <Link
                key={pb.path}
                to="/services/$serviceId"
                params={{ serviceId: playbookServiceId(pb.path) }}
                className="panel block p-3 hover:border-primary/60"
              >
                <div className="flex items-center gap-2">
                  <div className="text-[13px] font-medium">{pb.name ?? pb.path}</div>
                  <Chip tone="muted" className="ml-auto">
                    {matchedHosts.length} hosts
                  </Chip>
                </div>
                <div className="mono mt-1 text-[11.5px] text-muted-foreground">{pb.path}</div>
                <div className="mt-2 flex flex-wrap gap-1">
                  {shorts.map((r) => (
                    <Chip key={r}>{r}</Chip>
                  ))}
                </div>
              </Link>
            );
          })}
        </div>
      )}
      {playbooks.length === 0 && !isLoading ? (
        <Panel>
          <p className="text-[12px] text-muted-foreground">
            No playbooks discovered for this project.
          </p>
        </Panel>
      ) : null}
    </>
  );
}
