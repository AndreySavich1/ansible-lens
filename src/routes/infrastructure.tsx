import { createFileRoute } from "@tanstack/react-router";
import { useState } from "react";
import { useAppState } from "@/lib/app-state";
import { PageHeader, Chip } from "@/components/primitives";
import { InfrastructureMap } from "@/components/infrastructure-map";
import { ReadmePanel } from "@/components/readme-panel";
import { useEnvironments, useRepositoryReadme } from "@/lib/api/hooks";
import { FALLBACK_ENVIRONMENTS } from "@/lib/types";
import { useT } from "@/lib/i18n";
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
  const t = useT();
  const { data: envCatalog } = useEnvironments();
  const { data: readme } = useRepositoryReadme("");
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
            <div
              role="group"
              aria-label="Map scope"
              className="inline-flex h-11 items-center gap-0.5 rounded-2xl bg-surface p-1"
            >
              {[
                { v: true, label: `Only ${env.label}` },
                { v: false, label: "All environments" },
              ].map((o) => (
                <button
                  key={String(o.v)}
                  type="button"
                  aria-pressed={filterEnv === o.v}
                  onClick={() => setFilterEnv(o.v)}
                  className={cn(
                    "h-9 rounded-xl px-3.5 text-sm transition-colors",
                    filterEnv === o.v
                      ? "bg-card font-medium text-primary shadow-soft"
                      : "text-muted-foreground hover:text-foreground",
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
      <ReadmePanel
        title={t("overview.readme")}
        content={readme?.content}
        baseDir={readme?.directory ?? ""}
        className="mt-3"
      />
    </>
  );
}
