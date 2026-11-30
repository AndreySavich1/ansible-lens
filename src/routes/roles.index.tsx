import { createFileRoute, Link } from "@tanstack/react-router";
import { useMemo, useState, type FormEvent } from "react";
import { Chip, PageHeader, Panel } from "@/components/primitives";
import { useAddRole, useCollections, useRoles } from "@/lib/api/hooks";
import { useT } from "@/lib/i18n";
import {
  CrudPanel,
  FieldInput,
  FieldLabel,
  FormActions,
  MutationStatus,
  SuggestInput,
  errorDetail,
  type InputChange,
} from "@/components/crud-form";

export const Route = createFileRoute("/roles/")({
  head: () => ({
    meta: [
      { title: "Role Catalog — Ansible Lens" },
      { name: "description", content: "Shared Ansible roles installed from requirements.yml." },
      { property: "og:title", content: "Role Catalog — Ansible Lens" },
      {
        property: "og:description",
        content: "Shared Ansible roles installed from requirements.yml.",
      },
    ],
  }),
  component: RolesPage,
});

function RolesPage() {
  const t = useT();
  const { data: roles = [], isLoading, error } = useRoles();
  const { data: collections = [] } = useCollections();
  const addRole = useAddRole();
  const [name, setName] = useState("");
  const [src, setSrc] = useState("");
  const [version, setVersion] = useState("");
  const [query, setQuery] = useState("");

  const roleNameOptions = useMemo(
    () =>
      roles.map((r) => ({
        value: r.short,
        hint: r.version ?? r.src,
      })),
    [roles],
  );

  const filteredRoles = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return roles;
    return roles.filter((r) => {
      const hay = `${r.name} ${r.short} ${r.src} ${r.version ?? ""}`.toLowerCase();
      return hay.includes(q);
    });
  }, [roles, query]);

  const onAdd = (e: FormEvent) => {
    e.preventDefault();
    const payload: { name: string; src: string; version?: string } = {
      name: name.trim(),
      src: src.trim(),
    };
    if (version.trim()) payload.version = version.trim();
    addRole.mutate(payload, {
      onSuccess: () => {
        setName("");
        setSrc("");
        setVersion("");
      },
    });
  };

  const onName = (next: string) => setName(next);
  const onPickName = (next: string) => {
    setName(next);
    const match = roles.find((r) => r.short === next || r.name === next);
    if (match) {
      setSrc(match.src);
      setVersion(match.version ?? "");
    }
  };
  const onSrc = (e: InputChange) => setSrc(e.target.value);
  const onVersion = (e: InputChange) => setVersion(e.target.value);
  const onQuery = (e: InputChange) => setQuery(e.target.value);

  return (
    <>
      <PageHeader
        title={t("roles.title")}
        subtitle={t("roles.subtitle")}
        meta={<Chip tone="muted">{t("roles.sharedLayer")}</Chip>}
      />

      <CrudPanel title={t("roles.addTitle")} className="mb-3">
        <form onSubmit={onAdd} className="grid gap-3 md:grid-cols-3">
          <div>
            <FieldLabel>{t("roles.name")}</FieldLabel>
            <SuggestInput
              value={name}
              onChange={onName}
              onPick={onPickName}
              options={roleNameOptions}
              required
              placeholder="grafana"
            />
          </div>
          <div>
            <FieldLabel>{t("roles.src")}</FieldLabel>
            <FieldInput value={src} onChange={onSrc} required placeholder="git+https://…" />
          </div>
          <div>
            <FieldLabel>{t("roles.version")}</FieldLabel>
            <FieldInput value={version} onChange={onVersion} placeholder="v1.2.3" />
          </div>
          <div className="md:col-span-3">
            <FormActions pending={addRole.isPending} submitLabel={t("common.add")} />
            <MutationStatus
              isSuccess={addRole.isSuccess}
              isError={addRole.isError}
              errorMessage={errorDetail(addRole.error)}
            />
          </div>
        </form>
      </CrudPanel>

      {isLoading ? (
        <div className="text-[12px] text-muted-foreground">{t("roles.loading")}</div>
      ) : error ? (
        <div className="text-[12px] text-destructive">{t("common.failedLoad")}</div>
      ) : (
        <>
          <div className="mb-3">
            <FieldInput
              value={query}
              onChange={onQuery}
              placeholder={t("roles.search")}
              autoComplete="off"
              spellCheck={false}
            />
          </div>
          <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
            {filteredRoles.map((r) => (
              <Link
                key={r.name}
                to="/roles/$role"
                params={{ role: r.short }}
                className="panel p-3 hover:border-primary/60"
              >
                <div className="mono flex items-center gap-2 text-[12.5px]">
                  {r.name}
                  <span className="ml-auto text-muted-foreground">
                    {r.local ? t("roles.local") : (r.version ?? t("roles.unpinned"))}
                  </span>
                </div>
                <p className="mt-1.5 truncate text-[12px] text-muted-foreground">{r.src}</p>
                <div className="mt-3 flex flex-wrap items-center gap-1.5">
                  {r.used_by.map((p) => (
                    <Chip key={p} tone="primary">
                      {p}
                    </Chip>
                  ))}
                  <Chip tone="muted">
                    {r.hosts} {t("overview.hosts").toLowerCase()}
                  </Chip>
                  {r.local ? null : (
                    <Chip tone={r.update_available ? "warning" : "success"} className="ml-auto">
                      {r.update_available
                        ? t("roles.available", { version: r.latest ?? "" })
                        : t("roles.upToDate")}
                    </Chip>
                  )}
                </div>
              </Link>
            ))}
            {filteredRoles.length === 0 ? (
              <div className="text-[12px] text-muted-foreground">{t("roles.noMatch")}</div>
            ) : null}
          </div>
        </>
      )}
      <Panel title={t("roles.collections")} className="mt-3" bodyClassName="p-3">
        <div className="flex flex-wrap gap-2">
          {collections.map((c) => (
            <Chip key={c.name} tone="muted">
              <span className="mono">
                {c.name}
                {c.version ? ` @ ${c.version}` : ""}
              </span>
            </Chip>
          ))}
          {collections.length === 0 ? (
            <span className="text-[12px] text-muted-foreground">{t("roles.noCollections")}</span>
          ) : null}
        </div>
      </Panel>
    </>
  );
}
