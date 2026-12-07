import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { apiDelete, apiGet, apiPatch, apiPost, apiPut, ApiError, clearActAs } from "./client";
import { useAppState } from "@/lib/app-state";
import type {
  AnsibleRole,
  Collection,
  Group,
  Host,
  Inventory,
  Playbook,
  PreviewRunRequest,
  ProjectDetail,
  ProjectSummary,
  RepositoryState,
  RunDefaults,
  RoleImpact,
  RoleVersionProposal,
  RoleVersions,
  RunDetail,
  RunSummary,
  ActivityEvent,
  ApiUser,
  RbacMatrix,
  RepoAutoSyncConfig,
  RepositoryConnection,
  RepoFs,
  RepoHealth,
  RepoReadme,
  AuthConfig,
  AuthProviders,
  EnvironmentCatalog,
  SshConfig,
  VaultConfig,
  UserUpdatePayload,
  UserWritePayload,
  VariableSummary,
  VariableTrace,
} from "@/lib/types";

export type WriteResult = { status: string; result: Record<string, unknown> };

function apiPathWithEnvironment(path: string, environment?: string) {
  if (!environment) return path;
  const sep = path.includes("?") ? "&" : "?";
  return `${path}${sep}environment=${encodeURIComponent(environment)}`;
}

function useScopedEnvironment() {
  const { environment } = useAppState();
  const { data } = useEnvironments();
  return data?.filters_hosts ? environment : undefined;
}

export function useEnvironments() {
  return useQuery({
    queryKey: queryKeys.environments,
    queryFn: () => apiGet<EnvironmentCatalog>("/api/environments"),
    staleTime: 60_000,
  });
}

export const queryKeys = {
  repository: ["repository"] as const,
  projects: ["projects"] as const,
  project: (id: string) => ["projects", id] as const,
  inventory: (project: string, environment?: string) =>
    ["projects", project, "inventory", environment ?? "all"] as const,
  hosts: (project: string, environment?: string) =>
    ["projects", project, "hosts", environment ?? "all"] as const,
  host: (project: string, host: string) => ["projects", project, "hosts", host] as const,
  groups: (project: string, environment?: string) =>
    ["projects", project, "groups", environment ?? "all"] as const,
  playbooks: (project?: string) =>
    project ? (["projects", project, "playbooks"] as const) : (["playbooks"] as const),
  roles: ["roles"] as const,
  role: (id: string) => ["roles", id] as const,
  projectRoles: (project: string) => ["projects", project, "roles"] as const,
  collections: ["collections"] as const,
  variables: (project: string, environment?: string) =>
    ["projects", project, "variables", environment ?? "all"] as const,
  environments: ["environments"] as const,
  variableTrace: (project: string, host: string, name: string) =>
    ["projects", project, "hosts", host, "variables", name, "trace"] as const,
  runs: (project?: string) => (project ? (["runs", project] as const) : (["runs"] as const)),
  run: (id: string) => ["runs", "detail", id] as const,
  roleVersions: (id: string) => ["roles", id, "versions"] as const,
  roleImpact: (id: string) => ["roles", id, "impact"] as const,
  activity: (project?: string) =>
    project ? (["activity", project] as const) : (["activity"] as const),
  me: ["me"] as const,
  meProject: (project?: string) => (project ? (["me", project] as const) : (["me"] as const)),
  users: ["users"] as const,
  rbac: ["rbac"] as const,
  authProviders: ["auth", "providers"] as const,
  authConfig: ["auth", "config"] as const,
  repositoryConnection: ["repository", "connection"] as const,
  repositoryAutoSync: ["repository", "auto-sync"] as const,
  repositorySetup: ["repository", "setup"] as const,
  repositoryFs: (path: string) => ["repository", "fs", path] as const,
  repositoryReadme: (dir: string) => ["repository", "readme", dir] as const,
  roleReadme: (id: string) => ["roles", id, "readme"] as const,
  ssh: ["ssh"] as const,
  vault: ["vault"] as const,
  runDefaults: ["settings", "run-defaults"] as const,
};

export function useRepository() {
  return useQuery({
    queryKey: queryKeys.repository,
    queryFn: () => apiGet<RepositoryState>("/api/repository"),
  });
}

export function useRepositoryConnection() {
  return useQuery({
    queryKey: queryKeys.repositoryConnection,
    queryFn: () => apiGet<RepositoryConnection>("/api/repository/connection"),
  });
}

export function useRepositorySetup() {
  return useQuery({
    queryKey: queryKeys.repositorySetup,
    queryFn: () => apiGet<RepoHealth>("/api/repository/setup"),
  });
}

export function useRepositoryFs(path: string) {
  return useQuery({
    queryKey: queryKeys.repositoryFs(path),
    queryFn: () => apiGet<RepoFs>(`/api/repository/fs?path=${encodeURIComponent(path)}`),
  });
}

export function useRepositoryReadme(dir = "") {
  return useQuery({
    queryKey: queryKeys.repositoryReadme(dir),
    queryFn: () => apiGet<RepoReadme>(`/api/repository/readme?dir=${encodeURIComponent(dir)}`),
  });
}

export function useRoleReadme(role: string) {
  return useQuery({
    queryKey: queryKeys.roleReadme(role),
    queryFn: () => apiGet<RepoReadme>(`/api/roles/${encodeURIComponent(role)}/readme`),
    enabled: Boolean(role),
  });
}

export function useProjects() {
  return useQuery({
    queryKey: queryKeys.projects,
    queryFn: () => apiGet<ProjectSummary[]>("/api/projects"),
  });
}

export function useProject(project: string) {
  return useQuery({
    queryKey: queryKeys.project(project),
    queryFn: () => apiGet<ProjectDetail>(`/api/projects/${encodeURIComponent(project)}`),
    enabled: Boolean(project),
  });
}

export function useUpdateProject() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({
      project,
      body,
    }: {
      project: string;
      body: { label?: string; description?: string };
    }) => apiPatch<ProjectDetail>(`/api/projects/${encodeURIComponent(project)}`, body),
    onSuccess: (_data, vars) => {
      void qc.invalidateQueries({ queryKey: queryKeys.projects });
      void qc.invalidateQueries({ queryKey: queryKeys.project(vars.project) });
      void qc.invalidateQueries({ queryKey: queryKeys.activity() });
    },
  });
}

export function useInventory(project: string) {
  const scopedEnvironment = useScopedEnvironment();
  return useQuery({
    queryKey: queryKeys.inventory(project, scopedEnvironment),
    queryFn: () =>
      apiGet<Inventory>(
        apiPathWithEnvironment(
          `/api/projects/${encodeURIComponent(project)}/inventory`,
          scopedEnvironment,
        ),
      ),
    enabled: Boolean(project),
  });
}

export function useHosts(project: string) {
  const scopedEnvironment = useScopedEnvironment();
  return useQuery({
    queryKey: queryKeys.hosts(project, scopedEnvironment),
    queryFn: () =>
      apiGet<Host[]>(
        apiPathWithEnvironment(
          `/api/projects/${encodeURIComponent(project)}/hosts`,
          scopedEnvironment,
        ),
      ),
    enabled: Boolean(project),
  });
}

export function useHost(project: string, host: string) {
  return useQuery({
    queryKey: queryKeys.host(project, host),
    queryFn: () =>
      apiGet<Host>(
        `/api/projects/${encodeURIComponent(project)}/hosts/${encodeURIComponent(host)}`,
      ),
    enabled: Boolean(project && host),
  });
}

export function useGroups(project: string) {
  const scopedEnvironment = useScopedEnvironment();
  return useQuery({
    queryKey: queryKeys.groups(project, scopedEnvironment),
    queryFn: () =>
      apiGet<Group[]>(
        apiPathWithEnvironment(
          `/api/projects/${encodeURIComponent(project)}/groups`,
          scopedEnvironment,
        ),
      ),
    enabled: Boolean(project),
  });
}

export function useProjectPlaybooks(project: string) {
  return useQuery({
    queryKey: queryKeys.playbooks(project),
    queryFn: () => apiGet<Playbook[]>(`/api/projects/${encodeURIComponent(project)}/playbooks`),
    enabled: Boolean(project),
  });
}

export function useRoles() {
  return useQuery({
    queryKey: queryKeys.roles,
    queryFn: () => apiGet<AnsibleRole[]>("/api/roles"),
  });
}

export function useRole(role: string) {
  return useQuery({
    queryKey: queryKeys.role(role),
    queryFn: () => apiGet<AnsibleRole>(`/api/roles/${encodeURIComponent(role)}`),
    enabled: Boolean(role),
  });
}

export function useProjectRoles(project: string) {
  return useQuery({
    queryKey: queryKeys.projectRoles(project),
    queryFn: () => apiGet<AnsibleRole[]>(`/api/projects/${encodeURIComponent(project)}/roles`),
    enabled: Boolean(project),
  });
}

export function useCollections() {
  return useQuery({
    queryKey: queryKeys.collections,
    queryFn: () => apiGet<Collection[]>("/api/collections"),
  });
}

export function useVariables(project: string) {
  const scopedEnvironment = useScopedEnvironment();
  return useQuery({
    queryKey: queryKeys.variables(project, scopedEnvironment),
    queryFn: () =>
      apiGet<VariableSummary[]>(
        apiPathWithEnvironment(
          `/api/projects/${encodeURIComponent(project)}/variables`,
          scopedEnvironment,
        ),
      ),
    enabled: Boolean(project),
  });
}

export function useVariableTrace(project: string, host: string, name: string) {
  return useQuery({
    queryKey: queryKeys.variableTrace(project, host, name),
    queryFn: () =>
      apiGet<VariableTrace>(
        `/api/projects/${encodeURIComponent(project)}/hosts/${encodeURIComponent(host)}/variables/${encodeURIComponent(name)}/trace`,
      ),
    enabled: Boolean(project && host && name),
  });
}

export function useRuns(project?: string) {
  const qs = project ? `?project=${encodeURIComponent(project)}` : "";
  return useQuery({
    queryKey: queryKeys.runs(project),
    queryFn: () => apiGet<RunSummary[]>(`/api/runs${qs}`),
    refetchInterval: (query) =>
      (query.state.data ?? []).some((run) => run.status === "running") ? 2000 : false,
  });
}

export function useRun(runId: string) {
  return useQuery({
    queryKey: queryKeys.run(runId),
    queryFn: () => apiGet<RunDetail>(`/api/runs/${encodeURIComponent(runId)}`),
    enabled: Boolean(runId),
    refetchInterval: (query) => (query.state.data?.status === "running" ? 1000 : false),
  });
}

export function useRunLogs(runId: string, follow: boolean) {
  return useQuery({
    queryKey: ["runs", runId, "logs"] as const,
    queryFn: () =>
      apiGet<{ id: string; stdout: string; stderr: string }>(
        `/api/runs/${encodeURIComponent(runId)}/logs`,
      ),
    enabled: Boolean(runId),
    refetchInterval: follow ? 1000 : false,
  });
}

export function useRunDefaults() {
  return useQuery({
    queryKey: queryKeys.runDefaults,
    queryFn: () => apiGet<RunDefaults>("/api/settings/run-defaults"),
  });
}

export function useSetRunDefaults() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: RunDefaults) => apiPut<RunDefaults>("/api/settings/run-defaults", body),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: queryKeys.runDefaults });
    },
  });
}

export function useRevertVariable(project: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: { token: string; variable: string }) =>
      apiPost<WriteResult>(`/api/projects/${encodeURIComponent(project)}/variables/revert`, body),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: queryKeys.variables(project) });
      void qc.invalidateQueries({ queryKey: queryKeys.repository });
    },
  });
}

export function useVariableMergeRequest(project: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: { token: string; variable: string; branch: string; comment: string }) =>
      apiPost<WriteResult>(
        `/api/projects/${encodeURIComponent(project)}/variables/merge-request`,
        body,
      ),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: queryKeys.variables(project) });
      void qc.invalidateQueries({ queryKey: queryKeys.repository });
      void qc.invalidateQueries({ queryKey: queryKeys.activity(project) });
    },
  });
}

export function usePreviewRun() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: PreviewRunRequest) => apiPost<RunDetail>("/api/runs/preview", body),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["runs"] });
      void qc.invalidateQueries({ queryKey: queryKeys.activity() });
    },
  });
}

export function useApplyRun() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (runId: string) =>
      apiPost<RunDetail>(`/api/runs/${encodeURIComponent(runId)}/apply`),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["runs"] });
      void qc.invalidateQueries({ queryKey: queryKeys.activity() });
    },
  });
}

export function useRoleSync() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async () => {
      const result = await apiPost<{
        status: string;
        returncode: number;
        stdout: string;
        stderr: string;
      }>("/api/roles/sync");
      if (result.status === "failed") {
        throw new ApiError(400, result.stderr || result.stdout || "role sync failed", result);
      }
      return result;
    },
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: queryKeys.roles });
      void qc.invalidateQueries({ queryKey: queryKeys.repository });
      void qc.invalidateQueries({ queryKey: queryKeys.activity() });
    },
  });
}

export function useRoleVersions(role: string) {
  return useQuery({
    queryKey: queryKeys.roleVersions(role),
    queryFn: () => apiGet<RoleVersions>(`/api/roles/${encodeURIComponent(role)}/versions`),
    enabled: Boolean(role),
  });
}

export function useRoleImpact(role: string) {
  return useQuery({
    queryKey: queryKeys.roleImpact(role),
    queryFn: () => apiGet<RoleImpact>(`/api/roles/${encodeURIComponent(role)}/impact`),
    enabled: Boolean(role),
  });
}

export function useProposeRoleVersion(role: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: { version: string; apply?: boolean }) =>
      apiPost<RoleVersionProposal>(`/api/roles/${encodeURIComponent(role)}/propose-version`, body),
    onSuccess: (_data, vars) => {
      void qc.invalidateQueries({ queryKey: queryKeys.roleVersions(role) });
      void qc.invalidateQueries({ queryKey: queryKeys.role(role) });
      void qc.invalidateQueries({ queryKey: queryKeys.roles });
      void qc.invalidateQueries({ queryKey: queryKeys.activity() });
      if (vars.apply) void qc.invalidateQueries({ queryKey: queryKeys.repository });
    },
  });
}

export function useActivity(project?: string) {
  const qs = project ? `?project=${encodeURIComponent(project)}` : "";
  return useQuery({
    queryKey: queryKeys.activity(project),
    queryFn: () => apiGet<ActivityEvent[]>(`/api/activity${qs}`),
  });
}

export function useAuthProviders() {
  return useQuery({
    queryKey: queryKeys.authProviders,
    queryFn: () => apiGet<AuthProviders>("/api/auth/providers"),
  });
}

export function useAuthConfig() {
  return useQuery({
    queryKey: queryKeys.authConfig,
    queryFn: () => apiGet<AuthConfig>("/api/auth/config"),
  });
}

export function useSaveAuthConfig() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: {
      public_url: string;
      default_role: string;
      allow_registration: boolean;
      providers: Record<
        string,
        {
          enabled: boolean;
          client_id: string;
          client_secret: string;
          base_url: string;
          issuer: string;
          label: string;
        }
      >;
    }) => apiPut<AuthConfig>("/api/auth/config", body),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: queryKeys.authConfig });
      void qc.invalidateQueries({ queryKey: queryKeys.authProviders });
      void qc.invalidateQueries({ queryKey: queryKeys.activity() });
    },
  });
}

export function useLogout() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () => apiPost<WriteResult>("/api/auth/logout"),
    onSuccess: () => {
      void qc.clear();
      clearActAs();
      if (typeof window !== "undefined") {
        window.location.href = "/login";
      }
    },
  });
}

export function useMe(project?: string) {
  const { userId } = useAppState();
  const qs = project ? `?project=${encodeURIComponent(project)}` : "";
  return useQuery({
    queryKey: [...queryKeys.meProject(project), userId],
    queryFn: () => apiGet<ApiUser>(`/api/me${qs}`),
    retry: (count, error) => {
      if (error instanceof ApiError && error.status === 401) return count < 2;
      if (error instanceof ApiError && error.status === 0) return false;
      return count < 2;
    },
    retryDelay: 200,
  });
}

export function useUsers() {
  const { userId } = useAppState();
  return useQuery({
    queryKey: [...queryKeys.users, userId],
    queryFn: () => apiGet<ApiUser[]>("/api/users"),
  });
}

export function useRbacMatrix() {
  const { userId } = useAppState();
  return useQuery({
    queryKey: [...queryKeys.rbac, userId],
    queryFn: () => apiGet<RbacMatrix>("/api/rbac"),
  });
}

export function useCreateUser() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: UserWritePayload) => apiPost<ApiUser>("/api/users", body),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: queryKeys.users });
      void qc.invalidateQueries({ queryKey: queryKeys.activity() });
    },
  });
}

export function useUpdateUser() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ userId, body }: { userId: string; body: UserUpdatePayload }) =>
      apiPatch<ApiUser>(`/api/users/${encodeURIComponent(userId)}`, body),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: queryKeys.users });
      void qc.invalidateQueries({ queryKey: ["me"] });
      void qc.invalidateQueries({ queryKey: queryKeys.activity() });
    },
  });
}

export function useDeleteUser() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (userId: string) =>
      apiDelete<WriteResult>(`/api/users/${encodeURIComponent(userId)}`),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: queryKeys.users });
      void qc.invalidateQueries({ queryKey: queryKeys.activity() });
    },
  });
}

export function useReindex() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () =>
      apiPost<{ status: string; repository: RepositoryState }>("/api/repository/reindex"),
    onSuccess: () => {
      void qc.invalidateQueries();
    },
  });
}

export function useConnectRepository() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: { repo_url: string; branch: string; token?: string; name?: string }) =>
      apiPost<{
        status: string;
        path: string;
        repo_url: string;
        branch: string;
        using_token: boolean;
        projects: ProjectSummary[];
      }>("/api/repository/connect", body),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: queryKeys.repository });
      void qc.invalidateQueries({ queryKey: queryKeys.repositoryConnection });
      void qc.invalidateQueries({ queryKey: queryKeys.repositorySetup });
      void qc.invalidateQueries({ queryKey: queryKeys.projects });
      void qc.invalidateQueries({ queryKey: queryKeys.activity() });
    },
  });
}

export function useClearRepositoryToken() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () => apiDelete<RepositoryConnection>("/api/repository/token"),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: queryKeys.repositoryConnection });
      void qc.invalidateQueries({ queryKey: queryKeys.repositorySetup });
      void qc.invalidateQueries({ queryKey: queryKeys.activity() });
    },
  });
}

export function useSaveRepositoryToken() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (token: string) => apiPut<RepositoryConnection>("/api/repository/token", { token }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: queryKeys.repositoryConnection });
      void qc.invalidateQueries({ queryKey: queryKeys.repositorySetup });
      void qc.invalidateQueries({ queryKey: queryKeys.activity() });
    },
  });
}

export function useSshConfig() {
  return useQuery({
    queryKey: queryKeys.ssh,
    queryFn: () => apiGet<SshConfig>("/api/ssh"),
  });
}

export function useSaveSshConfig() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: { private_key?: string; remote_user?: string }) =>
      apiPut<SshConfig>("/api/ssh", body),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: queryKeys.ssh });
      void qc.invalidateQueries({ queryKey: queryKeys.repositorySetup });
      void qc.invalidateQueries({ queryKey: queryKeys.activity() });
    },
  });
}

export function useClearSshConfig() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () => apiDelete<SshConfig>("/api/ssh"),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: queryKeys.ssh });
      void qc.invalidateQueries({ queryKey: queryKeys.repositorySetup });
      void qc.invalidateQueries({ queryKey: queryKeys.activity() });
    },
  });
}

export function useVaultConfig() {
  return useQuery({
    queryKey: queryKeys.vault,
    queryFn: () => apiGet<VaultConfig>("/api/vault"),
  });
}

export function useSaveVaultConfig() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: { password?: string }) => apiPut<VaultConfig>("/api/vault", body),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: queryKeys.vault });
      void qc.invalidateQueries({ queryKey: queryKeys.repositorySetup });
      void qc.invalidateQueries({ queryKey: queryKeys.repository });
      void qc.invalidateQueries({ queryKey: ["projects"] });
      void qc.invalidateQueries({ queryKey: queryKeys.activity() });
    },
  });
}

export function useClearVaultConfig() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () => apiDelete<VaultConfig>("/api/vault"),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: queryKeys.vault });
      void qc.invalidateQueries({ queryKey: queryKeys.repositorySetup });
      void qc.invalidateQueries({ queryKey: queryKeys.activity() });
    },
  });
}

export function useVaultEncryptString() {
  return useMutation({
    mutationFn: (body: { plaintext: string; name?: string }) =>
      apiPost<{ ciphertext: string }>("/api/vault/encrypt-string", body),
  });
}

export function useSyncRepository() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (discardLocal?: boolean) =>
      apiPost<{ status: string; path: string; stdout: string; stderr: string }>(
        `/api/repository/sync${discardLocal ? "?discard_local=true" : ""}`,
      ),
    onSettled: () => {
      void qc.invalidateQueries({ queryKey: queryKeys.repositoryAutoSync });
    },
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: queryKeys.repository });
      void qc.invalidateQueries({ queryKey: queryKeys.repositoryConnection });
      void qc.invalidateQueries({ queryKey: queryKeys.repositorySetup });
      void qc.invalidateQueries({ queryKey: queryKeys.projects });
      void qc.invalidateQueries({ queryKey: queryKeys.roles });
      void qc.invalidateQueries({ queryKey: queryKeys.activity() });
    },
  });
}

export function useSyncRepositoryAndRoles() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (discardLocal?: boolean) => {
      const result = await apiPost<{
        status: string;
        path: string;
        sync_status: string;
        role_sync_status: string;
        stdout: string;
        stderr: string;
      }>(`/api/repository/sync-roles${discardLocal ? "?discard_local=true" : ""}`);
      if (result.status === "failed") {
        throw new ApiError(400, result.stderr || result.stdout || "role sync failed", result);
      }
      return result;
    },
    onSettled: () => {
      void qc.invalidateQueries({ queryKey: queryKeys.repositoryAutoSync });
    },
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: queryKeys.repository });
      void qc.invalidateQueries({ queryKey: queryKeys.repositoryConnection });
      void qc.invalidateQueries({ queryKey: queryKeys.repositorySetup });
      void qc.invalidateQueries({ queryKey: queryKeys.projects });
      void qc.invalidateQueries({ queryKey: queryKeys.roles });
      void qc.invalidateQueries({ queryKey: queryKeys.activity() });
    },
  });
}

export function useRepositoryAutoSync() {
  return useQuery({
    queryKey: queryKeys.repositoryAutoSync,
    queryFn: () => apiGet<RepoAutoSyncConfig>("/api/repository/auto-sync"),
    refetchInterval: 60_000,
  });
}

export function useSetRepositoryAutoSync() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: { enabled: boolean; interval_minutes: number }) =>
      apiPost<RepoAutoSyncConfig>("/api/repository/auto-sync", body),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: queryKeys.repositoryAutoSync });
      void qc.invalidateQueries({ queryKey: queryKeys.activity() });
    },
  });
}

function invalidateInventory(qc: ReturnType<typeof useQueryClient>, project: string) {
  void qc.invalidateQueries({ queryKey: queryKeys.hosts(project) });
  void qc.invalidateQueries({ queryKey: queryKeys.groups(project) });
  void qc.invalidateQueries({ queryKey: queryKeys.inventory(project) });
  void qc.invalidateQueries({ queryKey: queryKeys.project(project) });
  void qc.invalidateQueries({ queryKey: queryKeys.projects });
  void qc.invalidateQueries({ queryKey: queryKeys.activity(project) });
  void qc.invalidateQueries({ queryKey: queryKeys.repository });
}

export function useUpsertHost(project: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: { name: string; ansible_host?: string; groups: string[] }) =>
      apiPost<WriteResult>(`/api/projects/${encodeURIComponent(project)}/hosts`, body),
    onSuccess: () => invalidateInventory(qc, project),
  });
}

export function useDeleteHost(project: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (host: string) =>
      apiDelete<WriteResult>(
        `/api/projects/${encodeURIComponent(project)}/hosts/${encodeURIComponent(host)}`,
      ),
    onSuccess: () => invalidateInventory(qc, project),
  });
}

export function useUpsertGroup(project: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: { name: string; children?: string[] }) =>
      apiPost<WriteResult>(`/api/projects/${encodeURIComponent(project)}/groups`, body),
    onSuccess: () => invalidateInventory(qc, project),
  });
}

export function useUpsertVariable(project: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: { name: string; value: unknown; scope: string; scope_ref: string }) =>
      apiPost<WriteResult>(`/api/projects/${encodeURIComponent(project)}/variables`, body),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: queryKeys.variables(project) });
      void qc.invalidateQueries({ queryKey: queryKeys.hosts(project) });
      void qc.invalidateQueries({ queryKey: queryKeys.activity(project) });
      void qc.invalidateQueries({ queryKey: queryKeys.repository });
    },
  });
}

export function useAddRole() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: { name: string; src: string; version?: string }) =>
      apiPost<WriteResult>("/api/roles", body),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: queryKeys.roles });
      void qc.invalidateQueries({ queryKey: queryKeys.collections });
      void qc.invalidateQueries({ queryKey: queryKeys.activity() });
      void qc.invalidateQueries({ queryKey: queryKeys.repository });
    },
  });
}
