export type ProjectId = string;
export type EnvironmentId = string;
export type Health = "healthy" | "degraded" | "unknown" | "down";
export type Risk = "low" | "medium" | "high";

export interface EnvironmentDefinition {
  id: EnvironmentId;
  label: string;
  protected: boolean;
  source?: string;
  host_count?: number;
}

export interface EnvironmentCatalog {
  detected: boolean;
  source: string;
  filters_hosts: boolean;
  environments: EnvironmentDefinition[];
}

export const DEFAULT_ENVIRONMENT: EnvironmentId = "development";

export const FALLBACK_ENVIRONMENTS: EnvironmentDefinition[] = [
  { id: "development", label: "Development", protected: false, source: "default" },
  { id: "staging", label: "Staging", protected: false, source: "default" },
  { id: "production", label: "Production", protected: true, source: "default" },
];

/** @deprecated use FALLBACK_ENVIRONMENTS or /api/environments */
export const ENVIRONMENTS = FALLBACK_ENVIRONMENTS;

export function readStoredEnvironment(): EnvironmentId {
  if (typeof window === "undefined") return DEFAULT_ENVIRONMENT;
  const raw = window.localStorage.getItem("ax.env");
  return raw?.trim() || DEFAULT_ENVIRONMENT;
}

export function persistEnvironment(environment: EnvironmentId) {
  if (typeof window !== "undefined") {
    window.localStorage.setItem("ax.env", environment);
  }
}

export interface RepositoryState {
  name: string;
  path: string;
  branch: string | null;
  commit: string | null;
  commit_message: string | null;
  author: string | null;
  dirty: boolean;
  remote_url: string | null;
  indexed_at: string;
  project_count: number;
  role_count: number;
  role_defaults_count?: number;
  data_source: "live" | "fixture" | "unconfigured" | string;
  using_fixture: boolean;
  configured: boolean;
}

export interface RepositoryConnection {
  configured: boolean;
  repo_url: string | null;
  branch: string | null;
  path: string | null;
  name: string | null;
  using_token: boolean;
}

export interface SshConfig {
  configured: boolean;
  remote_user: string | null;
  key_path: string | null;
  source?: string | null;
}

export interface RepoHealthCheck {
  id: string;
  status: "ok" | "warn" | "fail" | string;
  label: string;
  detail: string;
}

export interface RepoHealth {
  status: "ok" | "warn" | "fail" | string;
  checks: RepoHealthCheck[];
}

export interface RepoFsEntry {
  name: string;
  path: string;
  kind: "file" | "dir" | string;
  size: number;
}

export interface RepoGitMeta {
  commit: string | null;
  author: string | null;
  date: string | null;
  message: string | null;
}

export interface RepoFs {
  path: string;
  kind: "file" | "dir" | "missing" | string;
  parent: string | null;
  entries: RepoFsEntry[];
  content: string | null;
  truncated: boolean;
  binary: boolean;
  size: number;
  git: RepoGitMeta | null;
  history: RepoGitMeta[];
  web_url: string | null;
  redacted: boolean;
  vault_decrypted?: boolean;
}

export interface RepoReadme {
  path: string | null;
  content: string | null;
  directory: string;
}

export interface VaultConfig {
  configured: boolean;
  source?: string | null;
  password_file?: string | null;
  can_decrypt: boolean;
}

export interface RunDefaults {
  check_diff: boolean;
}

export interface RepoAutoSyncConfig {
  enabled: boolean;
  interval_minutes: number;
  sync_in_progress: boolean;
  last_sync_at: string | null;
  last_sync_status: string | null;
  last_sync_error: string | null;
  last_git_sync_status: string | null;
  last_role_sync_status: string | null;
}

export interface ProjectSummary {
  id: string;
  label: string;
  description: string;
  inventory_path: string;
  playbooks_path: string;
  host_count: number;
  group_count: number;
  playbook_count: number;
  index_error?: string;
}

export interface ProjectDetail extends ProjectSummary {
  groups: string[];
  playbooks: string[];
}

export interface Host {
  name: string;
  project: string;
  ip: string | null;
  groups: string[];
  roles: string[];
  playbooks: string[];
  variables: Record<string, unknown>;
  environments?: string[];
}

export interface Group {
  name: string;
  project: string;
  hosts: string[];
  children: string[];
  parents: string[];
}

export interface Inventory {
  project: string;
  path: string;
  hosts: Host[];
  groups: Group[];
}

export interface Playbook {
  path: string;
  project: string;
  name: string | null;
  hosts_pattern: string | null;
  roles: string[];
}

export interface AnsibleRole {
  name: string;
  short: string;
  version: string | null;
  latest?: string | null;
  update_available?: boolean;
  src: string;
  local?: boolean;
  used_by: string[];
  hosts: number;
  playbooks: string[];
}

export interface Collection {
  name: string;
  version: string | null;
}

export interface VariableHostEffective {
  host: string;
  effectiveValue: unknown;
  scope: string | null;
  file: string | null;
}

export interface VariableSummary {
  name: string;
  project: string;
  hosts: VariableHostEffective[];
  sample_effective: unknown;
  is_secret: boolean;
}

export interface TraceSource {
  file: string | null;
  line: number | null;
  scope: string | null;
}

export interface TraceChainItem {
  scope: string;
  scope_label: string;
  source: string;
  line: number | null;
  value: unknown;
  precedence: number;
  effective: boolean;
  is_secret: boolean;
}

export interface VariableTrace {
  name: string;
  project: string;
  host: string;
  effectiveValue: unknown;
  source: TraceSource;
  chain: TraceChainItem[];
  is_secret: boolean;
}

export interface RunSummary {
  id: string;
  mode: string;
  status: string;
  project: string;
  inventory: string;
  playbook: string;
  check: boolean;
  diff: boolean;
  limit: string | null;
  tags: string[];
  git_commit: string | null;
  started_at: string;
  ended_at: string | null;
  duration_ms: number | null;
  summary: {
    ok?: number;
    changed?: number;
    failed?: number;
    skipped?: number;
    unreachable?: number;
  };
  preview_of: string | null;
  error: string | null;
}

export interface RunDetail extends RunSummary {
  argv: string[];
  hosts: Array<{
    host: string;
    status: string;
    ok: number;
    changed: number;
    failed: number;
    skipped: number;
    unreachable: number;
  }>;
  tasks: Array<{
    host: string;
    role: string | null;
    task: string;
    action: string | null;
    status: string;
    diff: string | null;
  }>;
  diffs: Array<{
    host: string;
    task: string;
    role: string | null;
    diff: string | null;
  }>;
  snapshot: Record<string, unknown>;
  returncode: number | null;
}

export interface PreviewRunRequest {
  project: string;
  inventory?: string | null;
  playbook?: string | null;
  check?: boolean;
  diff?: boolean;
  limit?: string | null;
  tags?: string[];
}

export interface RoleVersions {
  name: string;
  short: string;
  src: string;
  current: string | null;
  latest: string | null;
  update_available: boolean;
  tags: string[];
}

export interface RoleImpact {
  role: string;
  short: string;
  version: string | null;
  projects: string[];
  playbooks: string[];
  services: string[];
  hosts: Array<{ project: string; host: string; ip: string }>;
  host_count: number;
  risk?: "low" | "medium" | "high" | string;
  rollout?: Array<{
    order: number;
    project: string;
    playbook: string;
    host_count: number;
    note: string;
  }>;
}

export interface RoleVersionProposal {
  role: string;
  from: string | null;
  to: string;
  file: string;
  diff: string;
  proposed: string;
  applied: boolean;
}

export interface ActivityEvent {
  id: string;
  timestamp: string;
  user: string;
  action: string;
  object: string;
  object_id: string | null;
  project: string | null;
  before: unknown;
  after: unknown;
  git_revision: string | null;
  meta: Record<string, unknown>;
}

export interface ApiUser {
  id: string;
  username: string;
  display_name: string;
  global_role: string;
  project_roles: Record<string, string>;
  effective_role?: string | null;
  permissions?: string[];
  auth_provider?: string;
  gitlab_linked?: boolean;
  must_change_password?: boolean;
  has_password?: boolean;
  uses_default_password?: boolean;
}

export interface RbacRoleInfo {
  role: string;
  permissions: string[];
}

export interface RbacMatrix {
  roles: RbacRoleInfo[];
  permissions: string[];
  descriptions: Record<string, string>;
}

export type UserWritePayload = {
  username: string;
  display_name: string;
  global_role: string;
  project_roles: Record<string, string>;
  password?: string;
  must_change_password?: boolean;
};

export type UserUpdatePayload = {
  display_name?: string;
  global_role?: string;
  project_roles?: Record<string, string>;
  password?: string;
  must_change_password?: boolean;
};

export interface AuthProviderPublic {
  id: string;
  label: string;
  login_path: string;
}

export interface AuthProviders {
  required: boolean;
  password?: boolean;
  allow_registration?: boolean;
  providers: AuthProviderPublic[];
  default_credentials?: boolean;
}

export interface AuthProviderConfig {
  id: string;
  label: string;
  enabled: boolean;
  client_id: string;
  has_secret: boolean;
  base_url: string;
  issuer: string;
  display_label: string;
}

export interface AuthConfig {
  public_url: string;
  default_role: string;
  required: boolean;
  allow_registration?: boolean;
  providers: Record<string, AuthProviderConfig>;
}
