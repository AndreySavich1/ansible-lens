import { createFileRoute, Link } from "@tanstack/react-router";
import { useState, type FormEvent } from "react";
import { useAppState } from "@/lib/app-state";
import { Chip, PageHeader, Panel, StatusDot } from "@/components/primitives";
import { useDeleteHost, useGroups, useHosts, useProject, useUpsertHost } from "@/lib/api/hooks";
import { useT } from "@/lib/i18n";
import { suggestBranch, usePendingChanges } from "@/lib/pending-changes";
import {
  CrudPanel,
  FieldInput,
  FieldLabel,
  FormActions,
  MutationStatus,
  errorDetail,
  parseCommaList,
  type InputChange,
} from "@/components/crud-form";

export const Route = createFileRoute("/hosts/")({
  head: () => ({
    meta: [
      { title: "Hosts — Ansible Lens" },
      { name: "description", content: "Inventory hosts with groups, roles and last run status." },
      { property: "og:title", content: "Hosts — Ansible Lens" },
      {
        property: "og:description",
        content: "Inventory hosts with groups, roles and last run status.",
      },
    ],
  }),
  component: HostsPage,
});

function HostsPage() {
  const { project } = useAppState();
  const t = useT();
  const { data: projectMeta } = useProject(project);
  const { data: hosts = [], isLoading, error } = useHosts(project);
  const { data: groupList = [] } = useGroups(project);
  const upsert = useUpsertHost(project);
  const remove = useDeleteHost(project);
  const { offer } = usePendingChanges();
  const [name, setName] = useState("");
  const [address, setAddress] = useState("");
  const [groups, setGroups] = useState("");
  const groupPlaceholder = groupList[0]?.name || "web, db";

  const onAdd = (e: FormEvent) => {
    e.preventDefault();
    const payload: { name: string; groups: string[]; ansible_host?: string } = {
      name: name.trim(),
      groups: parseCommaList(groups),
    };
    if (address.trim()) payload.ansible_host = address.trim();
    upsert.mutate(payload, {
      onSuccess: (result) => {
        const token = result.result["change_token"];
        const file = result.result["file"];
        if (typeof token === "string") {
          offer({
            token,
            project,
            name: payload.name,
            file: typeof file === "string" ? file : "",
            branch: suggestBranch(payload.name, token),
            comment: t("hosts.mrCommentAdd", { name: payload.name }),
          });
        }
        setName("");
        setAddress("");
      },
    });
  };

  const onName = (e: InputChange) => setName(e.target.value);
  const onAddress = (e: InputChange) => setAddress(e.target.value);
  const onGroups = (e: InputChange) => setGroups(e.target.value);

  return (
    <>
      <PageHeader
        title={t("hosts.title")}
        subtitle={t("hosts.subtitle", {
          path: projectMeta?.inventory_path ?? `inventories/${project}`,
        })}
      />

      <CrudPanel title={t("hosts.addTitle")} className="mb-3">
        {!project ? (
          <p className="text-[12px] text-muted-foreground">{t("crud.needProject")}</p>
        ) : (
          <form onSubmit={onAdd} className="grid gap-3 md:grid-cols-3">
            <div>
              <FieldLabel>{t("hosts.name")}</FieldLabel>
              <FieldInput value={name} onChange={onName} required />
            </div>
            <div>
              <FieldLabel>{t("hosts.address")}</FieldLabel>
              <FieldInput value={address} onChange={onAddress} placeholder="10.0.0.1" />
            </div>
            <div>
              <FieldLabel>{t("hosts.groups")}</FieldLabel>
              <FieldInput
                value={groups}
                onChange={onGroups}
                required
                placeholder={groupPlaceholder}
              />
            </div>
            <div className="md:col-span-3">
              <FormActions pending={upsert.isPending} submitLabel={t("common.add")} />
              <MutationStatus
                isSuccess={upsert.isSuccess}
                isError={upsert.isError}
                errorMessage={errorDetail(upsert.error)}
              />
            </div>
          </form>
        )}
      </CrudPanel>

      <Panel bodyClassName="p-0">
        {isLoading ? (
          <div className="p-3 text-[12px] text-muted-foreground">{t("hosts.loading")}</div>
        ) : error ? (
          <div className="p-3 text-[12px] text-destructive">{t("common.failedLoad")}</div>
        ) : hosts.length === 0 ? (
          <div className="p-3 text-[12px] text-muted-foreground">{t("hosts.empty")}</div>
        ) : (
          <table className="w-full text-[12.5px]">
            <thead>
              <tr className="border-b border-border text-[10.5px] uppercase tracking-[0.12em] text-muted-foreground">
                <th className="px-3 py-2 text-left font-medium">{t("hosts.colHost")}</th>
                <th className="px-3 py-2 text-left font-medium">{t("hosts.colAddress")}</th>
                <th className="px-3 py-2 text-left font-medium">{t("hosts.colGroups")}</th>
                <th className="px-3 py-2 text-left font-medium">{t("hosts.colRoles")}</th>
                <th className="px-3 py-2 text-right font-medium">{t("hosts.colPlaybooks")}</th>
                <th className="px-3 py-2 text-right font-medium" />
              </tr>
            </thead>
            <tbody>
              {hosts.map((h) => (
                <tr
                  key={h.name}
                  className="border-b border-border/60 last:border-0 hover:bg-surface-2/60"
                >
                  <td className="px-3 py-2">
                    <Link
                      to="/hosts/$host"
                      params={{ host: h.name }}
                      className="mono flex items-center gap-2"
                    >
                      <StatusDot status="unknown" />
                      {h.name}
                    </Link>
                  </td>
                  <td className="mono px-3 py-2 text-muted-foreground">{h.ip ?? "—"}</td>
                  <td className="px-3 py-2">
                    <div className="flex flex-wrap gap-1">
                      {h.groups.map((g) => (
                        <Chip key={g}>{g}</Chip>
                      ))}
                    </div>
                  </td>
                  <td className="mono px-3 py-2 text-[11.5px] text-muted-foreground">
                    {h.roles.length}
                  </td>
                  <td className="mono px-3 py-2 text-right text-[11.5px] text-muted-foreground">
                    {h.playbooks.length}
                  </td>
                  <td className="px-3 py-2 text-right">
                    <button
                      type="button"
                      className="text-[11px] text-destructive hover:underline"
                      disabled={remove.isPending}
                      onClick={() => {
                        if (window.confirm(t("hosts.deleteConfirm"))) {
                          remove.mutate(h.name, {
                            onSuccess: (result) => {
                              const token = result.result["change_token"];
                              const file = result.result["file"];
                              if (typeof token !== "string") return;
                              offer({
                                token,
                                project,
                                name: h.name,
                                file: typeof file === "string" ? file : "",
                                branch: suggestBranch(h.name, token),
                                comment: t("hosts.mrCommentRemove", { name: h.name }),
                              });
                            },
                          });
                        }
                      }}
                    >
                      {t("common.delete")}
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </Panel>
    </>
  );
}
