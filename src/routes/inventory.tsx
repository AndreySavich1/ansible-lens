import { createFileRoute, Link } from "@tanstack/react-router";
import { useState, type FormEvent } from "react";
import { useAppState } from "@/lib/app-state";
import { Chip, PageHeader, Panel } from "@/components/primitives";
import { useGroups, useHosts, useProject, useUpsertGroup } from "@/lib/api/hooks";
import { useT } from "@/lib/i18n";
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

export const Route = createFileRoute("/inventory")({
  head: () => ({
    meta: [
      { title: "Inventory — Ansible Lens" },
      { name: "description", content: "Inventory groups and their host membership per project." },
      { property: "og:title", content: "Inventory — Ansible Lens" },
      { property: "og:description", content: "Groups, children and host membership." },
    ],
  }),
  component: InventoryPage,
});

function InventoryPage() {
  const { project } = useAppState();
  const t = useT();
  const { data: projectMeta } = useProject(project);
  const { data: groups = [], isLoading, error } = useGroups(project);
  const { data: hosts = [] } = useHosts(project);
  const hostByName = Object.fromEntries(hosts.map((h) => [h.name, h]));
  const upsertGroup = useUpsertGroup(project);
  const [groupName, setGroupName] = useState("");
  const [children, setChildren] = useState("");

  const onAddGroup = (e: FormEvent) => {
    e.preventDefault();
    upsertGroup.mutate(
      { name: groupName.trim(), children: parseCommaList(children) },
      {
        onSuccess: () => {
          setGroupName("");
          setChildren("");
        },
      },
    );
  };

  const onGroupName = (e: InputChange) => setGroupName(e.target.value);
  const onChildren = (e: InputChange) => setChildren(e.target.value);

  return (
    <>
      <PageHeader
        title={t("inventory.title")}
        subtitle={projectMeta?.inventory_path ?? `inventories/${project}`}
        meta={<Chip tone="primary">{project}</Chip>}
      />

      <CrudPanel title={t("inventory.addGroup")} className="mb-3">
        {!project ? (
          <p className="text-[12px] text-muted-foreground">{t("crud.needProject")}</p>
        ) : (
          <form onSubmit={onAddGroup} className="grid gap-3 md:grid-cols-2">
            <div>
              <FieldLabel>{t("inventory.groupName")}</FieldLabel>
              <FieldInput value={groupName} onChange={onGroupName} required />
            </div>
            <div>
              <FieldLabel>{t("inventory.childrenHint")}</FieldLabel>
              <FieldInput value={children} onChange={onChildren} />
            </div>
            <div className="md:col-span-2">
              <FormActions pending={upsertGroup.isPending} submitLabel={t("common.add")} />
              <MutationStatus
                isSuccess={upsertGroup.isSuccess}
                isError={upsertGroup.isError}
                errorMessage={errorDetail(upsertGroup.error)}
              />
            </div>
          </form>
        )}
      </CrudPanel>

      {isLoading ? (
        <div className="text-[12px] text-muted-foreground">{t("inventory.loading")}</div>
      ) : error ? (
        <div className="text-[12px] text-destructive">{t("common.failedLoad")}</div>
      ) : (
        <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
          {groups.map((g) => (
            <Panel
              key={g.name}
              title={
                <span className="flex items-center gap-2">
                  <span className="mono normal-case tracking-normal">{g.name}</span>
                  {g.children.length > 0 ? (
                    <Chip tone="muted">
                      {g.children.length} {t("inventory.children")}
                    </Chip>
                  ) : null}
                </span>
              }
              bodyClassName="p-0"
            >
              {g.hosts.length === 0 ? (
                <div className="px-3 py-2 text-[12px] text-muted-foreground">
                  {t("inventory.noHosts")}
                </div>
              ) : (
                g.hosts.map((name) => (
                  <Link
                    key={name}
                    to="/hosts/$host"
                    params={{ host: name }}
                    className="mono flex items-center gap-2 border-b border-border/60 px-3 py-1.5 text-[12px] last:border-0 hover:bg-surface-2/60"
                  >
                    {name}
                    <span className="ml-auto text-[11px] text-muted-foreground">
                      {hostByName[name]?.ip ?? "—"}
                    </span>
                  </Link>
                ))
              )}
            </Panel>
          ))}
        </div>
      )}
    </>
  );
}
