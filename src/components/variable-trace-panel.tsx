import { useMemo, useState } from "react";
import { Link } from "@tanstack/react-router";
import { ChevronDown, ChevronRight } from "lucide-react";
import { Chip } from "@/components/primitives";
import { useT } from "@/lib/i18n";
import type { VariableTrace } from "@/lib/types";
import { cn } from "@/lib/utils";

function formatValue(value: unknown): string {
  if (value === null || value === undefined) return "—";
  if (typeof value === "string") {
    if (value.length === 0) return '""';
    return value;
  }
  if (typeof value === "boolean" || typeof value === "number") return String(value);
  try {
    return JSON.stringify(value, null, 2);
  } catch {
    return String(value);
  }
}

const scopeTone: Record<string, string> = {
  "role-default": "bg-skipped",
  all: "bg-muted-foreground",
  group: "bg-primary",
  service: "bg-changed",
  host: "bg-success",
};

function ValueBlock({
  value,
  className,
  muted = false,
}: {
  value: unknown;
  className?: string;
  muted?: boolean;
}) {
  return (
    <pre
      className={cn(
        "mono mt-1.5 max-w-full overflow-x-auto whitespace-pre-wrap break-all rounded-sm border border-border/60 bg-background px-2 py-1.5 text-[12.5px] leading-5",
        muted && "text-muted-foreground",
        className,
      )}
    >
      {formatValue(value)}
    </pre>
  );
}

function SourceLine({ source, line }: { source: string; line?: number | null }) {
  const t = useT();
  if (!source) return null;
  return (
    <div className="mt-1 flex min-w-0 flex-wrap items-center gap-2">
      <div className="mono min-w-0 flex-1 break-all text-[11px] text-muted-foreground">
        {source}
        {line ? `:${line}` : ""}
      </div>
      <Link
        to="/repository"
        search={{ file: source, line: line ?? 0 }}
        className="shrink-0 text-[11px] text-primary hover:underline"
      >
        {t("variables.openSource")}
      </Link>
    </div>
  );
}

export function VariableTracePanel({
  trace,
  className,
}: {
  trace: VariableTrace;
  className?: string;
}) {
  const t = useT();
  const [showOverridden, setShowOverridden] = useState(false);
  const [copied, setCopied] = useState(false);

  const winnerIdx = useMemo(() => {
    const idx = trace.chain.findIndex((layer) => layer.effective);
    return idx >= 0 ? idx : trace.chain.length - 1;
  }, [trace.chain]);

  const winner = trace.chain[winnerIdx];
  const overriddenCount = trace.chain.filter((layer) => !layer.effective).length;

  const winnerSource = winner
    ? `${winner.source}${winner.line ? `:${winner.line}` : ""}`
    : trace.source.file
      ? `${trace.source.file}${trace.source.line ? `:${trace.source.line}` : ""}`
      : "—";

  return (
    <div className={cn("min-w-0 max-w-full overflow-hidden", className)}>
      <div className="min-w-0 rounded-sm border border-primary/40 bg-primary/5 px-3 py-2.5">
        <div className="flex flex-wrap items-center gap-2">
          <span className="text-[10.5px] font-semibold uppercase tracking-[0.12em] text-primary">
            {t("variables.effectiveTitle")}
          </span>
          {trace.is_secret ? <Chip tone="danger">{t("variables.secret")}</Chip> : null}
          <Chip tone="primary">
            {winner?.scope_label || winner?.scope || trace.source.scope || "—"}
          </Chip>
          <button
            type="button"
            onClick={() => {
              void navigator.clipboard?.writeText(formatValue(trace.effectiveValue)).then(() => {
                setCopied(true);
                window.setTimeout(() => setCopied(false), 1500);
              });
            }}
            className="mono ml-auto rounded-sm border border-border px-1.5 py-0.5 text-[11px] text-muted-foreground hover:text-foreground"
          >
            {copied ? t("diff.copied") : t("diff.copy")}
          </button>
        </div>
        <ValueBlock value={trace.effectiveValue} className="border-primary/30" />
        <div className="mono mt-1 break-all text-[11px] text-muted-foreground">{winnerSource}</div>
      </div>

      <div className="mb-2 mt-4 flex min-w-0 flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <span className="text-[11px] font-semibold uppercase tracking-[0.12em] text-muted-foreground">
            {t("variables.chainTitle")}
          </span>
          <Chip tone="muted">{t("variables.layerCount", { count: trace.chain.length })}</Chip>
        </div>
        <span className="mono text-[11px] text-muted-foreground">
          {t("variables.chainDirection")}
        </span>
      </div>

      {overriddenCount > 0 ? (
        <button
          type="button"
          onClick={() => setShowOverridden((v) => !v)}
          className="mb-2 flex w-full items-center gap-1.5 rounded-sm border border-border bg-surface-2/40 px-2 py-1.5 text-left text-[11.5px] text-muted-foreground hover:bg-surface-2"
        >
          {showOverridden ? (
            <ChevronDown className="size-3.5 shrink-0" />
          ) : (
            <ChevronRight className="size-3.5 shrink-0" />
          )}
          {showOverridden
            ? t("variables.hideOverridden")
            : t("variables.showOverridden", { count: overriddenCount })}
        </button>
      ) : null}

      <ol className="relative min-w-0 space-y-1.5 pl-6">
        <span className="absolute bottom-2 left-[9px] top-2 w-px bg-border" aria-hidden />
        {trace.chain.map((layer, idx) => {
          const isWinner = layer.effective;
          if (!isWinner && !showOverridden) {
            return (
              <li key={`${layer.source}-${layer.scope}-${idx}`} className="relative min-w-0">
                <span
                  className={cn(
                    "absolute -left-6 top-[7px] size-[7px] rounded-full ring-2 ring-background",
                    scopeTone[layer.scope] ?? "bg-border",
                    "opacity-50",
                  )}
                />
                <div className="flex min-w-0 items-center gap-2 rounded-sm px-2 py-1 text-muted-foreground">
                  <span className="mono text-[10.5px]">{idx + 1}</span>
                  <span className="mono truncate text-[11.5px]">
                    {layer.scope_label || layer.scope}
                  </span>
                  <span className="mono ml-auto shrink-0 max-w-[45%] truncate text-[11.5px] line-through decoration-border">
                    {formatValue(layer.value)}
                  </span>
                </div>
              </li>
            );
          }
          return (
            <li key={`${layer.source}-${layer.scope}-${idx}`} className="relative min-w-0">
              <span
                className={cn(
                  "absolute -left-6 top-[11px] size-[9px] rounded-full ring-2 ring-background",
                  isWinner ? "bg-success" : (scopeTone[layer.scope] ?? "bg-border"),
                )}
              />
              <div
                className={cn(
                  "min-w-0 rounded-sm border px-3 py-2",
                  isWinner ? "border-success/40 bg-success/5" : "border-border bg-surface-2/30",
                )}
              >
                <div className="flex min-w-0 flex-wrap items-center gap-2">
                  <span className="mono text-[11px] text-muted-foreground">{idx + 1}</span>
                  <Chip tone={isWinner ? "success" : "muted"}>{layer.scope}</Chip>
                  <span className="min-w-0 flex-1 break-all text-[12px]">{layer.scope_label}</span>
                  {isWinner ? (
                    <Chip tone="success">{t("variables.winner")}</Chip>
                  ) : (
                    <span className="text-[11px] text-muted-foreground">
                      {t("variables.overridden")}
                    </span>
                  )}
                </div>
                <ValueBlock value={layer.value} muted={!isWinner} />
                <SourceLine source={layer.source} line={layer.line} />
              </div>
            </li>
          );
        })}
      </ol>
    </div>
  );
}
