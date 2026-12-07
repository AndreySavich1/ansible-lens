import { createFileRoute, Link } from "@tanstack/react-router";
import { Chip, PageHeader, Panel } from "@/components/primitives";
import { SetupWelcome } from "@/components/setup-welcome";
import { useAppState } from "@/lib/app-state";
import {
  useHosts,
  useProject,
  useProjectPlaybooks,
  useProjectRoles,
  useRepository,
  useRepositoryReadme,
} from "@/lib/api/hooks";
import { ReadmePanel } from "@/components/readme-panel";
import { useT } from "@/lib/i18n";

export const Route = createFileRoute("/")({
  head: () => ({
    meta: [
      { title: "Overview — Ansible Lens" },
      { name: "description", content: "Project overview from the connected Ansible repository." },
    ],
  }),
  component: OverviewPage,
});

function OverviewPage() {
  const { project, environment } = useAppState();
  const t = useT();
  const { data: repo } = useRepository();
  const { data: meta } = useProject(project);
  const { data: hosts = [] } = useHosts(project);
  const { data: playbooks = [] } = useProjectPlaybooks(project);
  const { data: roles = [] } = useProjectRoles(project);
  const { data: readme } = useRepositoryReadme("");

  if (repo && !repo.configured) {
    return (
      <>
        <PageHeader title={t("overview.title")} subtitle={t("setup.subtitle")} />
        <SetupWelcome />
      </>
    );
  }
  return (
    <>
      <PageHeader
        title={project || t("overview.title")}
        subtitle={meta?.description ?? t("overview.subtitle")}
        meta={
          <>
            <Chip tone="primary">{environment}</Chip>
            <Chip tone="muted">{repo?.commit ?? "—"}</Chip>
          </>
        }
      />
      <div className="grid gap-3 md:grid-cols-4">
        <Stat
          label={t("overview.hosts")}
          value={String(meta?.host_count ?? hosts.length)}
          to="/hosts"
        />
        <Stat label={t("overview.groups")} value={String(meta?.group_count ?? 0)} to="/inventory" />
        <Stat
          label={t("overview.playbooks")}
          value={String(meta?.playbook_count ?? playbooks.length)}
          to="/services"
        />
        <Stat label={t("overview.rolesUsed")} value={String(roles.length)} to="/roles" />
      </div>

      <div className="mt-3 grid gap-3 lg:grid-cols-2">
        <Panel title={t("overview.playbooks")} bodyClassName="p-0">
          {playbooks.map((p) => (
            <div key={p.path} className="border-b border-border/60 px-3 py-2 last:border-0">
              <div className="mono text-[12px]">{p.path}</div>
              <div className="mt-1 text-[11.5px] text-muted-foreground">
                hosts: {p.hosts_pattern ?? "—"} · roles: {p.roles.length}
              </div>
            </div>
          ))}
          {playbooks.length === 0 ? (
            <div className="px-3 py-2 text-[12px] text-muted-foreground">
              {t("overview.noPlaybooks")}
            </div>
          ) : null}
        </Panel>
        <Panel title={t("overview.hosts")} bodyClassName="p-0">
          {hosts.slice(0, 8).map((h) => (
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
        </Panel>
      </div>
      <ReadmePanel
        title={t("overview.readme")}
        content={readme?.content}
        baseDir={readme?.directory ?? ""}
        className="mt-3"
      />
    </>
  );
}

function Stat({ label, value, to }: { label: string; value: string; to: string }) {
  return (
    <Link
      to={to}
      className="panel flex flex-col items-center justify-center px-5 py-5 text-center transition-colors hover:bg-accent"
    >
      <div className="text-xs font-medium text-muted-foreground">{label}</div>
      <div className="mt-1 text-2xl font-semibold tracking-tight">{value}</div>
    </Link>
  );
}
