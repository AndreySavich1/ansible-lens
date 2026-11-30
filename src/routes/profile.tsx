import { createFileRoute, Link } from "@tanstack/react-router";
import { useEffect, useMemo, useState } from "react";
import { Chip, KeyVal, PageHeader, Panel } from "@/components/primitives";
import {
  FieldInput,
  FieldLabel,
  FieldSelect,
  FormActions,
  MutationStatus,
} from "@/components/crud-form";
import { useAppState } from "@/lib/app-state";
import {
  useAuthProviders,
  useCreateUser,
  useDeleteUser,
  useMe,
  useProjects,
  useRbacMatrix,
  useUpdateUser,
  useUsers,
} from "@/lib/api/hooks";
import { ApiError } from "@/lib/api/client";
import { useT } from "@/lib/i18n";
import type { ApiUser } from "@/lib/types";
import { cn } from "@/lib/utils";

export const Route = createFileRoute("/profile")({
  head: () => ({
    meta: [{ title: "Profile — Ansible Lens" }],
  }),
  component: ProfilePage,
});

const ROLES = ["viewer", "operator", "admin"] as const;

function formatApiError(error: unknown): string {
  if (error instanceof ApiError) {
    const body = error.body;
    if (body && typeof body === "object" && body !== null && "detail" in body) {
      return String((body as { detail: unknown }).detail);
    }
    return error.message;
  }
  if (error instanceof Error) return error.message;
  return String(error ?? "unknown error");
}

function roleTone(
  role: string | null | undefined,
): "success" | "warning" | "danger" | "muted" | "primary" {
  if (role === "admin") return "danger";
  if (role === "operator") return "warning";
  if (role === "viewer") return "muted";
  return "primary";
}

function ProfilePage() {
  const t = useT();
  const { project, userId, setUserId } = useAppState();
  const { data: me } = useMe(project);
  const { data: users = [] } = useUsers();
  const { data: matrix } = useRbacMatrix();
  const { data: projects = [] } = useProjects();
  const isAdmin = me?.global_role === "admin";
  const { data: auth } = useAuthProviders();
  const canImpersonate = auth?.required === false;

  const permissions = me?.permissions ?? [];
  const allPermissions = matrix?.permissions ?? [];

  return (
    <>
      <PageHeader
        title={t("profile.title")}
        subtitle={t("profile.subtitle")}
        meta={
          <div className="flex items-center gap-2">
            <Chip tone="primary">{project}</Chip>
            {me?.effective_role ? (
              <Chip tone={roleTone(me.effective_role)}>{me.effective_role}</Chip>
            ) : null}
          </div>
        }
      />

      <div className="mb-3 grid gap-3 lg:grid-cols-2">
        <Panel title={t("profile.identity")}>
          <KeyVal k={t("profile.displayName")} v={me?.display_name ?? "—"} />
          <KeyVal k={t("profile.username")} v={me?.username ?? userId} />
          <KeyVal k={t("profile.signedInVia")} v={me?.auth_provider ?? "local"} />
          <KeyVal k={t("profile.globalRole")} v={me?.global_role ?? "—"} />
          <KeyVal k={t("profile.effectiveRole")} v={me?.effective_role ?? "—"} />
          <p className="mt-2 text-[12px] text-muted-foreground">{t("profile.effectiveHint")}</p>

          {canImpersonate ? (
            <div className="mt-4 border-t border-border pt-3">
              <FieldLabel>{t("profile.actAs")}</FieldLabel>
              <FieldSelect
                value={userId || me?.id || ""}
                onChange={(e) => setUserId(e.target.value)}
              >
                {users.map((u) => (
                  <option key={u.id} value={u.id}>
                    {u.display_name} ({u.username} · {u.global_role})
                  </option>
                ))}
              </FieldSelect>
              <p className="mt-2 text-[12px] text-muted-foreground">{t("profile.actAsHint")}</p>
            </div>
          ) : null}

          <div className="mt-4 border-t border-border pt-3">
            <div className="mb-2 text-[11px] font-semibold uppercase tracking-[0.12em] text-muted-foreground">
              {t("profile.projectRoles")}
            </div>
            {me && Object.keys(me.project_roles).length > 0 ? (
              <div className="space-y-1">
                {Object.entries(me.project_roles).map(([p, role]) => (
                  <div key={p} className="flex items-center justify-between gap-2 text-[12px]">
                    <span className="mono">{p}</span>
                    <Chip tone={roleTone(role)}>{role}</Chip>
                  </div>
                ))}
              </div>
            ) : (
              <p className="text-[12px] text-muted-foreground">{t("profile.noProjectRoles")}</p>
            )}
          </div>
        </Panel>

        <Panel title={t("profile.permissions")}>
          <p className="mb-3 text-[12px] text-muted-foreground">{t("profile.permissionsHint")}</p>
          <div className="space-y-2">
            {(allPermissions.length ? allPermissions : permissions).map((perm) => {
              const allowed = permissions.includes(perm);
              const desc = matrix?.descriptions?.[perm];
              return (
                <div
                  key={perm}
                  className={cn(
                    "rounded-sm border px-2.5 py-2",
                    allowed ? "border-border bg-surface-2" : "border-border/60 opacity-50",
                  )}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="mono text-[12px]">{perm}</span>
                    <Chip tone={allowed ? "success" : "muted"}>
                      {allowed ? t("profile.allowed") : t("profile.denied")}
                    </Chip>
                  </div>
                  {desc ? <p className="mt-1 text-[11px] text-muted-foreground">{desc}</p> : null}
                </div>
              );
            })}
          </div>
        </Panel>
      </div>

      <Panel title={t("profile.rolesMatrix")} className="mb-3">
        <p className="mb-3 text-[12px] text-muted-foreground">{t("profile.rolesMatrixHint")}</p>
        <div className="overflow-x-auto">
          <table className="w-full min-w-[520px] text-[12.5px]">
            <thead>
              <tr className="border-b border-border text-[10.5px] uppercase tracking-[0.12em] text-muted-foreground">
                <th className="px-2 py-2 text-left font-medium">{t("profile.colRole")}</th>
                <th className="px-2 py-2 text-left font-medium">{t("profile.colDescription")}</th>
                <th className="px-2 py-2 text-left font-medium">{t("profile.colPermissions")}</th>
              </tr>
            </thead>
            <tbody>
              {(matrix?.roles ?? []).map((row) => (
                <tr key={row.role} className="border-b border-border/70">
                  <td className="px-2 py-2">
                    <Chip tone={roleTone(row.role)}>{row.role}</Chip>
                  </td>
                  <td className="px-2 py-2 text-muted-foreground">
                    {matrix?.descriptions?.[`role.${row.role}`] ?? "—"}
                  </td>
                  <td className="px-2 py-2">
                    <div className="flex flex-wrap gap-1">
                      {row.permissions.map((p) => (
                        <span
                          key={p}
                          className="mono rounded-sm bg-surface-2 px-1.5 py-0.5 text-[11px]"
                        >
                          {p}
                        </span>
                      ))}
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Panel>

      {isAdmin ? (
        <UserAdminPanel
          users={users}
          projects={projects.map((p) => p.id)}
          currentUserId={me?.id ?? ""}
        />
      ) : (
        <Panel title={t("profile.userAdmin")}>
          <p className="text-[12px] text-muted-foreground">{t("profile.adminOnly")}</p>
          <p className="mt-2 text-[12px] text-muted-foreground">
            <Link to="/settings" className="text-primary hover:underline">
              {t("profile.openSettings")}
            </Link>
          </p>
        </Panel>
      )}
    </>
  );
}

function UserAdminPanel({
  users,
  projects,
  currentUserId,
}: {
  users: ApiUser[];
  projects: string[];
  currentUserId: string;
}) {
  const t = useT();
  const createUser = useCreateUser();
  const updateUser = useUpdateUser();
  const deleteUser = useDeleteUser();

  const [selectedId, setSelectedId] = useState<string>("");
  const selected = useMemo(
    () => users.find((u) => u.id === selectedId) ?? null,
    [users, selectedId],
  );

  const [createForm, setCreateForm] = useState({
    username: "",
    display_name: "",
    global_role: "viewer",
    password: "",
    must_change_password: true,
  });
  const [editDisplayName, setEditDisplayName] = useState("");
  const [editGlobalRole, setEditGlobalRole] = useState("viewer");
  const [editPassword, setEditPassword] = useState("");
  const [editMustChange, setEditMustChange] = useState(true);
  const [editProjectRoles, setEditProjectRoles] = useState<Record<string, string>>({});
  const [projectToAdd, setProjectToAdd] = useState("");
  const [roleToAdd, setRoleToAdd] = useState("viewer");

  useEffect(() => {
    if (!selectedId && users[0]) setSelectedId(users[0].id);
  }, [users, selectedId]);

  useEffect(() => {
    if (!selected) return;
    setEditDisplayName(selected.display_name);
    setEditGlobalRole(selected.global_role);
    setEditProjectRoles({ ...selected.project_roles });
  }, [selected]);

  const availableProjects = projects.filter((p) => !(p in editProjectRoles));

  return (
    <div className="grid gap-3 lg:grid-cols-2">
      <Panel title={t("profile.users")}>
        <div className="space-y-1">
          {users.map((u) => (
            <button
              key={u.id}
              type="button"
              onClick={() => setSelectedId(u.id)}
              className={cn(
                "flex w-full items-center justify-between gap-2 rounded-sm border px-2.5 py-2 text-left",
                selectedId === u.id
                  ? "border-primary/50 bg-primary/5"
                  : "border-border hover:border-border-strong",
              )}
            >
              <div className="min-w-0">
                <div className="truncate text-[12.5px] font-medium">{u.display_name}</div>
                <div className="mono truncate text-[11px] text-muted-foreground">{u.username}</div>
              </div>
              <Chip tone={roleTone(u.global_role)}>{u.global_role}</Chip>
            </button>
          ))}
        </div>

        <form
          className="mt-4 border-t border-border pt-3"
          onSubmit={(e) => {
            e.preventDefault();
            createUser.mutate(
              {
                username: createForm.username.trim(),
                display_name: createForm.display_name.trim() || createForm.username.trim(),
                global_role: createForm.global_role,
                project_roles: {},
                password: createForm.password,
                must_change_password: createForm.must_change_password,
              },
              {
                onSuccess: (created) => {
                  setCreateForm({
                    username: "",
                    display_name: "",
                    global_role: "viewer",
                    password: "",
                    must_change_password: true,
                  });
                  setSelectedId(created.id);
                },
              },
            );
          }}
        >
          <div className="mb-2 text-[11px] font-semibold uppercase tracking-[0.12em] text-muted-foreground">
            {t("profile.createUser")}
          </div>
          <div className="grid gap-2">
            <div>
              <FieldLabel>{t("profile.username")}</FieldLabel>
              <FieldInput
                value={createForm.username}
                onChange={(e) => setCreateForm((s) => ({ ...s, username: e.target.value }))}
                required
                placeholder="alice"
              />
            </div>
            <div>
              <FieldLabel>{t("profile.displayName")}</FieldLabel>
              <FieldInput
                value={createForm.display_name}
                onChange={(e) => setCreateForm((s) => ({ ...s, display_name: e.target.value }))}
                placeholder="Alice"
              />
            </div>
            <div>
              <FieldLabel>{t("profile.globalRole")}</FieldLabel>
              <FieldSelect
                value={createForm.global_role}
                onChange={(e) => setCreateForm((s) => ({ ...s, global_role: e.target.value }))}
              >
                {ROLES.map((r) => (
                  <option key={r} value={r}>
                    {r}
                  </option>
                ))}
              </FieldSelect>
            </div>
            <div>
              <FieldLabel>{t("profile.password")}</FieldLabel>
              <FieldInput
                type="password"
                value={createForm.password}
                onChange={(e) => setCreateForm((s) => ({ ...s, password: e.target.value }))}
                required
                placeholder={t("profile.passwordHint")}
              />
            </div>
            <label className="flex items-center gap-2 text-[12px] text-muted-foreground">
              <input
                type="checkbox"
                checked={createForm.must_change_password}
                onChange={(e) =>
                  setCreateForm((s) => ({ ...s, must_change_password: e.target.checked }))
                }
              />
              {t("profile.requirePasswordChange")}
            </label>
          </div>
          <FormActions pending={createUser.isPending} submitLabel={t("profile.create")} />
          <MutationStatus
            isSuccess={createUser.isSuccess}
            isError={createUser.isError}
            errorMessage={formatApiError(createUser.error)}
          />
        </form>
      </Panel>

      <Panel title={t("profile.editUser")}>
        {!selected ? (
          <p className="text-[12px] text-muted-foreground">{t("profile.selectUser")}</p>
        ) : (
          <form
            onSubmit={(e) => {
              e.preventDefault();
              updateUser.mutate({
                userId: selected.id,
                body: {
                  display_name: editDisplayName.trim(),
                  global_role: editGlobalRole,
                  project_roles: editProjectRoles,
                  ...(editPassword.trim()
                    ? { password: editPassword.trim(), must_change_password: editMustChange }
                    : {}),
                },
              });
              setEditPassword("");
            }}
          >
            <KeyVal k={t("profile.username")} v={selected.username} />
            <div className="mt-3 grid gap-2">
              <div>
                <FieldLabel>{t("profile.displayName")}</FieldLabel>
                <FieldInput
                  value={editDisplayName}
                  onChange={(e) => setEditDisplayName(e.target.value)}
                  required
                />
              </div>
              <div>
                <FieldLabel>{t("profile.globalRole")}</FieldLabel>
                <FieldSelect
                  value={editGlobalRole}
                  onChange={(e) => setEditGlobalRole(e.target.value)}
                >
                  {ROLES.map((r) => (
                    <option key={r} value={r}>
                      {r}
                    </option>
                  ))}
                </FieldSelect>
              </div>
              <div>
                <FieldLabel>{t("profile.resetPassword")}</FieldLabel>
                <FieldInput
                  type="password"
                  value={editPassword}
                  onChange={(e) => setEditPassword(e.target.value)}
                  placeholder={t("profile.resetPasswordHint")}
                />
              </div>
              {editPassword ? (
                <label className="flex items-center gap-2 text-[12px] text-muted-foreground">
                  <input
                    type="checkbox"
                    checked={editMustChange}
                    onChange={(e) => setEditMustChange(e.target.checked)}
                  />
                  {t("profile.requirePasswordChange")}
                </label>
              ) : null}
            </div>

            <div className="mt-4 border-t border-border pt-3">
              <div className="mb-2 text-[11px] font-semibold uppercase tracking-[0.12em] text-muted-foreground">
                {t("profile.projectRoles")}
              </div>
              <p className="mb-2 text-[12px] text-muted-foreground">
                {t("profile.projectRolesHint")}
              </p>
              {Object.keys(editProjectRoles).length === 0 ? (
                <p className="mb-2 text-[12px] text-muted-foreground">
                  {t("profile.noProjectRoles")}
                </p>
              ) : (
                <div className="mb-2 space-y-1">
                  {Object.entries(editProjectRoles).map(([p, role]) => (
                    <div key={p} className="flex items-center gap-2">
                      <span className="mono min-w-0 flex-1 truncate text-[12px]">{p}</span>
                      <FieldSelect
                        className="w-28"
                        value={role}
                        onChange={(e) =>
                          setEditProjectRoles((prev) => ({ ...prev, [p]: e.target.value }))
                        }
                      >
                        {ROLES.filter((r) => r !== "admin").map((r) => (
                          <option key={r} value={r}>
                            {r}
                          </option>
                        ))}
                        <option value="admin">admin</option>
                      </FieldSelect>
                      <button
                        type="button"
                        className="h-8 rounded-sm border border-border px-2 text-[11px] hover:border-destructive/50 hover:text-destructive"
                        onClick={() =>
                          setEditProjectRoles((prev) => {
                            const next = { ...prev };
                            delete next[p];
                            return next;
                          })
                        }
                      >
                        {t("common.delete")}
                      </button>
                    </div>
                  ))}
                </div>
              )}

              <div className="flex flex-wrap items-end gap-2">
                <div className="min-w-[140px] flex-1">
                  <FieldLabel>{t("profile.project")}</FieldLabel>
                  <FieldSelect
                    value={projectToAdd}
                    onChange={(e) => setProjectToAdd(e.target.value)}
                    disabled={availableProjects.length === 0}
                  >
                    <option value="">{t("profile.selectProject")}</option>
                    {availableProjects.map((p) => (
                      <option key={p} value={p}>
                        {p}
                      </option>
                    ))}
                  </FieldSelect>
                </div>
                <div className="w-28">
                  <FieldLabel>{t("profile.role")}</FieldLabel>
                  <FieldSelect value={roleToAdd} onChange={(e) => setRoleToAdd(e.target.value)}>
                    {ROLES.map((r) => (
                      <option key={r} value={r}>
                        {r}
                      </option>
                    ))}
                  </FieldSelect>
                </div>
                <button
                  type="button"
                  className="h-8 rounded-sm border border-border px-3 text-[12px] hover:border-border-strong disabled:opacity-50"
                  disabled={!projectToAdd}
                  onClick={() => {
                    if (!projectToAdd) return;
                    setEditProjectRoles((prev) => ({ ...prev, [projectToAdd]: roleToAdd }));
                    setProjectToAdd("");
                    setRoleToAdd("viewer");
                  }}
                >
                  {t("common.add")}
                </button>
              </div>
            </div>

            <FormActions pending={updateUser.isPending} submitLabel={t("common.save")} />
            <MutationStatus
              isSuccess={updateUser.isSuccess}
              isError={updateUser.isError}
              errorMessage={formatApiError(updateUser.error)}
            />

            <div className="mt-4 border-t border-border pt-3">
              <button
                type="button"
                disabled={selected.id === currentUserId || deleteUser.isPending}
                className="h-7 rounded-sm border border-destructive/40 px-3 text-[12px] text-destructive hover:bg-destructive/10 disabled:opacity-50"
                onClick={() => {
                  if (!window.confirm(t("profile.deleteConfirm", { user: selected.username })))
                    return;
                  deleteUser.mutate(selected.id, {
                    onSuccess: () => setSelectedId(""),
                  });
                }}
              >
                {deleteUser.isPending ? t("common.saving") : t("profile.deleteUser")}
              </button>
              <MutationStatus
                isSuccess={deleteUser.isSuccess}
                isError={deleteUser.isError}
                errorMessage={formatApiError(deleteUser.error)}
              />
            </div>
          </form>
        )}
      </Panel>
    </div>
  );
}
