import { useNavigate } from "@tanstack/react-router";
import { useAppState } from "@/lib/app-state";
import {
  CommandDialog,
  CommandEmpty,
  CommandGroup,
  CommandInput,
  CommandItem,
  CommandList,
} from "@/components/ui/command";
import {
  useHosts,
  useProjectPlaybooks,
  useProjects,
  useRoles,
  useRuns,
  useVariables,
} from "@/lib/api/hooks";
import { FolderGit2, Layers, Package, Play, Search, Server, Variable } from "lucide-react";
import { role_short } from "@/lib/role-utils";
import { useT } from "@/lib/i18n";

export function CommandPalette() {
  const { searchOpen, setSearchOpen, project, setProject } = useAppState();
  const navigate = useNavigate();
  const t = useT();
  const { data: roles = [] } = useRoles();
  const { data: hosts = [] } = useHosts(project);
  const { data: playbooks = [] } = useProjectPlaybooks(project);
  const { data: projects = [] } = useProjects();
  const { data: variables = [] } = useVariables(project);
  const { data: runs = [] } = useRuns(project);

  const go = (fn: () => void) => {
    setSearchOpen(false);
    fn();
  };

  return (
    <CommandDialog open={searchOpen} onOpenChange={setSearchOpen}>
      <CommandInput placeholder={t("search.placeholder")} />
      <CommandList className="max-h-[420px]">
        <CommandEmpty>{t("search.empty")}</CommandEmpty>

        <CommandGroup heading={t("search.projects")}>
          {projects.map((p) => (
            <CommandItem
              key={p.id}
              value={`project ${p.id} ${p.label} ${p.description}`}
              onSelect={() =>
                go(() => {
                  setProject(p.id);
                  void navigate({ to: "/" });
                })
              }
            >
              <Search className="size-3.5 text-primary" />
              <span className="text-[12.5px]">{p.label}</span>
              <span className="mono ml-auto text-[11px] text-muted-foreground">{p.id}</span>
            </CommandItem>
          ))}
        </CommandGroup>

        <CommandGroup heading={t("search.roles")}>
          {roles.map((r) => (
            <CommandItem
              key={r.name}
              value={`role ${r.name} ${r.short}`}
              onSelect={() => go(() => navigate({ to: "/roles/$role", params: { role: r.short } }))}
            >
              <Package className="size-3.5 text-primary" />
              <span className="mono text-[12.5px]">{r.name}</span>
              <span className="mono ml-auto text-[11px] text-muted-foreground">{r.version}</span>
            </CommandItem>
          ))}
        </CommandGroup>

        <CommandGroup heading={t("search.playbooks")}>
          {playbooks.map((p) => (
            <CommandItem
              key={p.path}
              value={`playbook service ${p.project} ${p.name} ${p.path}`}
              onSelect={() =>
                go(() =>
                  navigate({
                    to: "/services/$serviceId",
                    params: { serviceId: playbookServiceId(p.path) },
                  }),
                )
              }
            >
              <Layers className="size-3.5 text-primary" />
              <span className="mono text-[12.5px]">{p.path}</span>
            </CommandItem>
          ))}
        </CommandGroup>

        <CommandGroup heading={t("search.hosts")}>
          {hosts.map((h) => (
            <CommandItem
              key={h.name}
              value={`host ${h.name} ${h.ip ?? ""} ${h.groups.join(" ")}`}
              onSelect={() => go(() => navigate({ to: "/hosts/$host", params: { host: h.name } }))}
            >
              <Server className="size-3.5 text-primary" />
              <span className="mono text-[12.5px]">{h.name}</span>
              <span className="mono ml-auto text-[11px] text-muted-foreground">{h.ip}</span>
            </CommandItem>
          ))}
        </CommandGroup>

        <CommandGroup heading={t("search.variables")}>
          {variables.slice(0, 80).map((v) => (
            <CommandItem
              key={v.name}
              value={`variable ${v.name}`}
              onSelect={() =>
                go(() =>
                  navigate({
                    to: "/variables",
                    search: { name: v.name, host: v.hosts[0]?.host ?? "" },
                  }),
                )
              }
            >
              <Variable className="size-3.5 text-primary" />
              <span className="mono text-[12.5px]">{v.name}</span>
            </CommandItem>
          ))}
        </CommandGroup>

        <CommandGroup heading={t("search.runs")}>
          {runs.slice(0, 20).map((run) => (
            <CommandItem
              key={run.id}
              value={`run ${run.id} ${run.playbook} ${run.status} ${run.mode}`}
              onSelect={() => go(() => navigate({ to: "/runs/$runId", params: { runId: run.id } }))}
            >
              <Play className="size-3.5 text-primary" />
              <span className="mono text-[12.5px]">{run.id.slice(0, 8)}</span>
              <span className="ml-2 truncate text-[11px] text-muted-foreground">
                {run.playbook}
              </span>
            </CommandItem>
          ))}
        </CommandGroup>

        <CommandGroup heading={t("search.navigation")}>
          <CommandItem
            value="repository requirements"
            onSelect={() =>
              go(() => navigate({ to: "/repository", search: { file: "", line: 0 } }))
            }
          >
            <FolderGit2 className="size-3.5 text-primary" />
            <span className="text-[12.5px]">{t("nav.repository")}</span>
          </CommandItem>
          <CommandItem
            value="deployments preview check diff"
            onSelect={() => go(() => navigate({ to: "/deployments", search: { playbook: "" } }))}
          >
            <Play className="size-3.5 text-primary" />
            <span className="text-[12.5px]">{t("nav.deployments")}</span>
          </CommandItem>
        </CommandGroup>
      </CommandList>
    </CommandDialog>
  );
}

export function playbookServiceId(path: string): string {
  return path.replaceAll("/", "__");
}

export function playbookPathFromServiceId(id: string): string {
  return id.replaceAll("__", "/");
}

export function shortRoles(roles: string[]): string[] {
  return roles.map(role_short);
}
