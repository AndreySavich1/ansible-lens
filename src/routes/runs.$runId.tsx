import { useMemo, useState } from "react";
import { createFileRoute, Link } from "@tanstack/react-router";
import { useQuery } from "@tanstack/react-query";
import { Chip, KeyVal, PageHeader, Panel, StatusDot } from "@/components/primitives";
import {
  DiffView,
  RunModeChip,
  RunStatusChip,
  RunSummaryTiles,
  TaskExplorer,
} from "@/components/run-view";
import { apiGet } from "@/lib/api/client";
import { useRun } from "@/lib/api/hooks";
import { useT } from "@/lib/i18n";

export const Route = createFileRoute("/runs/$runId")({
  head: ({ params }) => ({
    meta: [{ title: `Run ${params.runId} — Ansible Lens` }],
  }),
  component: RunDetailPage,
});

function RunDetailPage() {
  const { runId } = Route.useParams();
  const { data: run, isLoading, error } = useRun(runId);
  const t = useT();
  const [selectedTask, setSelectedTask] = useState<number | null>(null);
  const logs = useQuery({
    queryKey: ["runs", runId, "logs"],
    queryFn: () =>
      apiGet<{ id: string; stdout: string; stderr: string }>(`/api/runs/${runId}/logs`),
    enabled: Boolean(runId),
    refetchInterval: run?.status === "running" ? 1000 : false,
  });

  const tasks = run?.tasks ?? [];
  const selected = selectedTask != null ? tasks[selectedTask] : null;

  const impact = useMemo(() => {
    const hostsTouched = new Set(
      tasks.filter((task) => task.status === "changed").map((t2) => t2.host),
    );
    const withDiff = tasks.filter((task) => Boolean(task.diff)).length;
    return { hosts: hostsTouched.size, diffs: withDiff };
  }, [tasks]);

  const traceVars = selected ? varsFromTask(selected.task, selected.role, selected.diff) : [];

  if (isLoading) return <div className="text-[12px] text-muted-foreground">{t("run.loading")}</div>;
  if (error || !run) return <div className="text-[12px] text-destructive">{t("run.notFound")}</div>;

  return (
    <>
      <PageHeader
        title={`Run ${run.id.slice(0, 8)}`}
        subtitle={run.playbook}
        meta={
          <>
            <Chip tone="primary">{run.project}</Chip>
            <RunModeChip mode={run.mode} />
            <RunStatusChip status={run.status} />
          </>
        }
        actions={
          <div className="flex items-center gap-3">
            <Link to="/runs" className="text-[12px] text-primary">
              {t("run.backToHistory")}
            </Link>
            <Link
              to="/deployments"
              search={{ playbook: run.playbook }}
              className="text-[12px] text-primary"
            >
              {t("run.backToDeployments")}
            </Link>
          </div>
        }
      />

      <div className="mb-3 grid min-w-0 gap-3">
        <Panel
          title={
            <span className="flex flex-wrap items-center gap-2 normal-case tracking-normal">
              <span className="mono">{run.id.slice(0, 8)}</span>
              <RunModeChip mode={run.mode} />
              <RunStatusChip status={run.status} />
            </span>
          }
          action={
            <Link
              to="/deployments"
              search={{ playbook: run.playbook }}
              className="text-[11.5px] text-primary hover:underline"
            >
              {t("run.backToDeployments")}
            </Link>
          }
        >
          <div className="grid gap-3 lg:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
            <div className="min-w-0">
              <RunSummaryTiles summary={run.summary} />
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
              <KeyVal k={t("run.inventory")} v={run.inventory} />
              <KeyVal k={t("deployments.limit")} v={run.limit ?? "—"} />
              <KeyVal k={t("deployments.tags")} v={run.tags?.length ? run.tags.join(", ") : "—"} />
              <KeyVal k={t("run.gitCommit")} v={run.git_commit ?? "—"} />
              <KeyVal
                k={t("run.duration")}
                v={run.duration_ms != null ? `${run.duration_ms} ms` : "—"}
              />
              <KeyVal k={t("run.returnCode")} v={String(run.returncode ?? "—")} />
              <KeyVal
                k={t("run.command")}
                v={<span className="break-all">{run.argv.join(" ")}</span>}
              />
              {run.preview_of ? <KeyVal k={t("run.previewOf")} v={run.preview_of} /> : null}
            </div>
          </div>
          {run.error ? <p className="mt-2 text-[12px] text-destructive">{run.error}</p> : null}
        </Panel>

        <Panel title={t("run.hosts")} bodyClassName="p-0">
          {(run.hosts ?? []).map((h) => (
            <div
              key={h.host}
              className="mono flex items-center gap-2 border-b border-border/60 px-3 py-1.5 text-[12px] last:border-0"
            >
              <StatusDot status={h.status} />
              {h.host}
              <span className="ml-auto text-muted-foreground">
                ok:{h.ok} c:{h.changed} f:{h.failed}
              </span>
            </div>
          ))}
          {(run.hosts?.length ?? 0) === 0 ? (
            <div className="px-3 py-2 text-[12px] text-muted-foreground">
              {t("run.noHostResults")}
            </div>
          ) : null}
        </Panel>
      </div>

      <div className="grid min-w-0 gap-3 xl:grid-cols-[minmax(0,0.95fr)_minmax(0,1.05fr)]">
        <Panel title={t("run.tasks")} bodyClassName="p-0">
          <TaskExplorer
            tasks={tasks}
            selectedIndex={selectedTask}
            onSelect={setSelectedTask}
            emptyState={t("run.noTaskResults")}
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

      <Panel title={t("run.logs")} className="mt-3" bodyClassName="p-0">
        <div className="flex items-center gap-1.5 border-b border-border/70 px-2 py-1">
          <span className="inline-block size-2 rounded-full bg-destructive/70" />
          <span className="inline-block size-2 rounded-full bg-warning/70" />
          <span className="inline-block size-2 rounded-full bg-success/70" />
          <span className="mono ml-2 text-[10.5px] uppercase tracking-[0.12em] text-muted-foreground">
            stdout / stderr
          </span>
        </div>
        <pre className="mono max-h-[420px] overflow-auto p-3 text-[11px] leading-5">
          {(logs.data?.stdout || "") +
            (logs.data?.stderr ? `\n--- stderr ---\n${logs.data.stderr}` : "") || t("run.noLogs")}
        </pre>
      </Panel>

      <Panel title={t("run.snapshot")} className="mt-3">
        <pre className="mono max-h-[240px] overflow-auto text-[11.5px] leading-5">
          {JSON.stringify(run.snapshot, null, 2)}
        </pre>
      </Panel>
    </>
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
