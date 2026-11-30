import { createFileRoute, Link } from "@tanstack/react-router";
import { useEffect, useState } from "react";
import { Chip, KeyVal, PageHeader, Panel } from "@/components/primitives";
import { useAppState } from "@/lib/app-state";
import {
  useClearRepositoryToken,
  useConnectRepository,
  useMe,
  useReindex,
  useRepository,
  useRepositoryAutoSync,
  useRepositoryConnection,
  useRepositorySetup,
  useSaveRepositoryToken,
  useSetRepositoryAutoSync,
  useRunDefaults,
  useSetRunDefaults,
  useAuthConfig,
  useSaveAuthConfig,
  useSshConfig,
  useSaveSshConfig,
  useClearSshConfig,
  useVaultConfig,
  useSaveVaultConfig,
  useClearVaultConfig,
} from "@/lib/api/hooks";
import { FieldInput, FieldLabel, FieldSelect } from "@/components/crud-form";
import { ApiError } from "@/lib/api/client";
import { useI18n, useT } from "@/lib/i18n";
import type { Locale, MessageKey } from "@/lib/i18n";
import { useTheme, type Theme } from "@/lib/theme";

const SETUP_LABEL: Record<string, MessageKey> = {
  git: "settings.check.git",
  ansible_galaxy: "settings.check.galaxy",
  ansible_playbook: "settings.check.playbook",
  repo: "settings.check.repo",
  layout: "settings.check.layout",
  requirements: "settings.check.requirements",
  token: "settings.check.token",
  dirty: "settings.check.dirty",
  ssh: "settings.check.ssh",
  vault: "settings.check.vault",
};

const SETUP_WHY: Record<string, MessageKey> = {
  git: "settings.checkWhy.git",
  ansible_galaxy: "settings.checkWhy.galaxy",
  ansible_playbook: "settings.checkWhy.playbook",
  repo: "settings.checkWhy.repo",
  layout: "settings.checkWhy.layout",
  requirements: "settings.checkWhy.requirements",
  token: "settings.checkWhy.token",
  dirty: "settings.checkWhy.dirty",
  ssh: "settings.checkWhy.ssh",
  vault: "settings.checkWhy.vault",
};

export const Route = createFileRoute("/settings")({
  head: () => ({
    meta: [{ title: "Settings — Ansible Lens" }],
  }),
  component: SettingsPage,
});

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

function SettingsPage() {
  const { userId } = useAppState();
  const { data: repo } = useRepository();
  const { data: me } = useMe();
  const { data: connection } = useRepositoryConnection();
  const { data: setup } = useRepositorySetup();
  const { data: autoSync } = useRepositoryAutoSync();
  const reindex = useReindex();
  const connectRepo = useConnectRepository();
  const clearToken = useClearRepositoryToken();
  const saveToken = useSaveRepositoryToken();
  const setAutoSync = useSetRepositoryAutoSync();
  const { data: runDefaults } = useRunDefaults();
  const setRunDefaults = useSetRunDefaults();
  const t = useT();
  const { locale, setLocale } = useI18n();
  const { theme, setTheme } = useTheme();
  const [repoUrl, setRepoUrl] = useState("");
  const [repoBranch, setRepoBranch] = useState("");
  const [repoToken, setRepoToken] = useState("");
  const [repoName, setRepoName] = useState("ansible-infra");
  const [autoSyncEnabled, setAutoSyncEnabled] = useState(false);
  const [autoSyncInterval, setAutoSyncInterval] = useState(15);
  const [replaceToken, setReplaceToken] = useState(false);

  const tokenSaved = Boolean(connection?.using_token) && !replaceToken;
  const canConnect = Boolean(repoUrl.trim()) && !connectRepo.isPending;

  useEffect(() => {
    if (!autoSync) return;
    setAutoSyncEnabled(autoSync.enabled);
    setAutoSyncInterval(autoSync.interval_minutes);
  }, [autoSync]);

  useEffect(() => {
    if (!connection?.configured) return;
    if (connection.repo_url) setRepoUrl(connection.repo_url);
    if (connection.branch) setRepoBranch(connection.branch);
    if (connection.name) setRepoName(connection.name);
    if (connection.using_token) {
      setReplaceToken(false);
      setRepoToken("");
    }
  }, [connection]);

  useEffect(() => {
    if (connectRepo.isSuccess) {
      setRepoToken("");
      setReplaceToken(false);
    }
  }, [connectRepo.isSuccess]);

  return (
    <>
      <PageHeader title={t("settings.title")} subtitle={t("settings.subtitle")} />

      <Panel title={t("settings.appearance")} className="mb-3">
        <div className="flex flex-wrap items-center gap-x-6 gap-y-2">
          <div className="flex items-center gap-2">
            <span className="text-[12px] text-muted-foreground">{t("common.theme")}</span>
            <select
              className="mono h-7 rounded-sm border border-border bg-background px-2 text-[12px]"
              value={theme}
              onChange={(e) => setTheme(e.target.value as Theme)}
            >
              <option value="dark">{t("common.themeDark")}</option>
              <option value="light">{t("common.themeLight")}</option>
            </select>
          </div>
          <div className="flex items-center gap-2">
            <span className="text-[12px] text-muted-foreground">{t("common.language")}</span>
            <select
              className="mono h-7 rounded-sm border border-border bg-background px-2 text-[12px]"
              value={locale}
              onChange={(e) => setLocale(e.target.value as Locale)}
            >
              <option value="en">{t("common.english")}</option>
              <option value="ru">{t("common.russian")}</option>
            </select>
          </div>
        </div>
        <p className="mt-2 text-[12px] text-muted-foreground">{t("settings.appearanceHint")}</p>
      </Panel>

      <Panel title={t("settings.identity")}>
        <KeyVal k={t("settings.currentUser")} v={me?.display_name ?? userId} />
        <KeyVal k={t("settings.globalRole")} v={me?.global_role ?? "—"} />
        <p className="mt-2 text-[12px] text-muted-foreground">{t("settings.rbacHint")}</p>
        <div className="mt-3">
          <Link to="/profile" className="text-[12px] text-primary hover:underline">
            {t("settings.openProfile")}
          </Link>
        </div>
      </Panel>

      <Panel title={t("settings.checkDiffTitle")} className="mt-3">
        <p className="mb-2 text-[12px] text-muted-foreground">{t("settings.checkDiffHint")}</p>
        <label className="flex items-center gap-2 text-[12px]">
          <input
            type="checkbox"
            checked={runDefaults?.check_diff !== false}
            disabled={setRunDefaults.isPending || !runDefaults}
            onChange={(e) => setRunDefaults.mutate({ check_diff: e.target.checked })}
          />
          {t("settings.checkDiffEnable")}
        </label>
      </Panel>

      {me?.global_role === "admin" ? <AuthProvidersPanel /> : null}
      <SshHostsPanel canEdit={me?.global_role === "admin" || me?.global_role === "operator"} />
      <VaultPanel canEdit={me?.global_role === "admin" || me?.global_role === "operator"} />
      <Panel title={t("settings.repository")} className="mt-3">
        <KeyVal k={t("settings.repoNameLabel")} v={repo?.name} />
        <KeyVal k={t("settings.repoPathLabel")} v={repo?.path} />
        <KeyVal k={t("settings.repoDataSourceLabel")} v={repo?.data_source ?? "—"} />
        <KeyVal k={t("settings.repoBranchLabel")} v={repo?.branch ?? "—"} />
        <KeyVal k={t("settings.repoCommitLabel")} v={repo?.commit ?? "—"} />
        <KeyVal k={t("settings.repoRemoteLabel")} v={repo?.remote_url ?? "—"} />
        <KeyVal
          k={t("settings.lastSyncAt")}
          v={autoSync?.last_sync_at ? new Date(autoSync.last_sync_at).toLocaleString() : "—"}
        />
        <KeyVal
          k={t("settings.lastSyncStatus")}
          v={
            autoSync?.last_sync_status ? (
              <Chip
                tone={
                  autoSync.last_sync_status === "failed"
                    ? "danger"
                    : autoSync.last_sync_status === "ok" || autoSync.last_sync_status === "synced"
                      ? "success"
                      : "warning"
                }
              >
                {autoSync.last_sync_status}
              </Chip>
            ) : (
              "—"
            )
          }
        />
        <KeyVal
          k={t("settings.lastSyncError")}
          v={
            autoSync?.last_sync_error ? (
              <span className="text-red-400">{autoSync.last_sync_error}</span>
            ) : (
              "—"
            )
          }
        />
        <KeyVal k={t("settings.lastGitSync")} v={autoSync?.last_git_sync_status ?? "—"} />
        <KeyVal k={t("settings.lastRoleSync")} v={autoSync?.last_role_sync_status ?? "—"} />
        <div className="mt-3">
          <button
            className="h-7 rounded-sm border border-border px-2 text-[12px] hover:border-border-strong"
            disabled={reindex.isPending}
            onClick={() => reindex.mutate()}
          >
            {reindex.isPending ? t("settings.reindexing") : t("settings.reindex")}
          </button>
          {reindex.isSuccess ? (
            <Chip tone="success" className="ml-2">
              {t("settings.indexed")}
            </Chip>
          ) : null}
          {reindex.isError ? (
            <Chip tone="danger" className="ml-2">
              {t("common.failed")}
            </Chip>
          ) : null}
        </div>
        <div className="mt-4 border-t border-border pt-3">
          <div className="grid gap-2 md:grid-cols-2">
            <input
              className="mono h-8 rounded-sm border border-border bg-background px-2 text-[12px]"
              placeholder={t("settings.repoUrl")}
              value={repoUrl}
              onChange={(e) => setRepoUrl(e.target.value)}
            />
            <input
              className="mono h-8 rounded-sm border border-border bg-background px-2 text-[12px]"
              placeholder={t("settings.repoBranchAuto")}
              value={repoBranch}
              onChange={(e) => setRepoBranch(e.target.value)}
            />
            <input
              className="mono h-8 rounded-sm border border-border bg-background px-2 text-[12px]"
              placeholder={t("settings.repoName")}
              value={repoName}
              onChange={(e) => setRepoName(e.target.value)}
            />
            {tokenSaved ? (
              <div className="flex h-8 items-center gap-2 rounded-sm border border-border bg-surface px-2">
                <span className="mono flex-1 truncate text-[12px] text-muted-foreground">
                  {t("settings.tokenSavedMasked")}
                </span>
                <Chip tone="success">{t("settings.tokenSaved")}</Chip>
                <button
                  type="button"
                  className="h-6 shrink-0 rounded-sm border border-border px-2 text-[11px] hover:border-border-strong disabled:opacity-60"
                  disabled={clearToken.isPending}
                  onClick={() => {
                    clearToken.mutate(undefined, {
                      onSuccess: () => {
                        setReplaceToken(true);
                        setRepoToken("");
                      },
                    });
                  }}
                >
                  {clearToken.isPending ? t("settings.removingToken") : t("settings.removeToken")}
                </button>
              </div>
            ) : (
              <div className="flex h-8 items-center gap-2">
                <input
                  className="mono h-8 min-w-0 flex-1 rounded-sm border border-border bg-background px-2 text-[12px]"
                  placeholder={t("settings.repoToken")}
                  type="password"
                  autoComplete="off"
                  value={repoToken}
                  onChange={(e) => setRepoToken(e.target.value)}
                />
                <button
                  type="button"
                  className="h-8 shrink-0 rounded-sm border border-border px-2 text-[12px] hover:border-border-strong disabled:opacity-60"
                  disabled={saveToken.isPending || !repoToken.trim() || !connection?.configured}
                  onClick={() => {
                    saveToken.mutate(repoToken.trim(), {
                      onSuccess: () => {
                        setRepoToken("");
                        setReplaceToken(false);
                      },
                    });
                  }}
                >
                  {saveToken.isPending ? t("settings.savingToken") : t("settings.saveToken")}
                </button>
              </div>
            )}
          </div>
          {!tokenSaved ? (
            <p className="mt-1 text-[11px] text-muted-foreground">
              {t("settings.tokenRequiredHint")}
            </p>
          ) : (
            <p className="mt-1 text-[11px] text-muted-foreground">{t("settings.tokenSavedHint")}</p>
          )}
          {saveToken.isSuccess && tokenSaved ? (
            <p className="mt-1 text-[12px] text-emerald-400">{t("settings.tokenSaveSuccess")}</p>
          ) : null}
          <div className="mt-3 flex items-center gap-2">
            <button
              className="h-7 rounded-sm border border-border px-2 text-[12px] hover:border-border-strong disabled:opacity-60"
              disabled={!canConnect}
              onClick={() => {
                const payload: { repo_url: string; branch: string; token?: string; name?: string } =
                  {
                    repo_url: repoUrl.trim(),
                    branch: repoBranch.trim(),
                    name: repoName.trim() || "ansible-infra",
                  };
                if (!tokenSaved) {
                  payload.token = repoToken.trim();
                }
                connectRepo.mutate(payload);
              }}
            >
              {connectRepo.isPending ? t("settings.connectingRepo") : t("settings.connectRepo")}
            </button>
            {connection?.configured ? (
              <Chip tone="success">{t("settings.repoConfigured")}</Chip>
            ) : null}
            {autoSync?.sync_in_progress ? (
              <Chip tone="warning">{t("settings.syncInProgress")}</Chip>
            ) : null}
          </div>
          <div className="mt-3 border-t border-border pt-3">
            <div className="mb-2 text-[12px] text-muted-foreground">{t("settings.autoSync")}</div>
            <div className="flex flex-wrap items-center gap-2">
              <label className="flex items-center gap-2 text-[12px] text-muted-foreground">
                <input
                  type="checkbox"
                  checked={autoSyncEnabled}
                  onChange={(e) => {
                    setAutoSyncEnabled(e.target.checked);
                  }}
                />
                {t("settings.autoSyncEnable")}
              </label>
              <input
                type="number"
                min={1}
                className="mono h-8 w-28 rounded-sm border border-border bg-background px-2 text-[12px]"
                value={autoSyncInterval}
                onChange={(e) => setAutoSyncInterval(Number(e.target.value || 15))}
              />
              <span className="text-[12px] text-muted-foreground">
                {t("settings.autoSyncInterval")}
              </span>
              <button
                className="h-7 rounded-sm border border-border px-2 text-[12px] hover:border-border-strong disabled:opacity-60"
                disabled={setAutoSync.isPending}
                onClick={() =>
                  setAutoSync.mutate({
                    enabled: autoSyncEnabled,
                    interval_minutes: Math.max(1, autoSyncInterval),
                  })
                }
              >
                {setAutoSync.isPending ? t("settings.savingAutoSync") : t("settings.saveAutoSync")}
              </button>
            </div>
          </div>
          {connectRepo.error || setAutoSync.error || clearToken.error || saveToken.error ? (
            <p className="mt-2 text-[12px] text-red-400">
              {formatApiError(
                connectRepo.error ?? setAutoSync.error ?? clearToken.error ?? saveToken.error,
              )}
            </p>
          ) : null}
          {connectRepo.isSuccess ? (
            <div className="mt-2 space-y-1">
              <p className="text-[12px] text-emerald-400">
                {t("settings.connectSuccess", {
                  branch: connectRepo.data.branch,
                  path: connectRepo.data.path,
                })}
              </p>
              {connectRepo.data.projects?.length ? (
                <p className="text-[12px] text-muted-foreground">
                  {t("settings.discoveredProjects", {
                    count: String(connectRepo.data.projects.length),
                    names: connectRepo.data.projects.map((p) => p.label || p.id).join(", "),
                  })}
                </p>
              ) : null}
            </div>
          ) : null}
          {setup?.checks?.length ? (
            <div className="mt-3 border-t border-border pt-3">
              <div className="mb-1 flex items-center gap-2">
                <span className="text-[12px] font-medium">{t("settings.setupHealth")}</span>
                <Chip
                  tone={
                    setup.status === "ok"
                      ? "success"
                      : setup.status === "fail"
                        ? "danger"
                        : "warning"
                  }
                >
                  {setup.status === "ok"
                    ? t("settings.setupReady")
                    : setup.status === "fail"
                      ? t("settings.setupBroken")
                      : t("settings.setupPartial")}
                </Chip>
              </div>
              <p className="mb-3 text-[11px] text-muted-foreground">
                {t("settings.setupHealthHint")}
              </p>
              <div className="divide-y divide-border rounded-sm border border-border">
                {setup.checks.map((check) => (
                  <div
                    key={check.id}
                    className="grid gap-0.5 px-3 py-2 sm:grid-cols-[140px_72px_1fr] sm:items-baseline sm:gap-3"
                  >
                    <div className="text-[12px]">
                      {t(SETUP_LABEL[check.id] ?? "settings.check.unknown")}
                    </div>
                    <div
                      className={
                        check.status === "ok"
                          ? "text-[11px] text-emerald-400"
                          : check.status === "fail"
                            ? "text-[11px] text-red-400"
                            : "text-[11px] text-amber-400"
                      }
                    >
                      {check.status === "ok"
                        ? t("settings.checkOk")
                        : check.status === "fail"
                          ? t("settings.checkFail")
                          : t("settings.checkWarn")}
                    </div>
                    <div className="min-w-0 text-[11px] text-muted-foreground">
                      {t(SETUP_WHY[check.id] ?? "settings.checkWhy.unknown")}
                      {check.detail ? (
                        <span className="mt-0.5 block font-mono text-[10px] opacity-80">
                          {check.detail}
                        </span>
                      ) : null}
                    </div>
                  </div>
                ))}
              </div>
            </div>
          ) : null}
        </div>
      </Panel>
      <Panel title={t("settings.api")} className="mt-3">
        <p className="text-[12px] text-muted-foreground">{t("settings.apiHint")}</p>
      </Panel>
    </>
  );
}

function SshHostsPanel({ canEdit }: { canEdit: boolean }) {
  const t = useT();
  const { data } = useSshConfig();
  const save = useSaveSshConfig();
  const clear = useClearSshConfig();
  const [user, setUser] = useState("ubuntu");
  const [keyText, setKeyText] = useState("");

  useEffect(() => {
    if (data?.remote_user) setUser(data.remote_user);
  }, [data?.remote_user]);

  useEffect(() => {
    if (save.isSuccess) setKeyText("");
  }, [save.isSuccess]);

  const statusLabel =
    data?.source === "mounted"
      ? t("settings.sshMounted")
      : data?.source === "stored"
        ? t("settings.sshStored")
        : t("settings.sshMissing");

  return (
    <Panel title={t("settings.sshTitle")} className="mt-3">
      <p className="mb-3 text-[12px] text-muted-foreground">{t("settings.sshHint")}</p>
      <div className="mb-3 flex flex-wrap items-center gap-2">
        <Chip tone={data?.configured ? "success" : "warning"}>{statusLabel}</Chip>
        {data?.remote_user ? <Chip tone="muted">{data.remote_user}</Chip> : null}
      </div>
      <div className="grid gap-2 md:grid-cols-2">
        <div>
          <FieldLabel>{t("settings.sshUser")}</FieldLabel>
          <FieldInput
            value={user}
            onChange={(e) => setUser(e.target.value)}
            placeholder="ubuntu"
            disabled={!canEdit}
          />
        </div>
        <div className="md:col-span-2">
          <FieldLabel>{t("settings.sshKey")}</FieldLabel>
          <textarea
            className="mono min-h-[88px] w-full rounded-sm border border-border bg-background px-2 py-1.5 text-[11px] outline-none focus:border-primary/60"
            placeholder={
              data?.configured ? t("settings.tokenSavedMasked") : t("settings.sshKeyPlaceholder")
            }
            value={keyText}
            onChange={(e) => setKeyText(e.target.value)}
            autoComplete="off"
            spellCheck={false}
            disabled={!canEdit}
          />
        </div>
      </div>
      {canEdit ? (
        <div className="mt-3 flex flex-wrap items-center gap-2">
          <button
            type="button"
            className="h-7 rounded-sm border border-border px-2 text-[12px] hover:border-border-strong disabled:opacity-60"
            disabled={save.isPending || (!keyText.trim() && !data?.configured && !user.trim())}
            onClick={() => {
              const body: { private_key?: string; remote_user?: string } = {
                remote_user: user.trim() || "ubuntu",
              };
              if (keyText.trim()) body.private_key = keyText;
              save.mutate(body);
            }}
          >
            {save.isPending ? t("settings.sshSaving") : t("settings.sshSave")}
          </button>
          {data?.source === "stored" ? (
            <button
              type="button"
              className="h-7 rounded-sm border border-border px-2 text-[12px] hover:border-border-strong disabled:opacity-60"
              disabled={clear.isPending}
              onClick={() => clear.mutate()}
            >
              {clear.isPending ? t("settings.sshRemoving") : t("settings.sshRemove")}
            </button>
          ) : null}
        </div>
      ) : null}
      {save.isSuccess ? (
        <p className="mt-2 text-[12px] text-emerald-400">{t("settings.sshSaved")}</p>
      ) : null}
      {save.isError || clear.isError ? (
        <p className="mt-2 text-[12px] text-red-400">{formatApiError(save.error ?? clear.error)}</p>
      ) : null}
    </Panel>
  );
}

function VaultPanel({ canEdit }: { canEdit: boolean }) {
  const t = useT();
  const { data } = useVaultConfig();
  const save = useSaveVaultConfig();
  const clear = useClearVaultConfig();
  const [password, setPassword] = useState("");

  useEffect(() => {
    if (save.isSuccess) setPassword("");
  }, [save.isSuccess]);

  const statusLabel =
    data?.source === "mounted"
      ? t("settings.vaultMounted")
      : data?.source === "stored"
        ? t("settings.vaultStored")
        : data?.source === "env"
          ? t("settings.vaultEnv")
          : t("settings.vaultMissing");

  return (
    <Panel title={t("settings.vaultTitle")} className="mt-3">
      <p className="mb-3 text-[12px] text-muted-foreground">{t("settings.vaultHint")}</p>
      <div className="mb-3 flex flex-wrap items-center gap-2">
        <Chip tone={data?.configured ? "success" : "warning"}>{statusLabel}</Chip>
        {data?.can_decrypt ? <Chip tone="muted">{t("settings.vaultDecryptEnabled")}</Chip> : null}
      </div>
      <div>
        <FieldLabel>{t("settings.vaultPassword")}</FieldLabel>
        <FieldInput
          type="password"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          placeholder={
            data?.configured
              ? t("settings.tokenSavedMasked")
              : t("settings.vaultPasswordPlaceholder")
          }
          autoComplete="off"
          disabled={!canEdit}
        />
      </div>
      {canEdit ? (
        <div className="mt-3 flex flex-wrap items-center gap-2">
          <button
            type="button"
            className="h-7 rounded-sm border border-border px-2 text-[12px] hover:border-border-strong disabled:opacity-60"
            disabled={save.isPending || !password.trim()}
            onClick={() => save.mutate({ password: password.trim() })}
          >
            {save.isPending ? t("settings.vaultSaving") : t("settings.vaultSave")}
          </button>
          {data?.source === "stored" ? (
            <button
              type="button"
              className="h-7 rounded-sm border border-border px-2 text-[12px] hover:border-border-strong disabled:opacity-60"
              disabled={clear.isPending}
              onClick={() => clear.mutate()}
            >
              {clear.isPending ? t("settings.vaultRemoving") : t("settings.vaultRemove")}
            </button>
          ) : null}
        </div>
      ) : null}
      {save.isSuccess ? (
        <p className="mt-2 text-[12px] text-emerald-400">{t("settings.vaultSaved")}</p>
      ) : null}
      {save.isError || clear.isError ? (
        <p className="mt-2 text-[12px] text-red-400">{formatApiError(save.error ?? clear.error)}</p>
      ) : null}
    </Panel>
  );
}

const PROVIDER_ORDER = ["gitlab", "github", "google", "oidc"] as const;

function emptyProvider() {
  return { enabled: false, client_id: "", client_secret: "", base_url: "", issuer: "", label: "" };
}

function AuthProvidersPanel() {
  const t = useT();
  const { data } = useAuthConfig();
  const save = useSaveAuthConfig();
  const [publicUrl, setPublicUrl] = useState("");
  const [defaultRole, setDefaultRole] = useState("viewer");
  const [allowRegistration, setAllowRegistration] = useState(true);
  const [providers, setProviders] = useState<Record<string, ReturnType<typeof emptyProvider>>>({
    gitlab: emptyProvider(),
    github: emptyProvider(),
    google: emptyProvider(),
    oidc: emptyProvider(),
  });

  useEffect(() => {
    if (!data) return;
    setPublicUrl(data.public_url);
    setDefaultRole(data.default_role);
    setAllowRegistration(data.allow_registration !== false);
    setProviders((prev) => {
      const next = { ...prev };
      for (const id of PROVIDER_ORDER) {
        const row = data.providers[id];
        if (!row) continue;
        next[id] = {
          enabled: row.enabled,
          client_id: row.client_id,
          client_secret: "",
          base_url: row.base_url,
          issuer: row.issuer,
          label: row.display_label === row.label ? "" : row.display_label,
        };
      }
      return next;
    });
  }, [data]);

  const patch = (id: string, field: string, value: string | boolean) => {
    setProviders((prev) => ({
      ...prev,
      [id]: { ...(prev[id] ?? emptyProvider()), [field]: value },
    }));
  };

  const callbackBase = publicUrl || (typeof window !== "undefined" ? window.location.origin : "");

  useEffect(() => {
    if (!data || publicUrl.trim()) return;
    if (typeof window !== "undefined") {
      setPublicUrl(window.location.origin);
    }
  }, [data, publicUrl]);

  return (
    <Panel title={t("settings.signIn")} className="mt-3">
      <p className="mb-3 text-[12px] text-muted-foreground">
        {t("settings.signInHint", { url: callbackBase || "https://lens.example" })}
      </p>
      <div className="grid gap-2 md:grid-cols-2">
        <div>
          <FieldLabel>{t("settings.publicUrl")}</FieldLabel>
          <FieldInput
            value={publicUrl}
            onChange={(e) => setPublicUrl(e.target.value)}
            placeholder="http://localhost:4242"
          />
        </div>
        <div>
          <FieldLabel>{t("settings.defaultRole")}</FieldLabel>
          <FieldSelect value={defaultRole} onChange={(e) => setDefaultRole(e.target.value)}>
            <option value="viewer">viewer</option>
            <option value="operator">operator</option>
            <option value="admin">admin</option>
          </FieldSelect>
        </div>
      </div>
      <label className="mt-3 flex items-center gap-2 text-[12px] text-muted-foreground">
        <input
          type="checkbox"
          checked={allowRegistration}
          onChange={(e) => setAllowRegistration(e.target.checked)}
        />
        {t("settings.allowRegistration")}
      </label>
      <div className="mt-3 space-y-3">
        {PROVIDER_ORDER.map((id) => {
          const row = providers[id] ?? emptyProvider();
          const meta = data?.providers[id];
          return (
            <div key={id} className="rounded-sm border border-border p-3">
              <div className="mb-2 flex items-center gap-2">
                <span className="text-[12px] font-medium">{meta?.label ?? id}</span>
                <label className="ml-auto flex items-center gap-1.5 text-[11px] text-muted-foreground">
                  <input
                    type="checkbox"
                    checked={row.enabled}
                    onChange={(e) => patch(id, "enabled", e.target.checked)}
                  />
                  {t("settings.oauthEnabled")}
                </label>
              </div>
              <div className="grid gap-2 md:grid-cols-2">
                <FieldInput
                  value={row.client_id}
                  onChange={(e) => patch(id, "client_id", e.target.value)}
                  placeholder={t("settings.oauthClientId")}
                />
                <FieldInput
                  type="password"
                  value={row.client_secret}
                  onChange={(e) => patch(id, "client_secret", e.target.value)}
                  placeholder={
                    meta?.has_secret
                      ? t("settings.oauthSecretKeep")
                      : t("settings.oauthClientSecret")
                  }
                />
                {id === "gitlab" ? (
                  <FieldInput
                    value={row.base_url}
                    onChange={(e) => patch(id, "base_url", e.target.value)}
                    placeholder={t("settings.oauthBaseUrl")}
                    className="md:col-span-2"
                  />
                ) : null}
                {id === "oidc" ? (
                  <>
                    <FieldInput
                      value={row.issuer}
                      onChange={(e) => patch(id, "issuer", e.target.value)}
                      placeholder={t("settings.oauthIssuer")}
                    />
                    <FieldInput
                      value={row.label}
                      onChange={(e) => patch(id, "label", e.target.value)}
                      placeholder={t("settings.oauthLabel")}
                    />
                  </>
                ) : null}
              </div>
            </div>
          );
        })}
      </div>
      <button
        type="button"
        className="mt-3 h-7 rounded-sm bg-primary px-3 text-[12px] text-primary-foreground disabled:opacity-60"
        disabled={save.isPending}
        onClick={() =>
          save.mutate({
            public_url: publicUrl,
            default_role: defaultRole,
            allow_registration: allowRegistration,
            providers,
          })
        }
      >
        {save.isPending ? t("common.saving") : t("common.save")}
      </button>
      {save.isSuccess ? (
        <span className="ml-2 text-[11px] text-success">{t("common.saved")}</span>
      ) : null}
      {save.isError ? (
        <span className="ml-2 text-[11px] text-destructive">{t("common.failed")}</span>
      ) : null}
    </Panel>
  );
}
