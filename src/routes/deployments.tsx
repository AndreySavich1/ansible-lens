import { createFileRoute, Link } from "@tanstack/react-router";
import { useEffect, useMemo, useRef, useState } from "react";
import { Loader2 } from "lucide-react";
import { SuggestInput, type SuggestGroup } from "@/components/crud-form";
import { Chip, KeyVal, PageHeader, Panel } from "@/components/primitives";
import {
  DiffView,
  RunSummaryTiles,
  RunStatusChip,
  RunModeChip,
  TaskExplorer,
} from "@/components/run-view";
import { useAppState } from "@/lib/app-state";
import {
  useApplyRun,
  useGroups,
  useHosts,
  usePreviewRun,
  useProjectPlaybooks,
  useRun,
  useRunDefaults,
  useRunLogs,
} from "@/lib/api/hooks";
import { useT } from "@/lib/i18n";
import type { MessageKey } from "@/lib/i18n/messages";
import { cn } from "@/lib/utils";

export const Route = createFileRoute("/deployments")({
  validateSearch: (search: Record<string, unknown>): { playbook?: string } => {
    if (typeof search["playbook"] === "string") return { playbook: search["playbook"] };
    return {};
  },
  head: () => ({
    meta: [
      { title: "Deployments — Ansible Lens" },
      {
        name: "description",
        content: "Preview Ansible playbooks with --check --diff and apply from the same snapshot.",
      },
      { property: "og:title", content: "Deployments — Ansible Lens" },
      {
        property: "og:description",
        content:
          "Dry-run Ansible playbooks, review diffs task by task, then apply the same snapshot.",
      },
      { property: "og:type", content: "website" },
      { name: "twitter:card", content: "summary_large_image" },
    ],
  }),
  component: DeploymentsPage,
});

function DeploymentsPage() {
  const { project, environment } = useAppState();
  const t = useT();
  const { data: playbooks = [] } = useProjectPlaybooks(project);
  const { data: groups = [] } = useGroups(project);
  const { playbook: playbookFromSearch } = Route.useSearch();
  const [playbook, setPlaybook] = useState(playbookFromSearch ?? "");
  const seededPlaybook = useRef(Boolean(playbookFromSearch));
  const [limit, setLimit] = useState("");
  const [tags, setTags] = useState("");
  const [selectedTask, setSelectedTask] = useState<number | null>(null);
  const [copiedCmd, setCopiedCmd] = useState(false);
  const { data: hosts = [] } = useHosts(project);
  const { data: runDefaults } = useRunDefaults();
  const checkDiff = runDefaults?.check_diff !== false;
  const [liveId, setLiveId] = useState("");
  useEffect(() => {
    const stored = window.sessionStorage.getItem("ax.live-run");
    if (stored) setLiveId(stored);
  }, []);
  useEffect(() => {
    if (!liveId) return;
    window.sessionStorage.setItem("ax.live-run", liveId);
  }, [liveId]);
  useEffect(() => {
    if (!playbookFromSearch) return;
    setPlaybook(playbookFromSearch);
    seededPlaybook.current = true;
  }, [playbookFromSearch]);
  useEffect(() => {
    if (seededPlaybook.current || playbook) return;
    const first = playbooks.find((item) => item.project === project)?.path;
    if (!first) return;
    setPlaybook(first);
    seededPlaybook.current = true;
  }, [playbook, playbooks, project]);

  const preview = usePreviewRun();
  const apply = useApplyRun();

  const activePlaybook = playbook;
  const activePlaybookMeta = playbooks.find((p) => p.path === activePlaybook);
  const tagSuggestions = useMemo(() => {
    const fromRoles = (activePlaybookMeta?.roles ?? []).flatMap((role) => {
      const short = role.includes(".") ? role.split(".").pop()! : role;
      return [role, short];
    });
    return [...new Set(fromRoles)];
  }, [activePlaybookMeta?.roles]);
  const playbookGroups = useMemo<SuggestGroup[]>(() => {
    const buckets = new Map<string, { value: string; hint?: string }[]>();
    for (const item of playbooks) {
      if (item.project !== project) continue;
      const slash = item.path.lastIndexOf("/");
      const label = slash > 0 ? item.path.slice(0, slash) : t("deployments.playbook");
      const list = buckets.get(label) ?? [];
      list.push(
        item.hosts_pattern ? { value: item.path, hint: item.hosts_pattern } : { value: item.path },
      );
      buckets.set(label, list);
    }
    return [...buckets.entries()].map(([label, options]) => ({ id: label, label, options }));
  }, [playbooks, project, t]);
  const limitGroups = useMemo<SuggestGroup[]>(
    () => [
      {
        id: "hosts",
        label: t("deployments.suggestHosts"),
        options: hosts
          .filter((host) => host.project === project)
          .map((host) => (host.ip ? { value: host.name, hint: host.ip } : { value: host.name })),
      },
      {
        id: "groups",
        label: t("deployments.suggestGroups"),
        options: groups.filter((group) => group.project === project).map((group) => group.name),
      },
    ],
    [groups, hosts, project, t],
  );
  const tagGroups = useMemo<SuggestGroup[]>(() => {
    const current = new Set(tagSuggestions);
    const others = new Set<string>();
    for (const item of playbooks) {
      if (item.project !== project || item.path === activePlaybook) continue;
      for (const role of item.roles) {
        const short = role.includes(".") ? role.split(".").pop()! : role;
        if (!current.has(role)) others.add(role);
        if (!current.has(short)) others.add(short);
      }
    }
    return [
      { id: "playbook", label: t("deployments.suggestThisPlaybook"), options: tagSuggestions },
      { id: "project", label: t("deployments.suggestProjectRoles"), options: [...others] },
    ];
  }, [activePlaybook, playbooks, project, t, tagSuggestions]);
  const tagQuery = tags.match(/[^,\s]*$/)?.[0] ?? "";

  const parsedTags = useMemo(
    () =>
      tags
        .split(/[,\s]+/)
        .map((s) => s.trim())
        .filter(Boolean),
    [tags],
  );
  const runId = liveId || preview.data?.id || apply.data?.id || "";
  const { data: run } = useRun(runId);
  const running = run?.status === "running" || preview.isPending || apply.isPending;
  const { data: logs } = useRunLogs(runId, running);

  const detail = run ?? (liveId ? undefined : preview.data);
  const tasks = detail?.tasks ?? [];
  const selected = selectedTask != null ? tasks[selectedTask] : null;
  const isProd = environment === "production";
  const canApply = Boolean(
    detail &&
    detail.mode === "preview" &&
    detail.check &&
    detail.status === "completed" &&
    !running,
  );
  const applyBlockedKey: MessageKey =
    detail?.mode === "preview" && detail.status === "failed"
      ? "deployments.applyBlockedFailed"
      : "deployments.needPreview";

  const dryCommand = useMemo(() => {
    const argv = ["ansible-playbook", activePlaybook || "<playbook>"];
    if (checkDiff) argv.push("--check", "--diff");
    if (limit.trim()) argv.push("--limit", limit.trim());
    if (parsedTags.length) argv.push("--tags", parsedTags.join(","));
    return argv.join(" ");
  }, [activePlaybook, checkDiff, limit, parsedTags]);

  const impact = useMemo(() => {
    const hostsTouched = new Set(
      tasks.filter((task) => task.status === "changed").map((t2) => t2.host),
    );
    const withDiff = tasks.filter((task) => Boolean(task.diff)).length;
    return { hosts: hostsTouched.size, diffs: withDiff };
  }, [tasks]);

  const step: 1 | 2 | 3 = detail ? (detail.mode === "apply" ? 3 : 2) : 1;

  const traceVars = selected ? varsFromTask(selected.task, selected.role, selected.diff) : [];

  return (
    <>
      <PageHeader
        title={t("deployments.title")}
        subtitle={checkDiff ? t("deployments.subtitle") : t("deployments.subtitleLive")}
        meta={
          <>
            <Chip tone="primary">{project}</Chip>
            <Chip tone={isProd ? "danger" : "muted"}>{environment}</Chip>
            <Chip tone={checkDiff ? "muted" : "danger"}>
              {checkDiff ? t("deployments.previewBadge") : t("deployments.realRunBadge")}
            </Chip>
          </>
        }
        actions={<Stepper step={step} />}
      />

      {isProd ? (
        <div className="mb-3 flex items-start gap-2 rounded-sm border border-destructive/40 bg-destructive/10 px-3 py-2 text-[12px] text-destructive">
          <span className="mt-1 inline-block size-2 shrink-0 rounded-full bg-destructive" />
          <span>{t("deployments.productionWarning")}</span>
        </div>
      ) : null}

      <Panel
        title={t("deployments.configTitle")}
        className="mb-3"
        action={
          <span className="hidden text-[11px] normal-case tracking-normal text-muted-foreground md:block">
            {checkDiff ? t("deployments.pipelineHint") : t("deployments.pipelineHintLive")}
          </span>
        }
      >
        <div className="grid min-w-0 gap-3 lg:grid-cols-[minmax(0,1.05fr)_minmax(0,0.95fr)]">
          <div className="min-w-0 space-y-3">
            <label className="block min-w-0">
              <span className="mb-1 block text-[11px] uppercase tracking-[0.12em] text-muted-foreground">
                {t("deployments.playbook")}
              </span>
              <SuggestInput
                className="h-9 text-[12.5px]"
                value={playbook}
                onChange={setPlaybook}
                groups={playbookGroups}
                showAllWhenEmpty
                maxItems={30}
                placeholder={t("deployments.playbook")}
              />
            </label>

            <div className="grid gap-3 sm:grid-cols-2">
              <label className="block min-w-0">
                <span className="mb-1 block text-[11px] uppercase tracking-[0.12em] text-muted-foreground">
                  {t("deployments.limit")}
                </span>
                <SuggestInput
                  className="h-9 text-[12.5px]"
                  value={limit}
                  onChange={setLimit}
                  groups={limitGroups}
                  showAllWhenEmpty
                  maxItems={30}
                  placeholder={t("deployments.limitPlaceholder")}
                />
              </label>
              <label className="block min-w-0">
                <span className="mb-1 block text-[11px] uppercase tracking-[0.12em] text-muted-foreground">
                  {t("deployments.tags")}
                </span>
                <SuggestInput
                  className="h-9 text-[12.5px]"
                  value={tags}
                  filterText={tagQuery}
                  onChange={setTags}
                  onPick={(next) => {
                    const kept = tags.replace(/[^,\s]*$/, "");
                    setTags(`${kept}${next}`);
                  }}
                  groups={tagGroups}
                  showAllWhenEmpty
                  maxItems={30}
                  placeholder={t("deployments.tagsPlaceholder")}
                />
              </label>
            </div>

            {tagSuggestions.length ? (
              <div className="min-w-0">
                <div className="mb-1 text-[11px] uppercase tracking-[0.12em] text-muted-foreground">
                  {t("deployments.rolesInPlaybook")}
                </div>
                <div className="flex flex-wrap gap-1.5">
                  {(activePlaybookMeta?.roles ?? []).map((role) => {
                    const short = role.includes(".") ? role.split(".").pop()! : role;
                    const on = parsedTags.includes(short) || parsedTags.includes(role);
                    return (
                      <button
                        key={role}
                        type="button"
                        onClick={() =>
                          setTags(
                            on
                              ? parsedTags.filter((x) => x !== short && x !== role).join(", ")
                              : [...parsedTags, short].join(", "),
                          )
                        }
                      >
                        <Chip tone={on ? "primary" : "muted"}>{short}</Chip>
                      </button>
                    );
                  })}
                </div>
              </div>
            ) : null}
          </div>

          <div className="min-w-0">
            <div className="mb-1 flex items-center gap-2">
              <span className="text-[11px] uppercase tracking-[0.12em] text-muted-foreground">
                {t("deployments.commandPreview")}
              </span>
              <button
                type="button"
                className="mono ml-auto rounded-sm border border-border px-1.5 py-0.5 text-[11px] text-muted-foreground hover:text-foreground"
                onClick={() => {
                  void navigator.clipboard?.writeText(dryCommand).then(() => {
                    setCopiedCmd(true);
                    window.setTimeout(() => setCopiedCmd(false), 1500);
                  });
                }}
              >
                {copiedCmd ? t("deployments.copiedCommand") : t("deployments.copyCommand")}
              </button>
            </div>
            <div className="min-w-0 overflow-hidden rounded-sm border border-border bg-surface-2/40">
              <div className="flex items-center gap-1.5 border-b border-border/70 px-2 py-1">
                <span className="inline-block size-2 rounded-full bg-destructive/70" />
                <span className="inline-block size-2 rounded-full bg-warning/70" />
                <span className="inline-block size-2 rounded-full bg-success/70" />
                <span className="mono ml-2 text-[10.5px] uppercase tracking-[0.12em] text-muted-foreground">
                  {checkDiff ? "dry-run" : "run"}
                </span>
              </div>
              <pre className="mono max-h-40 overflow-auto whitespace-pre-wrap break-all px-3 py-2 text-[12px] leading-5 text-foreground/90">
                <span className="text-primary">$ </span>
                {dryCommand}
              </pre>
            </div>

            <div className="mt-3 flex flex-wrap items-center gap-2">
              <button
                className="inline-flex h-9 items-center gap-2 rounded-sm bg-primary px-3.5 text-[12.5px] font-medium text-primary-foreground transition-opacity hover:opacity-90 disabled:opacity-50"
                disabled={!activePlaybook || running}
                onClick={() => {
                  if (!checkDiff) {
                    const ok = window.confirm(
                      isProd
                        ? t("deployments.confirmRealRunProd", { project, playbook: activePlaybook })
                        : t("deployments.confirmRealRun", {
                            environment,
                            playbook: activePlaybook,
                          }),
                    );
                    if (!ok) return;
                  }
                  setSelectedTask(null);
                  preview.mutate(
                    {
                      project,
                      playbook: activePlaybook,
                      check: checkDiff,
                      diff: checkDiff,
                      limit: limit.trim() || null,
                      tags: parsedTags,
                    },
                    { onSuccess: (created) => setLiveId(created.id) },
                  );
                }}
              >
                {running && (preview.isPending || run?.mode === "preview") ? (
                  <Loader2 className="size-3.5 animate-spin" />
                ) : null}
                {running && (preview.isPending || run?.mode === "preview")
                  ? t("deployments.runningPreview")
                  : checkDiff
                    ? t("deployments.runPreview")
                    : t("deployments.runLive")}
              </button>
              <button
                className={
                  isProd
                    ? "inline-flex h-9 items-center gap-2 rounded-sm border border-destructive/50 bg-destructive/10 px-3.5 text-[12.5px] font-medium text-destructive disabled:opacity-40"
                    : "inline-flex h-9 items-center gap-2 rounded-sm border border-border px-3.5 text-[12.5px] hover:bg-surface-2 disabled:opacity-40"
                }
                disabled={!canApply}
                onClick={() => {
                  if (!detail) return;
                  const ok = window.confirm(
                    isProd
                      ? `PRODUCTION apply for ${project}?\n\nPlaybook: ${detail.playbook}\nPreview: ${detail.id.slice(0, 8)}\n\nRequires Admin. This runs ansible-playbook WITHOUT --check.`
                      : `Apply preview ${detail.id.slice(0, 8)} to ${environment}?\n\nPlaybook: ${detail.playbook}`,
                  );
                  if (ok)
                    apply.mutate(detail.id, { onSuccess: (created) => setLiveId(created.id) });
                }}
              >
                {apply.isPending || (running && run?.mode === "apply") ? (
                  <Loader2 className="size-3.5 animate-spin" />
                ) : null}
                {apply.isPending || (running && run?.mode === "apply")
                  ? t("deployments.applying")
                  : isProd
                    ? t("deployments.applyProduction")
                    : t("deployments.apply")}
              </button>
              <span className="text-[11.5px] text-muted-foreground">
                {canApply ? t("deployments.applyHint") : t(applyBlockedKey)}
              </span>
            </div>
          </div>
        </div>

        {preview.isError ? (
          <p className="mt-2 text-[12px] text-destructive">
            {t("deployments.previewFailed")} {formatApiError(preview.error)}
          </p>
        ) : null}
        {apply.isError ? (
          <p className="mt-2 text-[12px] text-destructive">
            {t("deployments.applyFailed")} {formatApiError(apply.error)}
          </p>
        ) : null}
        {apply.data ? (
          <p className="mt-2 text-[12px] text-muted-foreground">
            <Link
              to="/runs/$runId"
              params={{ runId: apply.data.id }}
              className="text-primary hover:underline"
            >
              apply {apply.data.id.slice(0, 8)} → {apply.data.status}
            </Link>
          </p>
        ) : null}
      </Panel>

      {runId && (running || logs?.stdout || logs?.stderr) ? (
        <Panel
          title={
            <span className="inline-flex items-center gap-2 normal-case tracking-normal">
              {running ? <Loader2 className="size-3.5 animate-spin text-primary" /> : null}
              {t("deployments.liveLog")}
            </span>
          }
          className="mb-3"
          action={
            <Link
              to="/runs/$runId"
              params={{ runId }}
              className="text-[11.5px] text-primary hover:underline"
            >
              {t("deployments.openInHistory")}
            </Link>
          }
        >
          <pre className="mono max-h-64 overflow-auto whitespace-pre-wrap break-all text-[12px] leading-5 text-foreground/90">
            {[logs?.stdout, logs?.stderr].filter(Boolean).join("\n") ||
              t("deployments.liveWaiting")}
          </pre>
        </Panel>
      ) : null}

      {!detail || running ? (
        running ? null : (
          <Panel title={t("deployments.checkDiff")}>
            <div className="flex flex-col items-center justify-center rounded-sm border border-dashed border-border px-6 py-12 text-center">
              <p className="text-[13px] font-medium">{t("deployments.emptyTitle")}</p>
              <p className="mt-1 max-w-md text-[12.5px] text-muted-foreground">
                {checkDiff ? t("deployments.emptyHint") : t("deployments.emptyHintLive")}{" "}
                <span className="mono">
                  {checkDiff ? "ansible-playbook --check --diff" : "ansible-playbook"}
                </span>
                .
              </p>
            </div>
          </Panel>
        )
      ) : (
        <div className="grid min-w-0 gap-3">
          <Panel
            title={
              <span className="flex flex-wrap items-center gap-2 normal-case tracking-normal">
                <span className="mono">{detail.id.slice(0, 8)}</span>
                <RunModeChip mode={detail.mode} />
                <RunStatusChip status={detail.status} />
              </span>
            }
            action={
              <Link
                to="/runs/$runId"
                params={{ runId: detail.id }}
                className="text-[11.5px] text-primary hover:underline"
              >
                {t("deployments.openInHistory")}
              </Link>
            }
          >
            <div className="grid gap-3 lg:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
              <div className="min-w-0">
                <RunSummaryTiles summary={detail.summary} />
                <div className="mt-2 grid grid-cols-2 gap-2">
                  <div className="rounded-sm border border-border bg-surface-2/40 px-2.5 py-2">
                    <div className="text-[10.5px] uppercase tracking-[0.12em] text-muted-foreground">
                      {t("deployments.hostsTouched")}
                    </div>
                    <div className="mono mt-0.5 text-[18px] font-semibold leading-6 text-changed">
                      {impact.hosts}
                    </div>
                  </div>
                  <div className="rounded-sm border border-border bg-surface-2/40 px-2.5 py-2">
                    <div className="text-[10.5px] uppercase tracking-[0.12em] text-muted-foreground">
                      {t("deployments.tasksWithDiff")}
                    </div>
                    <div className="mono mt-0.5 text-[18px] font-semibold leading-6 text-primary">
                      {impact.diffs}
                    </div>
                  </div>
                </div>
              </div>
              <div className="min-w-0">
                <KeyVal k={t("deployments.playbook")} v={detail.playbook} />
                <KeyVal k={t("deployments.limit")} v={detail.limit ?? "—"} />
                <KeyVal
                  k={t("deployments.tags")}
                  v={detail.tags?.length ? detail.tags.join(", ") : "—"}
                />
                <KeyVal k={t("deployments.inventory")} v={detail.inventory} />
                <KeyVal k={t("deployments.git")} v={detail.git_commit ?? "—"} />
                <KeyVal
                  k={t("deployments.command")}
                  v={<span className="break-all">{detail.argv.join(" ")}</span>}
                />
              </div>
            </div>
            {detail.error ? (
              <p className="mt-2 text-[12px] text-destructive">{detail.error}</p>
            ) : null}
          </Panel>

          <div className="grid min-w-0 gap-3 xl:grid-cols-[minmax(0,0.95fr)_minmax(0,1.05fr)]">
            <Panel title={t("deployments.tasksTitle")} bodyClassName="p-0">
              <TaskExplorer
                tasks={tasks}
                selectedIndex={selectedTask}
                onSelect={setSelectedTask}
                emptyState={
                  <>
                    {t("run.noTaskResults")}{" "}
                    <Link to="/runs/$runId" params={{ runId: detail.id }} className="text-primary">
                      {t("run.logs")} →
                    </Link>
                  </>
                }
              />
            </Panel>

            <Panel
              title={t("deployments.reviewTitle")}
              action={
                selected ? (
                  <button
                    type="button"
                    onClick={() => setSelectedTask(null)}
                    className="text-[11px] normal-case tracking-normal text-muted-foreground hover:text-foreground"
                  >
                    {t("deployments.resetSelection")}
                  </button>
                ) : null
              }
            >
              {!selected ? (
                <p className="text-[12px] text-muted-foreground">{t("deployments.selectTask")}</p>
              ) : (
                <>
                  <div className="mb-3">
                    <KeyVal k={t("deployments.colHost")} v={selected.host} />
                    <KeyVal
                      k={t("deployments.colTask")}
                      v={<span className="break-words">{selected.task}</span>}
                    />
                    <KeyVal k={t("deployments.colRole")} v={selected.role ?? "—"} />
                  </div>
                  <DiffView diff={selected.diff} />
                  {traceVars.length ? (
                    <div className="mt-3">
                      <div className="mb-1.5 text-[11px] uppercase tracking-[0.12em] text-muted-foreground">
                        {t("deployments.traceHint")}
                      </div>
                      <div className="flex flex-wrap gap-1.5">
                        {traceVars.map((name) => (
                          <Link
                            key={name}
                            to="/variables"
                            search={{ name, host: selected.host }}
                            className="mono rounded-sm border border-primary/40 bg-primary/10 px-1.5 py-0.5 text-[11px] text-primary hover:bg-primary/20"
                          >
                            {name}
                          </Link>
                        ))}
                      </div>
                    </div>
                  ) : null}
                </>
              )}
            </Panel>
          </div>
        </div>
      )}
    </>
  );
}

function Stepper({ step }: { step: 1 | 2 | 3 }) {
  const t = useT();
  const steps = [
    t("deployments.stepConfigure"),
    t("deployments.stepPreview"),
    t("deployments.stepApply"),
  ];
  return (
    <div className="flex items-center gap-1.5">
      {steps.map((label, i) => {
        const index = (i + 1) as 1 | 2 | 3;
        const done = index < step;
        const active = index === step;
        return (
          <div key={label} className="flex items-center gap-1.5">
            <span
              className={cn(
                "mono inline-flex items-center gap-1.5 rounded-sm border px-2 py-1 text-[11px]",
                active
                  ? "border-primary/50 bg-primary/10 text-primary"
                  : done
                    ? "border-success/40 bg-success/10 text-success"
                    : "border-border text-muted-foreground",
              )}
            >
              <span
                className={cn(
                  "inline-block size-1.5 rounded-full",
                  active ? "bg-primary" : done ? "bg-success" : "bg-skipped",
                )}
              />
              {label}
            </span>
            {i < steps.length - 1 ? <span className="h-px w-3 bg-border" /> : null}
          </div>
        );
      })}
    </div>
  );
}

function varsFromTask(task: string, role: string | null, diff: string | null): string[] {
  const text = `${task}\n${role ?? ""}\n${diff ?? ""}`;
  const found = [...text.matchAll(/\b([a-z][a-z0-9]{1,24}_[a-z0-9_]{2,40})\b/g)]
    .map((m) => m[1])
    .filter((name): name is string => Boolean(name));
  const skip = new Set([
    "ansible_host",
    "ansible_user",
    "ansible_become",
    "ansible_os_family",
    "inventory_hostname",
    "group_names",
  ]);
  return [
    ...new Set(found.filter((name) => !name.startsWith("ansible_") && !skip.has(name))),
  ].slice(0, 8);
}

function formatApiError(error: unknown): string {
  if (error && typeof error === "object" && "body" in error) {
    const body = (error as { body?: unknown }).body;
    if (body && typeof body === "object" && body !== null && "detail" in body) {
      return String((body as { detail: unknown }).detail);
    }
  }
  if (error instanceof Error) return error.message;
  return "unknown error";
}
