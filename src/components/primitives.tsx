import { cn } from "@/lib/utils";
import type { ReactNode } from "react";
import type { Health, Risk } from "@/lib/types";

export function StatusDot({ status, className }: { status: Health | string; className?: string }) {
  const map: Record<string, string> = {
    healthy: "bg-success",
    ok: "bg-success",
    success: "bg-success",
    degraded: "bg-warning",
    changed: "bg-changed",
    check: "bg-primary",
    running: "bg-primary scan-anim",
    down: "bg-destructive",
    failed: "bg-destructive",
    unknown: "bg-skipped",
    skipped: "bg-skipped",
    pending: "bg-skipped",
  };
  return (
    <span
      className={cn(
        "inline-block size-2 shrink-0 rounded-full",
        map[status] ?? "bg-skipped",
        className,
      )}
    />
  );
}

export function Mono({ children, className }: { children: ReactNode; className?: string }) {
  return <span className={cn("mono text-[12.5px] tracking-tight", className)}>{children}</span>;
}

export function Chip({
  children,
  tone = "default",
  className,
}: {
  children: ReactNode;
  tone?: "default" | "primary" | "success" | "warning" | "danger" | "muted";
  className?: string;
}) {
  const tones: Record<string, string> = {
    default: "bg-surface text-foreground",
    primary: "bg-accent text-accent-foreground",
    success: "bg-success/15 text-success",
    warning: "bg-warning/15 text-warning",
    danger: "bg-destructive/15 text-destructive",
    muted: "bg-surface text-muted-foreground",
  };
  return (
    <span
      className={cn(
        "inline-flex h-7 items-center gap-1.5 whitespace-nowrap rounded-full px-3 text-xs font-medium",
        tones[tone],
        className,
      )}
    >
      {children}
    </span>
  );
}

export function RiskBadge({ risk }: { risk: Risk }) {
  const tone = risk === "low" ? "success" : risk === "medium" ? "warning" : "danger";
  return <Chip tone={tone}>{risk.toUpperCase()} RISK</Chip>;
}

export function Panel({
  title,
  action,
  children,
  className,
  bodyClassName,
}: {
  title?: ReactNode;
  action?: ReactNode;
  children: ReactNode;
  className?: string;
  bodyClassName?: string;
}) {
  return (
    <section
      className={cn("flex min-w-0 flex-col rounded-[28px] bg-card p-3 shadow-soft", className)}
    >
      {title ? (
        <header className="flex shrink-0 flex-wrap items-center justify-between gap-3 px-3 pb-3 pt-2">
          <h2 className="text-[15px] font-semibold tracking-tight">{title}</h2>
          {action}
        </header>
      ) : null}
      <div className={cn("min-w-0", bodyClassName ?? "px-3 pb-3")}>{children}</div>
    </section>
  );
}

export function PageHeader({
  title,
  subtitle,
  actions,
  meta,
}: {
  title: ReactNode;
  subtitle?: ReactNode;
  actions?: ReactNode;
  meta?: ReactNode;
}) {
  return (
    <div className="mb-4 flex flex-wrap items-end justify-between gap-3 px-1">
      <div className="min-w-0">
        <h1 className="text-xl font-semibold tracking-tight [overflow-wrap:anywhere]">{title}</h1>
        {subtitle ? <p className="mt-1 text-[13px] text-muted-foreground">{subtitle}</p> : null}
        {meta ? <div className="mt-2 flex flex-wrap items-center gap-1.5">{meta}</div> : null}
      </div>
      {actions ? <div className="flex shrink-0 items-center gap-2">{actions}</div> : null}
    </div>
  );
}

export function Stat({
  label,
  value,
  hint,
  tone,
}: {
  label: string;
  value: ReactNode;
  hint?: ReactNode;
  tone?: "default" | "success" | "warning" | "danger" | "primary";
}) {
  const tones: Record<string, string> = {
    default: "text-foreground",
    primary: "text-primary",
    success: "text-success",
    warning: "text-warning",
    danger: "text-destructive",
  };
  return (
    <div className="rounded-[28px] bg-card px-5 py-4 shadow-soft">
      <div className="text-xs font-medium text-muted-foreground">{label}</div>
      <div className={cn("mt-1 text-2xl leading-7 font-semibold", tones[tone ?? "default"])}>
        {value}
      </div>
      {hint ? <div className="mt-0.5 text-[11.5px] text-muted-foreground">{hint}</div> : null}
    </div>
  );
}

export function EmptyState({ title, hint }: { title: string; hint?: string }) {
  return (
    <div className="flex flex-col items-center justify-center rounded-3xl border border-dashed border-border px-6 py-12 text-center">
      <p className="text-sm text-foreground">{title}</p>
      {hint ? <p className="mt-1 text-xs text-muted-foreground">{hint}</p> : null}
    </div>
  );
}

export function KeyVal({ k, v }: { k: string; v: ReactNode }) {
  return (
    <div className="grid grid-cols-[auto_minmax(0,1fr)] items-start gap-x-3 gap-y-0.5 border-b border-border/60 py-1.5 last:border-0">
      <span className="shrink-0 pt-px text-[12px] text-muted-foreground">{k}</span>
      <span className="mono min-w-0 break-all text-right text-[12px] leading-5">{v}</span>
    </div>
  );
}
