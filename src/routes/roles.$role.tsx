import { createFileRoute, Link } from "@tanstack/react-router";
import { useState } from "react";
import { Chip, KeyVal, PageHeader, Panel } from "@/components/primitives";
import {
  useHosts,
  useProposeRoleVersion,
  useRole,
  useRoleImpact,
  useRoleReadme,
  useRoleVersions,
} from "@/lib/api/hooks";
import { ReadmePanel } from "@/components/readme-panel";
import { useAppState } from "@/lib/app-state";
import { useT } from "@/lib/i18n";
import type { MessageKey } from "@/lib/i18n";
import { SuggestInput } from "@/components/crud-form";

const RISK_KEY: Record<string, MessageKey> = {
  low: "roles.risk.low",
  medium: "roles.risk.medium",
  high: "roles.risk.high",
};

export const Route = createFileRoute("/roles/$role")({
  head: ({ params }) => ({
    meta: [
      { title: `${params.role} — Ansible Lens` },
      { name: "description", content: `Role detail for ${params.role}` },
    ],
  }),
  component: RoleDetailPage,
});

function RoleDetailPage() {
  const { role } = Route.useParams();
  const { project, setProject } = useAppState();
  const t = useT();
  const { data, isLoading, error } = useRole(role);
  const { data: versions, isLoading: versionsLoading } = useRoleVersions(role);
  const { data: impact } = useRoleImpact(role);
  const propose = useProposeRoleVersion(role);
  const { data: hosts = [] } = useHosts(project);
  const { data: readme } = useRoleReadme(role);
  const affected = hosts.filter((h) => h.roles.includes(role));
  const [selectedTag, setSelectedTag] = useState<string>("");
  const [manualTag, setManualTag] = useState<string>("");

  if (isLoading)
    return <div className="text-[12px] text-muted-foreground">{t("roles.loading")}</div>;
  if (error || !data)
    return <div className="text-[12px] text-destructive">{t("roles.notFound")}</div>;

  const remoteTags = versions?.tags ?? [];
  const tagOptions = Array.from(
    new Set([data.version, versions?.latest, ...remoteTags].filter(Boolean) as string[]),
  );
  const tag = selectedTag || manualTag || versions?.latest || data.version || "";
  const risk = impact?.risk ?? "low";
  const rollout = impact?.rollout ?? [];
  const pinned = propose.data?.applied === true;

  return (
    <>
      <PageHeader
        title={data.name}
        subtitle={data.src}
        meta={
          <>
            {data.local ? (
              <Chip tone="primary">{t("roles.local")}</Chip>
            ) : (
              <>
                <Chip tone="primary">{data.version ?? t("roles.unpinned")}</Chip>
                {versions?.update_available ? (
                  <Chip tone="warning">
                    {t("roles.available", { version: versions.latest ?? "" })}
                  </Chip>
                ) : (
                  <Chip tone="success">{t("roles.upToDate")}</Chip>
                )}
              </>
            )}
            <Chip tone={risk === "high" ? "danger" : risk === "medium" ? "warning" : "success"}>
              {t(RISK_KEY[risk] ?? "roles.risk.low")}
            </Chip>
            <Chip tone="muted">{t("roles.sharedLayer")}</Chip>
          </>
        }
      />
      {data.local ? null : (
        <p className="mb-3 text-[12px] text-muted-foreground">{t("roles.updateFlowHint")}</p>
      )}
      <div className="grid gap-3 lg:grid-cols-2">
        <Panel title={t("roles.usage")}>
          <KeyVal k={t("roles.shortName")} v={data.short} />
          <KeyVal k={t("roles.pinnedVersion")} v={data.version ?? "—"} />
          <KeyVal k={t("roles.latestTag")} v={versions?.latest ?? "—"} />
          <KeyVal k={t("roles.hostsAffected")} v={String(impact?.host_count ?? data.hosts)} />
          <KeyVal
            k={t("roles.projects")}
            v={(impact?.projects ?? data.used_by).join(", ") || "—"}
          />
        </Panel>
        {data.local ? null : (
          <Panel title={`1. ${t("roles.versionChange")}`}>
            <div className="flex flex-wrap items-center gap-2">
              <div className="w-[180px]">
                <SuggestInput
                  value={selectedTag || manualTag || versions?.latest || data.version || ""}
                  onChange={(next) => {
                    setSelectedTag(tagOptions.includes(next) ? next : "");
                    setManualTag(tagOptions.includes(next) ? "" : next);
                  }}
                  options={tagOptions}
                  placeholder={versionsLoading ? t("common.loading") : t("roles.manualTag")}
                  disabled={versionsLoading}
                />
              </div>
              <button
                className="h-7 rounded-sm border border-border px-2 text-[12px] disabled:opacity-50"
                disabled={!tag || propose.isPending}
                onClick={() => propose.mutate({ version: tag, apply: false })}
              >
                {t("roles.viewDiff")}
              </button>
              <button
                className="h-7 rounded-sm bg-primary px-2 text-[12px] text-primary-foreground disabled:opacity-50"
                disabled={!tag || propose.isPending || tag === data.version}
                onClick={() => {
                  if (
                    window.confirm(t("roles.confirmPin", { from: data.version ?? "—", to: tag }))
                  ) {
                    propose.mutate({ version: tag, apply: true });
                  }
                }}
              >
                {t("roles.applyPin")}
              </button>
            </div>
            <p className="mt-3 text-[12px] text-muted-foreground">
              {remoteTags.length === 0 && !versionsLoading
                ? t("roles.noTagsHint")
                : t("roles.pinHint")}
            </p>
            {propose.data ? (
              <pre className="mono mt-3 max-h-[280px] overflow-auto rounded-sm border border-border bg-background p-3 text-[11px] leading-5">
                {propose.data.diff || t("roles.noDiff")}
              </pre>
            ) : null}
            {pinned ? (
              <p className="mt-2 text-[12px] text-emerald-400">{t("roles.pinAppliedNext")}</p>
            ) : null}
          </Panel>
        )}
        <Panel
          title={data.local ? t("roles.impactTitle") : `2. ${t("roles.impactTitle")}`}
          bodyClassName="p-0"
        >
          <div className="border-b border-border px-3 py-2">
            <div className="mb-2 flex flex-wrap items-center gap-1.5">
              {(impact?.projects ?? []).map((p) => (
                <Chip key={p} tone="primary">
                  {p}
                </Chip>
              ))}
              <Chip tone={risk === "high" ? "danger" : risk === "medium" ? "warning" : "success"}>
                {t("roles.riskLabel")}: {t(RISK_KEY[risk] ?? "roles.risk.low")}
              </Chip>
            </div>
            <p className="text-[11px] text-muted-foreground">{t("roles.riskHint")}</p>
          </div>
          {(impact?.playbooks ?? data.playbooks).map((p) => (
            <div
              key={p}
              className="mono border-b border-border/60 px-3 py-1.5 text-[12px] last:border-0"
            >
              {p}
            </div>
          ))}
        </Panel>
        <Panel
          title={data.local ? t("roles.rolloutTitle") : `3. ${t("roles.rolloutTitle")}`}
          bodyClassName="p-0"
        >
          <div className="border-b border-border px-3 py-2 text-[11px] text-muted-foreground">
            {t("roles.rolloutHint")}
          </div>
          {rollout.map((item) => (
            <div
              key={`${item.project}:${item.playbook}`}
              className="flex items-center gap-2 border-b border-border/60 px-3 py-1.5 last:border-0"
            >
              <span className="mono w-5 text-[11px] text-muted-foreground">{item.order}</span>
              <div className="min-w-0 flex-1">
                <div className="mono truncate text-[12px]">{item.playbook}</div>
                <div className="text-[11px] text-muted-foreground">
                  {item.project} · {item.host_count}h
                </div>
              </div>
              <Link
                to="/deployments"
                search={{ playbook: item.playbook }}
                onClick={() => {
                  if (item.project && item.project !== project) setProject(item.project);
                }}
                className="shrink-0 text-[11px] text-primary hover:underline"
              >
                {t("roles.previewPlaybook")}
              </Link>
            </div>
          ))}
          {rollout.length === 0 ? (
            <div className="px-3 py-2 text-[12px] text-muted-foreground">
              {t("roles.noPlaybooks")}
            </div>
          ) : null}
        </Panel>
        <Panel
          title={`${t("roles.hostsIn")} ${project}`}
          bodyClassName="p-0"
          className="lg:col-span-2"
        >
          {affected.map((h) => (
            <Link
              key={h.name}
              to="/hosts/$host"
              params={{ host: h.name }}
              className="mono flex items-center gap-2 border-b border-border/60 px-3 py-1.5 text-[12px] last:border-0 hover:bg-surface-2/60"
            >
              {h.name}
              <span className="ml-auto text-muted-foreground">{h.ip ?? "—"}</span>
            </Link>
          ))}
          {affected.length === 0 ? (
            <div className="px-3 py-2 text-[12px] text-muted-foreground">
              {t("roles.noHostsHere")}
            </div>
          ) : null}
        </Panel>
      </div>
      <ReadmePanel
        title={t("roles.readme")}
        content={readme?.content}
        baseDir={readme?.directory ?? ""}
        className="mt-3"
      />
    </>
  );
}
