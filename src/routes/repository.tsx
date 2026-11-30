import { useEffect, useRef, useState } from "react";
import { Link, createFileRoute } from "@tanstack/react-router";
import { FieldInput, FieldLabel, FormActions, MutationStatus } from "@/components/crud-form";
import { Chip, KeyVal, PageHeader, Panel } from "@/components/primitives";
import {
  useProjects,
  useReindex,
  useRepository,
  useRepositoryFs,
  useUpdateProject,
} from "@/lib/api/hooks";
import { useAppState } from "@/lib/app-state";
import { useT } from "@/lib/i18n";
import { cn } from "@/lib/utils";

function formatApiError(error: unknown): string {
  if (!error) return "";
  if (error instanceof Error) return error.message;
  return String(error);
}

export const Route = createFileRoute("/repository")({
  validateSearch: (search: Record<string, unknown>) => ({
    file: typeof search["file"] === "string" ? search["file"] : "",
    line:
      typeof search["line"] === "number"
        ? search["line"]
        : typeof search["line"] === "string"
          ? Number(search["line"]) || 0
          : 0,
  }),
  head: () => ({
    meta: [
      { title: "Repository — Ansible Lens" },
      { name: "description", content: "Browse the ansible-infra control repository." },
    ],
  }),
  component: RepositoryPage,
});

function RepositoryPage() {
  const { project } = useAppState();
  const { data: repo, isLoading } = useRepository();
  const { data: projects = [] } = useProjects();
  const reindex = useReindex();
  const updateProject = useUpdateProject();
  const { file, line } = Route.useSearch();
  const t = useT();

  const current = projects.find((p) => p.id === project);
  const [label, setLabel] = useState("");
  const [description, setDescription] = useState("");

  useEffect(() => {
    setLabel(current?.label ?? project);
    setDescription(current?.description ?? "");
  }, [current?.label, current?.description, project]);

  const selected = (file || "").replace(/\/$/, "");
  const { data: fs, isLoading: fsLoading, error: fsError } = useRepositoryFs(selected);
  const listingPath = fs?.kind === "dir" ? selected : (fs?.parent ?? "");
  const { data: listing } = useRepositoryFs(listingPath);
  const dirEntries = (fs?.kind === "dir" ? fs.entries : listing?.entries) ?? [];
  const parentPath = fs?.kind === "dir" ? fs.parent : listing?.parent;

  return (
    <>
      <PageHeader
        title={repo?.name ?? "ansible-infra"}
        subtitle={repo?.commit_message ?? "Indexed control repository"}
        meta={
          <>
            <Chip tone="primary">{repo?.branch ?? "—"}</Chip>
            <Chip tone="muted">{repo?.commit ?? "—"}</Chip>
            <Chip tone={repo?.dirty ? "warning" : "success"}>
              {repo?.dirty ? "dirty" : "clean"}
            </Chip>
          </>
        }
        actions={
          <button
            className="h-7 rounded-sm border border-border px-2 text-[12px] hover:border-border-strong"
            disabled={reindex.isPending}
            onClick={() => reindex.mutate()}
          >
            {reindex.isPending ? t("repository.reindexing") : t("repository.reindex")}
          </button>
        }
      />
      {isLoading ? (
        <div className="text-[12px] text-muted-foreground">{t("repository.loading")}</div>
      ) : (
        <div className="grid gap-3">
          <Panel title={t("repository.projects")} bodyClassName="p-0">
            <div className="divide-y divide-border">
              {projects.map((p) => (
                <div key={p.id} className="flex items-start justify-between gap-3 px-3 py-2">
                  <div className="min-w-0">
                    <div className="text-[12px] font-medium">{p.label}</div>
                    <div className="mono text-[11px] text-muted-foreground">{p.id}</div>
                    {p.description ? (
                      <div className="mt-0.5 truncate text-[11px] text-muted-foreground">
                        {p.description}
                      </div>
                    ) : null}
                  </div>
                  <div className="mono shrink-0 text-[11px] text-muted-foreground">
                    {p.host_count}h · {p.group_count}g · {p.playbook_count}pb
                  </div>
                </div>
              ))}
              {!projects.length ? (
                <div className="px-3 py-2 text-[12px] text-muted-foreground">
                  {t("repository.noProjects")}
                </div>
              ) : null}
            </div>
          </Panel>

          {current ? (
            <Panel title={t("repository.renameProject")}>
              <p className="mb-3 text-[12px] text-muted-foreground">{t("repository.renameHint")}</p>
              <form
                onSubmit={(e) => {
                  e.preventDefault();
                  updateProject.mutate({
                    project: current.id,
                    body: { label: label.trim(), description: description.trim() },
                  });
                }}
              >
                <div className="grid gap-2 md:grid-cols-2">
                  <div>
                    <FieldLabel>{t("repository.projectId")}</FieldLabel>
                    <FieldInput value={current.id} disabled />
                  </div>
                  <div>
                    <FieldLabel>{t("repository.displayName")}</FieldLabel>
                    <FieldInput
                      value={label}
                      onChange={(e) => setLabel(e.target.value)}
                      maxLength={64}
                      required
                    />
                  </div>
                  <div className="md:col-span-2">
                    <FieldLabel>{t("repository.description")}</FieldLabel>
                    <FieldInput
                      value={description}
                      onChange={(e) => setDescription(e.target.value)}
                      maxLength={240}
                    />
                  </div>
                </div>
                <FormActions pending={updateProject.isPending} />
                <MutationStatus
                  isSuccess={updateProject.isSuccess}
                  isError={updateProject.isError}
                  errorMessage={formatApiError(updateProject.error)}
                />
              </form>
            </Panel>
          ) : null}

          <div className="grid gap-3 lg:grid-cols-[320px_1fr]">
            <Panel
              title={
                <span className="mono normal-case tracking-normal">
                  {listingPath ? `${listingPath}/` : "/"}
                </span>
              }
              bodyClassName="p-0"
            >
              {parentPath !== undefined && parentPath !== null ? (
                <Link
                  to="/repository"
                  search={{ file: parentPath, line: 0 }}
                  className="mono block truncate px-3 py-1.5 text-[12px] text-muted-foreground hover:bg-surface-2/60"
                >
                  ../
                </Link>
              ) : null}
              {dirEntries.map((entry) => (
                <Link
                  key={entry.path}
                  to="/repository"
                  search={{ file: entry.path, line: 0 }}
                  className={cn(
                    "mono block truncate px-3 py-1.5 text-[12px] hover:bg-surface-2/60",
                    selected === entry.path && "bg-surface-2 text-primary",
                  )}
                >
                  {entry.kind === "dir" ? `${entry.name}/` : entry.name}
                </Link>
              ))}
              {!dirEntries.length && !fsLoading ? (
                <div className="px-3 py-2 text-[12px] text-muted-foreground">
                  {t("repository.emptyDir")}
                </div>
              ) : null}
            </Panel>
            <Panel
              title={
                <span className="mono normal-case tracking-normal">
                  {fs?.path || t("repository.root")}
                </span>
              }
            >
              {fsLoading ? (
                <div className="text-[12px] text-muted-foreground">
                  {t("repository.loadingFile")}
                </div>
              ) : fsError ? (
                <div className="text-[12px] text-destructive">{formatApiError(fsError)}</div>
              ) : fs?.kind === "file" ? (
                <FileViewer
                  content={fs.content}
                  binary={fs.binary}
                  truncated={fs.truncated}
                  redacted={fs.redacted}
                  vaultDecrypted={fs.vault_decrypted ?? false}
                  line={line}
                  git={fs.git}
                  history={fs.history}
                  webUrl={fs.web_url}
                  size={fs.size}
                />
              ) : (
                <>
                  <KeyVal k={t("settings.repoPathLabel")} v={repo?.path} />
                  <KeyVal k={t("settings.repoCommitLabel")} v={repo?.commit ?? "—"} />
                  <KeyVal k="Projects" v={String(repo?.project_count ?? projects.length)} />
                  <KeyVal k="Roles" v={String(repo?.role_count ?? 0)} />
                  <p className="mt-3 text-[12px] text-muted-foreground">
                    {t("repository.browseHint")}
                  </p>
                </>
              )}
            </Panel>
          </div>
        </div>
      )}
    </>
  );
}

function FileViewer({
  content,
  binary,
  truncated,
  redacted,
  vaultDecrypted = false,
  line,
  git,
  history,
  webUrl,
  size,
}: {
  content: string | null;
  binary: boolean;
  truncated: boolean;
  redacted: boolean;
  vaultDecrypted?: boolean;
  line: number;
  git: {
    commit: string | null;
    author: string | null;
    date: string | null;
    message: string | null;
  } | null;
  history: {
    commit: string | null;
    author: string | null;
    date: string | null;
    message: string | null;
  }[];
  webUrl: string | null;
  size: number;
}) {
  const t = useT();
  const activeRef = useRef<HTMLDivElement | null>(null);
  const lines = (content ?? "").split("\n");

  useEffect(() => {
    activeRef.current?.scrollIntoView({ block: "center" });
  }, [line, content]);

  return (
    <div>
      <div className="mb-2 flex flex-wrap items-center gap-2">
        {git?.commit ? <Chip tone="muted">{git.commit}</Chip> : null}
        {git?.author ? (
          <span className="text-[11px] text-muted-foreground">{git.author}</span>
        ) : null}
        {redacted ? <Chip tone="warning">{t("repository.redacted")}</Chip> : null}
        {vaultDecrypted ? <Chip tone="success">{t("repository.vaultDecrypted")}</Chip> : null}
        {truncated ? <Chip tone="warning">{t("repository.truncated")}</Chip> : null}
        {webUrl ? (
          <a
            href={webUrl}
            target="_blank"
            rel="noreferrer"
            className="text-[12px] text-primary hover:underline"
          >
            {t("repository.openInGit")}
          </a>
        ) : null}
      </div>
      {git?.message ? (
        <p className="mb-2 text-[12px] text-muted-foreground">{git.message}</p>
      ) : null}
      {binary ? (
        <p className="text-[12px] text-muted-foreground">
          {t("repository.binary", { size: String(size) })}
        </p>
      ) : (
        <div className="max-h-[480px] overflow-auto rounded-sm border border-border bg-background">
          {lines.map((text, idx) => {
            const n = idx + 1;
            const active = line > 0 && n === line;
            return (
              <div
                key={n}
                ref={active ? activeRef : undefined}
                className={cn(
                  "flex gap-3 px-2 py-px text-[12px] leading-5",
                  active && "bg-primary/15",
                )}
              >
                <span className="mono w-8 shrink-0 select-none text-right text-[11px] text-muted-foreground">
                  {n}
                </span>
                <pre className="mono min-w-0 flex-1 whitespace-pre-wrap break-all">
                  {text || " "}
                </pre>
              </div>
            );
          })}
        </div>
      )}
      {history.length ? (
        <div className="mt-3">
          <div className="mb-1 text-[11px] uppercase tracking-widest text-muted-foreground">
            {t("repository.history")}
          </div>
          <div className="space-y-1">
            {history.map((item, idx) => (
              <div key={`${item.commit}-${idx}`} className="text-[12px]">
                <span className="mono text-primary">{item.commit}</span>
                <span className="mx-1 text-muted-foreground">{item.date}</span>
                <span className="text-muted-foreground">{item.author}</span>
                <span className="ml-1">{item.message}</span>
              </div>
            ))}
          </div>
        </div>
      ) : null}
    </div>
  );
}
