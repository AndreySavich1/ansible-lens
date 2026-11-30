import { createFileRoute, Link } from "@tanstack/react-router";
import { Chip, PageHeader, Panel } from "@/components/primitives";
import { useCollections, useRoleSync, useRoles } from "@/lib/api/hooks";
import { ApiError } from "@/lib/api/client";

export const Route = createFileRoute("/shared")({
  head: () => ({
    meta: [{ title: "Shared deps — Ansible Lens" }],
  }),
  component: SharedPage,
});

function SharedPage() {
  const { data: roles = [], isLoading } = useRoles();
  const { data: collections = [] } = useCollections();
  const sync = useRoleSync();

  return (
    <>
      <PageHeader
        title="Shared dependencies"
        subtitle="requirements.yml — shared across projects · ansible-galaxy install -r requirements.yml --force"
        meta={<Chip tone="muted">not project-scoped</Chip>}
        actions={
          <button
            className="h-7 rounded-sm border border-border px-3 text-[12px] disabled:opacity-50"
            disabled={sync.isPending}
            onClick={() => {
              if (
                window.confirm(
                  "Run ansible-galaxy install -r requirements.yml --force?\nRequires Operator/Admin (modify_dependencies).",
                )
              ) {
                sync.mutate();
              }
            }}
          >
            {sync.isPending ? "Syncing roles…" : "Sync roles"}
          </button>
        }
      />
      {sync.isSuccess ? (
        <div className="mb-3 rounded-sm border border-border px-3 py-2 text-[12px]">
          Sync {sync.data.status} (exit {sync.data.returncode})
          {sync.data.stderr ? (
            <pre className="mono mt-2 max-h-40 overflow-auto text-[11px] text-muted-foreground">
              {sync.data.stderr.slice(0, 2000)}
            </pre>
          ) : null}
        </div>
      ) : null}
      {sync.isError ? (
        <div className="mb-3 text-[12px] text-destructive">
          Sync failed:{" "}
          {sync.error instanceof ApiError &&
          sync.error.body &&
          typeof sync.error.body === "object" &&
          sync.error.body !== null &&
          "detail" in sync.error.body
            ? String((sync.error.body as { detail: unknown }).detail)
            : sync.error instanceof Error
              ? sync.error.message
              : "unknown"}
        </div>
      ) : null}
      {isLoading ? (
        <div className="text-[12px] text-muted-foreground">Loading…</div>
      ) : (
        <div className="grid gap-3 lg:grid-cols-2">
          <Panel title="Roles" bodyClassName="p-0">
            {roles.map((r) => (
              <Link
                key={r.name}
                to="/roles/$role"
                params={{ role: r.short }}
                className="mono flex items-center gap-2 border-b border-border/60 px-3 py-1.5 text-[12px] last:border-0 hover:bg-surface-2/60"
              >
                {r.name}
                <span className="ml-auto text-muted-foreground">{r.version ?? "—"}</span>
                {r.update_available ? <Chip tone="warning">{r.latest}</Chip> : null}
              </Link>
            ))}
          </Panel>
          <Panel title="Collections" bodyClassName="p-0">
            {collections.map((c) => (
              <div
                key={c.name}
                className="mono flex items-center gap-2 border-b border-border/60 px-3 py-1.5 text-[12px] last:border-0"
              >
                {c.name}
                <span className="ml-auto text-muted-foreground">{c.version ?? "—"}</span>
              </div>
            ))}
          </Panel>
        </div>
      )}
    </>
  );
}
