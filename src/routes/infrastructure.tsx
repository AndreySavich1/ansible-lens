import { createFileRoute, Link } from "@tanstack/react-router";
import { useState } from "react";
import { useAppState } from "@/lib/app-state";
import { PageHeader, Chip } from "@/components/primitives";
import { InfrastructureMap } from "@/components/infrastructure-map";
import { useEnvironments } from "@/lib/api/hooks";
import { FALLBACK_ENVIRONMENTS } from "@/lib/types";
import { cn } from "@/lib/utils";

export const Route = createFileRoute("/infrastructure")({
  head: () => ({
    meta: [
      { title: "Infrastructure Map — Ansible Lens" },
      {
        name: "description",
        content: "Interactive graph of projects, environments, playbooks, roles and hosts.",
      },
    ],
  }),
  component: InfrastructurePage,
});

function InfrastructurePage() {
  const { project, environment } = useAppState();
  const { data: envCatalog } = useEnvironments();
  const [filterEnv, setFilterEnv] = useState(true);
  const envOptions = envCatalog?.environments?.length
    ? envCatalog.environments
    : FALLBACK_ENVIRONMENTS;
  const env = envOptions.find((e) => e.id === environment) ?? envOptions[0]!;
  const scopeEnvironments = envCatalog?.filters_hosts ?? false;

  return (
    <>
      <PageHeader
        title="Infrastructure Map"
        subtitle="Relationships resolved from inventory groups, playbook role bindings and requirements.yml."
        meta={
          <>
            <Chip tone="primary">{project}</Chip>
            <Chip tone={env.protected ? "danger" : "muted"}>{env.label}</Chip>
          </>
        }
        actions={
          scopeEnvironments ? (
            <div className="flex items-center rounded-sm border border-border p-0.5">
              {[
                { v: true, label: `Scoped to ${env.label}` },
                { v: false, label: "All environments" },
              ].map((o) => (
                <button
                  key={String(o.v)}
                  onClick={() => setFilterEnv(o.v)}
                  className={cn(
                    "h-6 rounded-sm px-2 text-[11.5px]",
                    filterEnv === o.v ? "bg-surface-2 text-foreground" : "text-muted-foreground",
                  )}
                >
                  {o.label}
                </button>
              ))}
            </div>
          ) : null
        }
      />

      <InfrastructureMap
        project={project}
        environment={environment}
        filterEnv={scopeEnvironments && filterEnv}
        detectedEnvironments={envCatalog?.environments ?? []}
        filtersHosts={scopeEnvironments}
      />

      <div className="mt-3 flex flex-wrap items-center gap-3 text-[11.5px] text-muted-foreground">
        <span>Click to pin · inspector opens below the map · Esc unpins</span>
        <Link to="/hosts" className="ml-auto text-primary">
          Open hosts →
        </Link>
      </div>
    </>
  );
}
