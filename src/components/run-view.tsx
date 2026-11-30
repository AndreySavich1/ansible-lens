import { useMemo, useState } from "react";
import { Chip, StatusDot } from "@/components/primitives";
import { useT } from "@/lib/i18n";
import { cn } from "@/lib/utils";

export type RunTask = {
  host: string;
  role: string | null;
  task: string;
  action?: string | null;
  status: string;
  diff: string | null;
};

export type RunSummaryCounts = {
  ok?: number;
  changed?: number;
  failed?: number;
  skipped?: number;
  unreachable?: number;
};

export function taskTone(status: string): "success" | "warning" | "danger" | "muted" {
  if (status === "changed") return "warning";
  if (status === "failed" || status === "unreachable") return "danger";
  if (status === "ok") return "success";
  return "muted";
}

const accentByStatus: Record<string, string> = {
  ok: "bg-success",
  changed: "bg-changed",
  failed: "bg-destructive",
  unreachable: "bg-destructive",
};

/** Compact metric tiles for a run summary (ok / changed / failed / skipped). */
export function RunSummaryTiles({
  summary,
  className,
}: {
  summary: RunSummaryCounts;
  className?: string;
}) {
  const t = useT();
  const items = [
    {
      key: "ok",
      label: t("deployments.ok"),
      value: summary.ok ?? 0,
      tone: "text-success",
      bar: "bg-success",
    },
    {
      key: "changed",
      label: t("deployments.changed"),
      value: summary.changed ?? 0,
      tone: "text-changed",
      bar: "bg-changed",
    },
    {
      key: "failed",
      label: t("deployments.failed"),
      value: (summary.failed ?? 0) + (summary.unreachable ?? 0),
      tone: "text-destructive",
      bar: "bg-destructive",
    },
    {
      key: "skipped",
      label: t("deployments.skipped"),
      value: summary.skipped ?? 0,
      tone: "text-muted-foreground",
      bar: "bg-skipped",
    },
  ];
  const total = items.reduce((acc, i) => acc + i.value, 0) || 1;

  return (
    <div className={cn("min-w-0", className)}>
      <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
        {items.map((item) => (
          <div
            key={item.key}
            className="rounded-sm border border-border bg-surface-2/40 px-2.5 py-2"
          >
            <div className="flex items-center gap-1.5 text-[10.5px] uppercase tracking-[0.12em] text-muted-foreground">
              <span className={cn("inline-block size-1.5 rounded-full", item.bar)} />
              {item.label}
            </div>
            <div className={cn("mono mt-0.5 text-[20px] font-semibold leading-6", item.tone)}>
              {item.value}
            </div>
          </div>
        ))}
      </div>
      <div className="mt-2 flex h-1 w-full overflow-hidden rounded-full bg-border">
        {items.map((item) =>
          item.value ? (
            <span
              key={item.key}
              className={item.bar}
              style={{ width: `${(item.value / total) * 100}%` }}
            />
          ) : null,
        )}
      </div>
    </div>
  );
}

/** Filterable, mobile-friendly task list with selection. */
export function TaskExplorer({
  tasks,
  selectedIndex,
  onSelect,
  emptyState,
}: {
  tasks: RunTask[];
  selectedIndex: number | null;
  onSelect: (index: number) => void;
  emptyState?: React.ReactNode;
}) {
  const t = useT();
  const [status, setStatus] = useState<string>("all");
  const [query, setQuery] = useState("");

  const counts = useMemo(() => {
    const map: Record<string, number> = { all: tasks.length };
    for (const task of tasks) map[task.status] = (map[task.status] ?? 0) + 1;
    return map;
  }, [tasks]);

  const indexed = useMemo(() => tasks.map((task, index) => ({ task, index })), [tasks]);

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    return indexed.filter(({ task }) => {
      if (status !== "all" && task.status !== status) return false;
      if (!q) return true;
      return (
        task.host.toLowerCase().includes(q) ||
        task.task.toLowerCase().includes(q) ||
        (task.role ?? "").toLowerCase().includes(q)
      );
    });
  }, [indexed, status, query]);

  const chips = ["all", "changed", "failed", "ok", "skipped"].filter(
    (key) => key === "all" || (counts[key] ?? 0) > 0,
  );

  return (
    <div className="min-w-0">
      <div className="flex flex-wrap items-center gap-2 border-b border-border/60 p-2">
        <div className="flex flex-wrap gap-1">
          {chips.map((key) => (
            <button key={key} type="button" onClick={() => setStatus(key)}>
              <Chip
                tone={status === key ? (key === "all" ? "primary" : taskTone(key)) : "muted"}
                className={cn(status === key && "ring-1 ring-inset ring-current/30")}
              >
                {key === "all" ? t("run.filterAll") : key} {counts[key] ?? 0}
              </Chip>
            </button>
          ))}
        </div>
        <input
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder={t("run.filterTasks")}
          spellCheck={false}
          autoComplete="off"
          className="mono h-7 min-w-0 flex-1 rounded-sm border border-border bg-background px-2 text-[12px] outline-none focus:border-primary/60"
        />
      </div>

      {filtered.length === 0 ? (
        <div className="px-3 py-3 text-[12px] text-muted-foreground">
          {tasks.length === 0 ? (emptyState ?? t("run.noTaskResults")) : t("run.noTaskMatch")}
        </div>
      ) : (
        <ul className="max-h-[62vh] overflow-auto">
          {filtered.map(({ task, index }) => {
            const active = selectedIndex === index;
            return (
              <li key={`${task.host}-${task.task}-${index}`}>
                <button
                  type="button"
                  onClick={() => onSelect(index)}
                  className={cn(
                    "relative flex w-full min-w-0 items-start gap-2 border-b border-border/60 py-2 pl-4 pr-3 text-left hover:bg-surface-2/60",
                    active && "bg-surface-2",
                  )}
                >
                  <span
                    className={cn(
                      "absolute left-0 top-0 h-full w-0.5",
                      accentByStatus[task.status] ?? "bg-skipped",
                      !active && "opacity-60",
                    )}
                  />
                  <div className="min-w-0 flex-1">
                    <div className="flex min-w-0 items-center gap-2">
                      <span className="mono truncate text-[12px] text-muted-foreground">
                        {task.host}
                      </span>
                      {task.diff ? (
                        <span className="mono shrink-0 text-[10px] text-primary">diff</span>
                      ) : null}
                    </div>
                    <div className="mt-0.5 break-words text-[12.5px] leading-4">{task.task}</div>
                    {task.role ? (
                      <div className="mono mt-0.5 truncate text-[11px] text-muted-foreground">
                        {task.role}
                      </div>
                    ) : null}
                  </div>
                  <Chip tone={taskTone(task.status)} className="shrink-0">
                    {task.status}
                  </Chip>
                </button>
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
}

function diffLineClass(line: string): string {
  if (line.startsWith("+++") || line.startsWith("---")) return "text-muted-foreground";
  if (line.startsWith("@@")) return "bg-primary/10 text-primary";
  if (line.startsWith("+")) return "bg-success/10 text-success";
  if (line.startsWith("-")) return "bg-destructive/10 text-destructive";
  return "text-foreground/85";
}

/** Colorised unified-diff renderer with wrap toggle and copy. */
export function DiffView({ diff, className }: { diff: string | null; className?: string }) {
  const t = useT();
  const [wrap, setWrap] = useState(true);
  const [copied, setCopied] = useState(false);

  const lines = useMemo(() => (diff ? diff.replace(/\n$/, "").split("\n") : []), [diff]);
  const stats = useMemo(() => {
    let added = 0;
    let removed = 0;
    for (const line of lines) {
      if (line.startsWith("+") && !line.startsWith("+++")) added += 1;
      else if (line.startsWith("-") && !line.startsWith("---")) removed += 1;
    }
    return { added, removed };
  }, [lines]);

  if (!diff) {
    return (
      <p className={cn("text-[12px] text-muted-foreground", className)}>
        {t("deployments.noDiff")}
      </p>
    );
  }

  return (
    <div className={cn("min-w-0 overflow-hidden rounded-sm border border-border", className)}>
      <div className="flex flex-wrap items-center gap-2 border-b border-border bg-surface-2/50 px-2 py-1.5">
        <Chip tone="success">+{stats.added}</Chip>
        <Chip tone="danger">-{stats.removed}</Chip>
        <div className="ml-auto flex items-center gap-1">
          <button
            type="button"
            onClick={() => setWrap((w) => !w)}
            className="mono rounded-sm border border-border px-1.5 py-0.5 text-[11px] text-muted-foreground hover:text-foreground"
          >
            {wrap ? t("diff.nowrap") : t("diff.wrap")}
          </button>
          <button
            type="button"
            onClick={() => {
              void navigator.clipboard?.writeText(diff).then(() => {
                setCopied(true);
                window.setTimeout(() => setCopied(false), 1500);
              });
            }}
            className="mono rounded-sm border border-border px-1.5 py-0.5 text-[11px] text-muted-foreground hover:text-foreground"
          >
            {copied ? t("diff.copied") : t("diff.copy")}
          </button>
        </div>
      </div>
      <div className="max-h-[52vh] overflow-auto bg-background">
        <table className="w-full border-collapse">
          <tbody>
            {lines.map((line, idx) => (
              <tr key={idx} className={diffLineClass(line)}>
                <td className="mono w-9 select-none border-r border-border/60 px-1.5 py-px text-right align-top text-[10.5px] text-muted-foreground">
                  {idx + 1}
                </td>
                <td
                  className={cn(
                    "mono px-2 py-px text-[11.5px] leading-[1.45]",
                    wrap ? "whitespace-pre-wrap break-all" : "whitespace-pre",
                  )}
                >
                  {line || " "}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

export function RunModeChip({ mode }: { mode: string }) {
  return <Chip tone={mode === "apply" ? "warning" : "primary"}>{mode}</Chip>;
}

export function RunStatusChip({ status }: { status: string }) {
  return (
    <span className="inline-flex items-center gap-1.5">
      <StatusDot status={status} />
      <Chip tone={status === "completed" ? "success" : status === "running" ? "primary" : "danger"}>
        {status}
      </Chip>
    </span>
  );
}
