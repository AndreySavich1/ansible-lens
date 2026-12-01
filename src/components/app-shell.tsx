import { Link, useNavigate, useRouterState } from "@tanstack/react-router";
import { useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState, type ReactNode } from "react";
import {
  Activity,
  Boxes,
  Bell,
  ChevronDown,
  Check,
  FolderGit2,
  GitBranch,
  Layers,
  Loader2,
  RefreshCw,
  LayoutDashboard,
  Lock,
  Network,
  PlayCircle,
  Search,
  BookOpen,
  Server,
  Settings,
  ListTree,
  Package,
  LogOut,
  UserRound,
  Variable,
  History,
} from "lucide-react";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { cn } from "@/lib/utils";
import { useAppState } from "@/lib/app-state";
import { useT } from "@/lib/i18n";
import { FALLBACK_ENVIRONMENTS } from "@/lib/types";
import {
  useAuthProviders,
  useEnvironments,
  useLogout,
  useMe,
  useProjects,
  useRepository,
  useRepositoryAutoSync,
  useRepositoryConnection,
  queryKeys,
  useSyncRepository,
  useSyncRepositoryAndRoles,
  useUsers,
} from "@/lib/api/hooks";
import { ApiError, apiPost } from "@/lib/api/client";
import { errorDetail } from "@/components/crud-form";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { CommandPalette } from "@/components/command-palette";
import { BrandLogo } from "@/components/brand-logo";
import { ChangePasswordGate } from "@/components/change-password-gate";
import { ThemeToggle } from "@/components/theme-toggle";
import { Chip } from "@/components/primitives";
import { PendingChangeDialog } from "@/components/pending-change-dialog";
import { usePendingChanges, type PendingChange } from "@/lib/pending-changes";
import type { MessageKey } from "@/lib/i18n/messages";

const NAV: {
  groupKey: MessageKey;
  items: { to: string; labelKey: MessageKey; icon: typeof Server }[];
}[] = [
  {
    groupKey: "nav.explore",
    items: [
      { to: "/", labelKey: "nav.overview", icon: LayoutDashboard },
      { to: "/infrastructure", labelKey: "nav.infrastructure", icon: Network },
      { to: "/services", labelKey: "nav.services", icon: Layers },
      { to: "/hosts", labelKey: "nav.hosts", icon: Server },
      { to: "/variables", labelKey: "nav.variables", icon: Variable },
      { to: "/inventory", labelKey: "nav.inventory", icon: ListTree },
    ],
  },
  {
    groupKey: "nav.change",
    items: [
      { to: "/deployments", labelKey: "nav.deployments", icon: PlayCircle },
      { to: "/runs", labelKey: "nav.runs", icon: History },
      { to: "/activity", labelKey: "nav.activity", icon: Activity },
    ],
  },
  {
    groupKey: "nav.shared",
    items: [
      { to: "/roles", labelKey: "nav.roles", icon: Package },
      { to: "/shared", labelKey: "nav.sharedDeps", icon: Boxes },
      { to: "/repository", labelKey: "nav.repository", icon: FolderGit2 },
      { to: "/settings", labelKey: "nav.settings", icon: Settings },
    ],
  },
];

function ProjectSwitcher() {
  const { project, restored, setProject } = useAppState();
  const { data: projects = [], isSuccess } = useProjects();
  const t = useT();
  const current = projects.find((p) => p.id === project);

  useEffect(() => {
    if (!restored || !isSuccess) return;
    if (projects.length && !projects.some((p) => p.id === project)) {
      setProject(projects[0]!.id);
    } else if (!projects.length && project) {
      setProject("");
    }
  }, [restored, isSuccess, projects, project, setProject]);

  return (
    <DropdownMenu>
      <DropdownMenuTrigger className="flex h-11 items-center gap-2 rounded-2xl border border-border/70 bg-card/60 px-4 text-sm outline-hidden focus-visible:ring-2 focus-visible:ring-ring">
        <span>{current?.label ?? t("shell.noProject")}</span>
        <ChevronDown className="size-3 text-muted-foreground" />
      </DropdownMenuTrigger>
      <DropdownMenuContent align="start" className="w-64">
        <DropdownMenuLabel className="text-[12px] font-medium text-muted-foreground">
          {t("shell.projects")}
        </DropdownMenuLabel>
        <DropdownMenuSeparator />
        {projects.length === 0 ? (
          <DropdownMenuItem disabled className="text-[12px] text-muted-foreground">
            {t("shell.noProject")}
          </DropdownMenuItem>
        ) : (
          projects.map((p) => (
            <DropdownMenuItem key={p.id} onSelect={() => setProject(p.id)} className="gap-2">
              <Check className={cn("size-3.5", project === p.id ? "opacity-100" : "opacity-0")} />
              <div className="min-w-0">
                <div className="text-[12px] font-medium">{p.label}</div>
                <div className="mono truncate text-[11px] text-muted-foreground">
                  {p.label !== p.id ? p.id : p.description || p.id}
                </div>
              </div>
            </DropdownMenuItem>
          ))
        )}
      </DropdownMenuContent>
    </DropdownMenu>
  );
}

function EnvSwitcher() {
  const { environment, setEnvironment } = useAppState();
  const { data: envCatalog } = useEnvironments();
  const t = useT();
  const options = envCatalog?.environments?.length
    ? envCatalog.environments
    : FALLBACK_ENVIRONMENTS;
  const filtersHosts = envCatalog?.filters_hosts ?? false;

  useEffect(() => {
    if (!options.some((item) => item.id === environment)) {
      setEnvironment(options[0]?.id ?? "development");
    }
  }, [environment, options, setEnvironment]);

  const current = options.find((e) => e.id === environment) ?? options[0]!;
  if (!current) return null;

  return (
    <DropdownMenu>
      <DropdownMenuTrigger className="flex h-11 items-center gap-2 rounded-2xl border border-border/70 bg-card/60 px-4 text-sm font-medium outline-hidden focus-visible:ring-2 focus-visible:ring-ring">
        {current.protected ? <Lock className="size-3.5 text-primary" /> : null}
        <span className="font-normal text-muted-foreground">{t("shell.env")}</span>
        <span>{current.label}</span>
        <ChevronDown className="size-3 opacity-70" />
      </DropdownMenuTrigger>
      <DropdownMenuContent align="start" className="w-64">
        <DropdownMenuLabel className="space-y-1 text-[10px] font-normal normal-case tracking-normal text-muted-foreground">
          {filtersHosts ? t("shell.envHintDetected") : t("shell.envHint")}
        </DropdownMenuLabel>
        <DropdownMenuSeparator />
        {options.map((e) => (
          <DropdownMenuItem key={e.id} onSelect={() => setEnvironment(e.id)} className="gap-2">
            <Check className={cn("size-3.5", environment === e.id ? "opacity-100" : "opacity-0")} />
            <span className="text-[13px]">{e.label}</span>
            {typeof e.host_count === "number" && e.host_count > 0 ? (
              <span className="ml-auto text-[10px] text-muted-foreground">{e.host_count}</span>
            ) : null}
            {e.protected ? <Lock className="ml-auto size-3 text-primary" /> : null}
          </DropdownMenuItem>
        ))}
      </DropdownMenuContent>
    </DropdownMenu>
  );
}

function UserMenu() {
  const { userId, setUserId } = useAppState();
  const { data: users = [] } = useUsers();
  const { data: me } = useMe();
  const logout = useLogout();
  const navigate = useNavigate();
  const t = useT();
  const initials = (me?.display_name || me?.username || userId).slice(0, 2).toUpperCase();
  const { data: auth } = useAuthProviders();
  const canImpersonate = auth?.required === false;
  const actingAs = userId || me?.id;

  return (
    <DropdownMenu>
      <DropdownMenuTrigger className="grid size-11 place-items-center rounded-2xl bg-primary text-sm font-semibold text-primary-foreground">
        {initials}
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end" className="w-60">
        <DropdownMenuLabel className="space-y-0.5">
          <div className="text-[12px] font-medium">{me?.display_name ?? userId}</div>
          <div className="mono text-[11px] font-normal text-muted-foreground">
            {me?.username ?? userId} · {me?.global_role ?? "—"}
          </div>
        </DropdownMenuLabel>
        <DropdownMenuSeparator />
        <DropdownMenuItem onSelect={() => navigate({ to: "/profile" })} className="gap-2">
          <UserRound className="size-3.5" />
          <span>{t("nav.profile")}</span>
        </DropdownMenuItem>
        <DropdownMenuItem onSelect={() => navigate({ to: "/settings" })} className="gap-2">
          <Settings className="size-3.5" />
          <span>{t("nav.settings")}</span>
        </DropdownMenuItem>
        <DropdownMenuItem onSelect={() => logout.mutate()} className="gap-2">
          <LogOut className="size-3.5" />
          <span>{t("profile.signOut")}</span>
        </DropdownMenuItem>
        {canImpersonate ? (
          <>
            <DropdownMenuSeparator />
            <DropdownMenuLabel className="text-[12px] font-medium text-muted-foreground">
              {t("profile.actAs")}
            </DropdownMenuLabel>
            {users.map((u) => (
              <DropdownMenuItem key={u.id} onSelect={() => setUserId(u.id)} className="gap-2">
                <Check
                  className={cn("size-3.5", actingAs === u.id ? "opacity-100" : "opacity-0")}
                />
                <span className="mono text-[12px]">{u.username}</span>
                <span className="ml-auto text-[10px] text-muted-foreground">{u.global_role}</span>
              </DropdownMenuItem>
            ))}
          </>
        ) : null}
      </DropdownMenuContent>
    </DropdownMenu>
  );
}

export function AppShell({ children }: { children: ReactNode }) {
  const pathname = useRouterState({ select: (s) => s.location.pathname });
  if (pathname === "/login") {
    return <>{children}</>;
  }
  return <SessionGate>{children}</SessionGate>;
}

function SessionGate({ children }: { children: ReactNode }) {
  const me = useMe();
  const t = useT();
  const pathname = useRouterState({ select: (s) => s.location.pathname });

  useEffect(() => {
    if (pathname.startsWith("/login")) return;
    if (!me.isError) return;
    const status = me.error instanceof ApiError ? me.error.status : 0;
    if (status === 401) {
      window.location.assign("/login");
    }
  }, [me.isError, me.error, pathname]);

  if (typeof window === "undefined" || me.isPending) {
    return (
      <div className="flex h-screen items-center justify-center bg-background">
        <BrandLogo className="size-10" />
      </div>
    );
  }
  if (me.isError) {
    const status = me.error instanceof ApiError ? me.error.status : 0;
    if (status === 401) {
      return (
        <div className="flex h-screen items-center justify-center bg-background">
          <BrandLogo className="size-10" />
        </div>
      );
    }
    return (
      <div className="flex h-screen flex-col items-center justify-center gap-4 bg-background px-6">
        <BrandLogo className="size-10" />
        <div className="max-w-md text-center">
          <h1 className="text-[15px] font-semibold">{t("shell.backendUnavailable")}</h1>
          <p className="mt-2 text-[12.5px] leading-5 text-muted-foreground">
            {status === 0 ? t("shell.backendUnreachable") : t("shell.backendError", { status })}
          </p>
        </div>
        <button
          type="button"
          onClick={() => void me.refetch()}
          className="h-11 rounded-2xl border border-primary/40 bg-card px-5 text-sm font-medium text-primary hover:bg-accent"
        >
          {t("shell.retry")}
        </button>
      </div>
    );
  }
  if (me.data?.must_change_password) {
    return <ChangePasswordGate canSkip={!me.data.uses_default_password} />;
  }
  return <AuthenticatedShell>{children}</AuthenticatedShell>;
}

function AuthenticatedShell({ children }: { children: ReactNode }) {
  const pathname = useRouterState({ select: (s) => s.location.pathname });
  const docsRef = useRef<HTMLAnchorElement>(null);
  const docsActive = pathname === "/docs";
  useEffect(() => {
    if (!docsActive) docsRef.current?.blur();
  }, [docsActive]);
  const { project, environment, setSearchOpen, userId } = useAppState();
  const navigate = useNavigate();
  const t = useT();
  const { data: envCatalog } = useEnvironments();
  const envOptions = envCatalog?.environments?.length
    ? envCatalog.environments
    : FALLBACK_ENVIRONMENTS;
  const env = envOptions.find((e) => e.id === environment) ?? envOptions[0]!;
  const { data: repo } = useRepository();
  const { data: projects } = useProjects();
  const projectError = projects?.find((p) => p.id === project)?.index_error ?? "";
  const { data: connection } = useRepositoryConnection();
  const { data: autoSync } = useRepositoryAutoSync();
  const syncRepo = useSyncRepository();
  const syncRoles = useSyncRepositoryAndRoles();
  const syncBusy = Boolean(syncRepo.isPending || syncRoles.isPending || autoSync?.sync_in_progress);
  const syncError = syncRepo.error ?? syncRoles.error;
  const syncFailed = !syncBusy && (Boolean(syncError) || autoSync?.last_sync_status === "failed");
  const syncFailureText = syncError ? errorDetail(syncError) : autoSync?.last_sync_error || "";
  const {
    items: pendingChanges,
    open: openPending,
    remove: removePending,
    clear: clearPending,
  } = usePendingChanges();
  const qc = useQueryClient();
  const [syncWarn, setSyncWarn] = useState<null | "repo" | "roles">(null);
  const [discarding, setDiscarding] = useState("");
  const [discardError, setDiscardError] = useState("");

  const askSync = (kind: "repo" | "roles") => {
    if (pendingChanges.length > 0 || repo?.dirty) {
      setSyncWarn(kind);
      return;
    }
    if (kind === "repo") syncRepo.mutate(false);
    else syncRoles.mutate(false);
  };

  const discardPending = async (item: PendingChange) => {
    setDiscardError("");
    setDiscarding(item.token);
    try {
      await apiPost(`/api/projects/${encodeURIComponent(item.project)}/variables/revert`, {
        token: item.token,
        variable: item.name,
        file: item.file,
      });
      removePending(item.token);
      void qc.invalidateQueries({ queryKey: queryKeys.variables(item.project) });
      void qc.invalidateQueries({ queryKey: queryKeys.hosts(item.project) });
      void qc.invalidateQueries({ queryKey: queryKeys.inventory(item.project) });
      void qc.invalidateQueries({ queryKey: queryKeys.repository });
      void qc.invalidateQueries({ queryKey: queryKeys.activity(item.project) });
    } catch (err) {
      setDiscardError(errorDetail(err));
    } finally {
      setDiscarding("");
    }
  };

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setSearchOpen(true);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [setSearchOpen]);

  const isActive = (to: string) => (to === "/" ? pathname === "/" : pathname.startsWith(to));
  const commit = repo?.commit ?? "—";
  const branch = repo?.branch ?? "—";
  const repoName = repo?.name || t("shell.noRepo");

  return (
    <div className="bg-ambient h-screen overflow-hidden bg-background p-3 sm:p-6">
      <div className="flex h-full w-full gap-5 rounded-[36px] border border-glass bg-panel-glass p-4 shadow-float sm:p-6">
        <aside className="no-scrollbar hidden w-60 shrink-0 flex-col overflow-y-auto rounded-[28px] border border-glass bg-glass-soft p-4 shadow-soft backdrop-blur-xl lg:flex">
          <div className="px-1 pt-1">
            <Link to="/" className="flex items-center gap-3" aria-label="Ansible Lens">
              <BrandLogo className="size-8" />
              <span className="truncate text-base font-semibold tracking-tight">Ansible Lens</span>
            </Link>
          </div>

          <nav className="mt-6 flex-1 space-y-5">
            {NAV.map((section) => (
              <div key={section.groupKey}>
                <p className="px-3 text-[11px] font-medium uppercase tracking-[0.14em] text-muted-foreground">
                  {t(section.groupKey)}
                </p>
                <ul className="mt-1.5 space-y-0.5">
                  {section.items.map((item) => (
                    <li key={item.to}>
                      <Link
                        to={item.to}
                        className={cn(
                          "flex h-10 items-center gap-3 rounded-2xl px-3 text-sm transition-colors",
                          isActive(item.to)
                            ? "bg-primary font-medium text-primary-foreground shadow-float"
                            : "text-foreground/75 hover:bg-card/70 hover:text-primary",
                        )}
                      >
                        <item.icon className="size-[18px] shrink-0" strokeWidth={1.8} />
                        <span className="truncate">{t(item.labelKey)}</span>
                      </Link>
                    </li>
                  ))}
                </ul>
              </div>
            ))}
          </nav>

          <div className="mt-6 rounded-2xl border border-glass bg-card/50 p-3">
            <div className="flex items-center gap-2 text-sm">
              <GitBranch className="size-4 text-muted-foreground" />
              <span className="truncate font-mono text-xs">{branch}</span>
              <span className="ml-auto font-mono text-xs text-primary">{commit.slice(0, 7)}</span>
            </div>
            <p className="mt-1.5 text-[11px] text-muted-foreground">
              {repo?.indexed_at
                ? new Date(repo.indexed_at).toLocaleString()
                : t("shell.notIndexed")}
            </p>
          </div>
        </aside>

        <div className="flex min-w-0 flex-1 flex-col gap-4">
          <header className="z-20 flex flex-wrap items-center gap-3 rounded-3xl border border-glass bg-glass-strong p-2 shadow-soft backdrop-blur-md">
            <ProjectSwitcher />
            <span className="text-border-strong">/</span>
            <div className="ml-1">
              <EnvSwitcher />
            </div>

            <button
              onClick={() => setSearchOpen(true)}
              className="order-last flex h-11 w-full items-center gap-3 rounded-2xl border border-border/70 bg-card/80 px-4 text-sm text-muted-foreground backdrop-blur-md sm:order-none sm:ml-auto sm:w-auto sm:min-w-40 sm:max-w-72 sm:flex-1"
            >
              <Search className="size-4 shrink-0" strokeWidth={1.8} />
              <span className="truncate">{t("shell.search")}</span>
            </button>

            <div className="ml-auto flex items-center gap-2 sm:ml-0">
              <Popover>
                <PopoverTrigger
                  className="flex h-11 items-center gap-2 rounded-2xl border border-border/70 bg-card/60 px-4 text-sm hover:text-primary"
                  aria-label={t("shell.repoStatus")}
                >
                  <span
                    className={cn(
                      "size-2 rounded-full",
                      {
                        success: "bg-success",
                        warning: "bg-warning",
                        danger: "bg-destructive",
                      }[
                        repo && !repo.configured
                          ? "warning"
                          : syncFailed
                            ? "danger"
                            : repo?.dirty || repo?.using_fixture || autoSync?.sync_in_progress
                              ? "warning"
                              : "success"
                      ],
                    )}
                  />
                  {syncBusy ? (
                    <Loader2 className="size-3.5 animate-spin text-muted-foreground" />
                  ) : null}
                  <GitBranch className="size-4 text-muted-foreground" strokeWidth={1.8} />
                  <span className="hidden max-w-[140px] truncate lg:inline">{branch}</span>
                  <span className="mono hidden text-xs text-muted-foreground xl:inline">
                    {commit.slice(0, 7)}
                  </span>
                </PopoverTrigger>
                <PopoverContent align="end" className="w-80 p-0">
                  <div className="px-4 pb-2 pt-3">
                    <div className="text-[13px] font-medium">{repoName}</div>
                    <div className="text-[12px] text-muted-foreground">
                      {repo && !repo.configured
                        ? t("shell.notConfigured")
                        : syncFailed
                          ? t("shell.syncFailed")
                          : repo?.using_fixture
                            ? t("shell.fixtureData")
                            : t("shell.liveRepo")}
                    </div>
                  </div>
                  <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1.5 border-t border-border px-4 py-3 text-[12.5px]">
                    <dt className="text-muted-foreground">{t("shell.branch")}</dt>
                    <dd className="mono truncate text-right">{branch}</dd>
                    <dt className="text-muted-foreground">{t("shell.commit")}</dt>
                    <dd className="mono truncate text-right">{commit}</dd>
                    <dt className="text-muted-foreground">{t("shell.workingTree")}</dt>
                    <dd className={cn("text-right", repo?.dirty && "text-warning")}>
                      {repo?.dirty ? t("shell.dirty") : t("shell.clean")}
                    </dd>
                    <dt className="text-muted-foreground">{t("shell.indexed")}</dt>
                    <dd className="text-right tabular-nums">
                      {repo?.indexed_at
                        ? new Date(repo.indexed_at).toLocaleString()
                        : t("shell.notIndexed")}
                    </dd>
                    {autoSync?.last_sync_at ? (
                      <>
                        <dt className="text-muted-foreground">{t("shell.lastSync")}</dt>
                        <dd className="text-right tabular-nums">
                          {new Date(autoSync.last_sync_at).toLocaleString()}
                        </dd>
                      </>
                    ) : null}
                  </dl>
                  <div className="flex gap-2 border-t border-border px-4 py-3">
                    <button
                      type="button"
                      className="inline-flex h-9 items-center gap-1.5 rounded-full bg-primary px-4 text-xs font-medium text-primary-foreground shadow-float disabled:opacity-50"
                      disabled={syncBusy || !connection?.configured}
                      onClick={() => askSync("repo")}
                    >
                      {syncRepo.isPending ? (
                        <Loader2 className="size-3.5 animate-spin" />
                      ) : (
                        <RefreshCw className="size-3.5" strokeWidth={1.5} />
                      )}
                      {syncRepo.isPending ? t("settings.syncingRepo") : t("shell.sync")}
                    </button>
                    <button
                      type="button"
                      className="inline-flex h-9 items-center gap-1.5 rounded-full border border-primary/40 bg-card px-4 text-xs font-medium text-primary hover:bg-accent disabled:opacity-50"
                      disabled={syncBusy || !connection?.configured}
                      onClick={() => askSync("roles")}
                    >
                      {syncRoles.isPending ? <Loader2 className="size-3.5 animate-spin" /> : null}
                      {syncRoles.isPending ? t("settings.syncingRepoRoles") : t("shell.syncRoles")}
                    </button>
                  </div>
                </PopoverContent>
              </Popover>
              <Link
                ref={docsRef}
                to="/docs"
                activeOptions={{ exact: true }}
                aria-label={t("shell.docs")}
                title={t("shell.docs")}
                className="grid size-11 place-items-center rounded-2xl border border-border/70 transition-colors"
                activeProps={{ className: "bg-primary text-primary-foreground" }}
                inactiveProps={{ className: "bg-card/60 text-muted-foreground hover:text-primary" }}
              >
                <BookOpen className="size-4" strokeWidth={1.5} />
              </Link>
              <ThemeToggle />
              <button
                onClick={() => navigate({ to: "/activity" })}
                className="grid size-11 place-items-center rounded-2xl border border-border/70 bg-card/60 text-muted-foreground transition-colors hover:text-primary"
                aria-label={t("nav.activity")}
              >
                <Bell className="size-4" strokeWidth={1.5} />
              </button>
              <UserMenu />
            </div>
          </header>

          {pendingChanges.length > 0 ? (
            <div className="flex shrink-0 flex-wrap items-center gap-2 rounded-2xl bg-accent px-4 py-2.5">
              <span className="text-[12px] font-medium">{t("shell.pendingTitle")}</span>
              <div className="flex min-w-0 flex-wrap items-center gap-1">
                {pendingChanges.map((item) => (
                  <span
                    key={item.token}
                    className="inline-flex items-center overflow-hidden rounded-full bg-card"
                  >
                    <button
                      type="button"
                      className="mono h-7 px-3 text-xs text-primary hover:bg-surface"
                      onClick={() => openPending(item.token)}
                    >
                      {item.name}
                    </button>
                    <button
                      type="button"
                      className="h-7 border-l border-border px-2.5 text-xs text-muted-foreground hover:bg-surface hover:text-destructive disabled:opacity-50"
                      disabled={discarding === item.token}
                      onClick={() => void discardPending(item)}
                    >
                      {discarding === item.token
                        ? t("variables.mrDiscarding")
                        : t("variables.mrDiscard")}
                    </button>
                  </span>
                ))}
              </div>
              {discardError ? (
                <span className="text-[11px] text-destructive">{discardError}</span>
              ) : null}
            </div>
          ) : null}

          {repo && !repo.configured ? (
            <div className="rounded-2xl bg-accent px-4 py-2.5 text-sm text-foreground">
              {t("shell.setupBanner")}{" "}
              <Link
                to="/settings"
                className="font-medium text-primary underline-offset-2 hover:underline"
              >
                {t("setup.cta")}
              </Link>
            </div>
          ) : repo?.using_fixture ? (
            <div className="rounded-2xl bg-warning/15 px-4 py-2.5 text-sm text-warning">
              {t("shell.fixtureBanner", { path: repo.path })}
            </div>
          ) : null}

          {syncFailed ? (
            <div className="rounded-2xl bg-destructive/15 px-4 py-2.5 text-sm text-destructive">
              {t("shell.syncFailedBanner", {
                at: autoSync?.last_sync_at ? new Date(autoSync.last_sync_at).toLocaleString() : "—",
              })}{" "}
              {syncFailureText ? <span className="mono break-all">{syncFailureText}</span> : null}
            </div>
          ) : null}

          {projectError ? (
            <div className="rounded-2xl bg-destructive/15 px-4 py-2.5 text-sm text-destructive">
              {t("shell.projectIndexError", { project })}{" "}
              <span className="mono">{projectError}</span>
            </div>
          ) : null}

          <main className="min-h-0 min-w-0 flex-1 overflow-x-hidden overflow-y-auto">
            <div className="w-full min-w-0">{children}</div>
          </main>
        </div>
      </div>

      <CommandPalette />
      <PendingChangeDialog />
      {syncWarn ? (
        <div className="fixed inset-0 z-50 flex items-start justify-center bg-background/70 px-4 pt-24">
          <div className="w-full max-w-lg rounded-3xl border border-glass bg-card px-6 py-5 shadow-float">
            <p className="text-[12.5px] font-medium">{t("shell.pendingSyncTitle")}</p>
            <p className="mt-1 text-[12px] text-muted-foreground">{t("shell.pendingSyncBody")}</p>
            <div className="mt-3 flex flex-wrap gap-2">
              <button
                type="button"
                className="h-10 rounded-2xl bg-primary px-4 text-sm font-medium text-primary-foreground"
                onClick={() => {
                  const kind = syncWarn;
                  setSyncWarn(null);
                  const run = kind === "roles" ? syncRoles : syncRepo;
                  run.mutate(true, { onSuccess: () => clearPending() });
                }}
              >
                {t("shell.pendingSyncAnyway")}
              </button>
              <button
                type="button"
                className="h-10 rounded-2xl border border-primary/40 px-4 text-sm font-medium text-primary"
                onClick={() => setSyncWarn(null)}
              >
                {t("common.cancel")}
              </button>
            </div>
          </div>
        </div>
      ) : null}
    </div>
  );
}
