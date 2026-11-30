import { useMemo, useState } from "react";
import { createFileRoute, Link, useNavigate } from "@tanstack/react-router";
import { Chip, PageHeader, Panel } from "@/components/primitives";
import { RunModeChip, RunStatusChip } from "@/components/run-view";
import { useAppState } from "@/lib/app-state";
import { useRuns } from "@/lib/api/hooks";
import { useT } from "@/lib/i18n";
import { cn } from "@/lib/utils";

export const Route = createFileRoute("/runs/")({
  head: () => ({
    meta: [{ title: "Runs — Ansible Lens" }],
  }),
  component: RunsPage,
});

function RunsPage() {
  const { project } = useAppState();
  const { data: runs = [], isLoading, error } = useRuns(project);
  const t = useT();
  const navigate = useNavigate();
  const [mode, setMode] = useState<"all" | "preview" | "apply">("all");
  const [query, setQuery] = useState("");

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    return runs.filter((r) => {
      if (mode !== "all" && r.mode !== mode) return false;
      if (!q) return true;
      return r.id.toLowerCase().includes(q) || r.playbook.toLowerCase().includes(q);
    });
  }, [runs, mode, query]);

  const modeChips: Array<"all" | "preview" | "apply"> = ["all", "preview", "apply"];

  return (
    <>
      <PageHeader
        title={t("runs.title")}
        subtitle={t("runs.subtitle")}
        meta={<Chip tone="primary">{project}</Chip>}
      />

      <Panel bodyClassName="p-0">
        <div className="flex flex-wrap items-center gap-2 border-b border-border/60 p-2">
          <div className="flex flex-wrap gap-1">
            {modeChips.map((key) => (
              <button key={key} type="button" onClick={() => setMode(key)}>
                <Chip
                  tone={mode === key ? "primary" : "muted"}
                  className={cn(mode === key && "ring-1 ring-inset ring-current/30")}
                >
                  {key === "all"
                    ? t("runs.filterAll")
                    : key === "preview"
                      ? t("runs.filterPreview")
                      : t("runs.filterApply")}
                </Chip>
              </button>
            ))}
          </div>
          <input
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder={t("runs.searchPlaceholder")}
            spellCheck={false}
            autoComplete="off"
            className="mono h-7 min-w-0 flex-1 rounded-sm border border-border bg-background px-2 text-[12px] outline-none focus:border-primary/60"
          />
          <span className="mono text-[11px] text-muted-foreground">
            {t("runs.countLabel", { shown: filtered.length, total: runs.length })}
          </span>
        </div>

        {isLoading ? (
          <div className="p-3 text-[12px] text-muted-foreground">{t("runs.loading")}</div>
        ) : error ? (
          <div className="p-3 text-[12px] text-destructive">{t("runs.failed")}</div>
        ) : runs.length === 0 ? (
          <div className="p-3 text-[12px] text-muted-foreground">{t("runs.empty")}</div>
        ) : filtered.length === 0 ? (
          <div className="p-3 text-[12px] text-muted-foreground">{t("run.noTaskMatch")}</div>
        ) : (
          <>
            <div className="hidden md:block">
              <table className="w-full text-[12.5px]">
                <thead>
                  <tr className="border-b border-border text-[10.5px] uppercase tracking-[0.12em] text-muted-foreground">
                    <th className="px-3 py-2 text-left font-medium">{t("runs.colRun")}</th>
                    <th className="px-3 py-2 text-left font-medium">{t("runs.colMode")}</th>
                    <th className="px-3 py-2 text-left font-medium">{t("runs.colPlaybook")}</th>
                    <th className="px-3 py-2 text-left font-medium">{t("runs.colStatus")}</th>
                    <th className="px-3 py-2 text-right font-medium">{t("runs.colChanged")}</th>
                    <th className="px-3 py-2 text-right font-medium">{t("runs.duration")}</th>
                    <th className="px-3 py-2 text-right font-medium">{t("runs.colWhen")}</th>
                  </tr>
                </thead>
                <tbody>
                  {filtered.map((r) => (
                    <tr
                      key={r.id}
                      className="cursor-pointer border-b border-border/60 last:border-0 hover:bg-surface-2/60"
                      onClick={() => navigate({ to: "/runs/$runId", params: { runId: r.id } })}
                    >
                      <td className="px-3 py-2">
                        <Link
                          to="/runs/$runId"
                          params={{ runId: r.id }}
                          className="mono flex items-center gap-2"
                          onClick={(e) => e.stopPropagation()}
                        >
                          {r.id.slice(0, 8)}
                        </Link>
                      </td>
                      <td className="px-3 py-2">
                        <RunModeChip mode={r.mode} />
                      </td>
                      <td className="mono px-3 py-2 text-[11.5px] text-muted-foreground">
                        {r.playbook}
                      </td>
                      <td className="px-3 py-2">
                        <RunStatusChip status={r.status} />
                      </td>
                      <td className="mono px-3 py-2 text-right">{r.summary.changed ?? 0}</td>
                      <td className="mono px-3 py-2 text-right text-[11.5px] text-muted-foreground">
                        {r.duration_ms != null ? `${r.duration_ms} ms` : "—"}
                      </td>
                      <td className="mono px-3 py-2 text-right text-[11.5px] text-muted-foreground">
                        {new Date(r.started_at).toLocaleString()}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            <ul className="md:hidden">
              {filtered.map((r) => (
                <li key={r.id}>
                  <button
                    type="button"
                    onClick={() => navigate({ to: "/runs/$runId", params: { runId: r.id } })}
                    className="flex w-full flex-col gap-1.5 border-b border-border/60 px-3 py-2.5 text-left hover:bg-surface-2/60"
                  >
                    <div className="flex items-center gap-2">
                      <span className="mono text-[12.5px]">{r.id.slice(0, 8)}</span>
                      <RunModeChip mode={r.mode} />
                      <span className="ml-auto">
                        <RunStatusChip status={r.status} />
                      </span>
                    </div>
                    <div className="mono truncate text-[11.5px] text-muted-foreground">
                      {r.playbook}
                    </div>
                    <div className="flex items-center gap-2 text-[11px] text-muted-foreground">
                      <span>
                        {t("runs.colChanged")}: {r.summary.changed ?? 0}
                      </span>
                      <span className="ml-auto">{new Date(r.started_at).toLocaleString()}</span>
                    </div>
                  </button>
                </li>
              ))}
            </ul>
          </>
        )}
      </Panel>
    </>
  );
}
