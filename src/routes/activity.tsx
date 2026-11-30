import { createFileRoute, Link } from "@tanstack/react-router";
import { Chip, PageHeader, Panel } from "@/components/primitives";
import { useAppState } from "@/lib/app-state";
import { useActivity } from "@/lib/api/hooks";
import { useT } from "@/lib/i18n";

export const Route = createFileRoute("/activity")({
  head: () => ({
    meta: [{ title: "Activity — Ansible Lens" }],
  }),
  component: ActivityPage,
});

function ActivityPage() {
  const { project } = useAppState();
  const { data: events = [], isLoading, error } = useActivity(project);
  const t = useT();

  return (
    <>
      <PageHeader
        title={t("activity.title")}
        subtitle={t("activity.subtitle")}
        meta={
          project ? (
            <Chip tone="primary">{project}</Chip>
          ) : (
            <Chip tone="muted">{t("shell.noProject")}</Chip>
          )
        }
      />
      <Panel bodyClassName="p-0">
        {isLoading ? (
          <div className="p-3 text-[12px] text-muted-foreground">{t("activity.loading")}</div>
        ) : error ? (
          <div className="p-3 text-[12px] text-destructive">{t("activity.failed")}</div>
        ) : events.length === 0 ? (
          <div className="p-3 text-[12px] text-muted-foreground">{t("activity.empty")}</div>
        ) : (
          <table className="w-full text-[12.5px]">
            <thead>
              <tr className="border-b border-border text-[10.5px] uppercase tracking-[0.12em] text-muted-foreground">
                <th className="px-3 py-2 text-left font-medium">{t("activity.colWhen")}</th>
                <th className="px-3 py-2 text-left font-medium">{t("activity.colUser")}</th>
                <th className="px-3 py-2 text-left font-medium">{t("activity.colAction")}</th>
                <th className="px-3 py-2 text-left font-medium">{t("activity.colObject")}</th>
                <th className="px-3 py-2 text-left font-medium">{t("activity.colGit")}</th>
              </tr>
            </thead>
            <tbody>
              {events.map((e) => (
                <tr
                  key={e.id}
                  className="border-b border-border/60 last:border-0 hover:bg-surface-2/60"
                >
                  <td className="mono px-3 py-2 text-[11.5px] text-muted-foreground">
                    {new Date(e.timestamp).toLocaleString()}
                  </td>
                  <td className="mono px-3 py-2">{e.user}</td>
                  <td className="px-3 py-2">
                    <Chip tone="muted">{e.action}</Chip>
                  </td>
                  <td className="mono px-3 py-2 text-[11.5px]">
                    {e.object === "run" && e.object_id ? (
                      <Link
                        to="/runs/$runId"
                        params={{ runId: e.object_id }}
                        className="text-primary"
                      >
                        run · {e.object_id.slice(0, 8)}
                      </Link>
                    ) : (
                      <>
                        {e.object}
                        {e.object_id ? ` · ${String(e.object_id).slice(0, 12)}` : ""}
                      </>
                    )}
                  </td>
                  <td className="mono px-3 py-2 text-[11.5px] text-muted-foreground">
                    {e.git_revision ?? "—"}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </Panel>
    </>
  );
}
