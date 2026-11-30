import { useQueryClient } from "@tanstack/react-query";
import { useState, type ReactNode } from "react";
import { FieldInput, FieldLabel, errorDetail } from "@/components/crud-form";
import { apiPost } from "@/lib/api/client";
import { queryKeys, useMe, type WriteResult } from "@/lib/api/hooks";
import { useT } from "@/lib/i18n";
import { usePendingChanges, type PendingChange } from "@/lib/pending-changes";

export function PendingChangeDialog() {
  const t = useT();
  const { items, remove } = usePendingChanges();
  const [openedUrl, setOpenedUrl] = useState("");
  const active = items.find((item) => item.dialogOpen);
  if (openedUrl) {
    return (
      <Overlay>
        <p className="text-[12.5px] font-medium">{t("variables.mrOpened")}</p>
        <a
          href={openedUrl}
          className="mt-2 block break-all text-[12px] text-primary hover:underline"
          target="_blank"
          rel="noreferrer"
        >
          {openedUrl}
        </a>
        <button
          type="button"
          className="mt-3 h-7 rounded-sm border border-border px-2.5 text-[12px]"
          onClick={() => setOpenedUrl("")}
        >
          {t("variables.mrClose")}
        </button>
      </Overlay>
    );
  }
  if (!active) return null;
  return (
    <PendingChangeDialogBody
      item={active}
      onOpened={(url) => {
        remove(active.token);
        if (url) setOpenedUrl(url);
      }}
    />
  );
}

function PendingChangeDialogBody({
  item,
  onOpened,
}: {
  item: PendingChange;
  onOpened: (url: string) => void;
}) {
  const t = useT();
  const { data: me } = useMe();
  const gitlabReady = me?.gitlab_linked === true;
  const { close, update, remove } = usePendingChanges();
  const qc = useQueryClient();
  const [pending, setPending] = useState<"open" | "discard" | null>(null);
  const [error, setError] = useState("");

  const refresh = () => {
    void qc.invalidateQueries({ queryKey: queryKeys.variables(item.project) });
    void qc.invalidateQueries({ queryKey: queryKeys.hosts(item.project) });
    void qc.invalidateQueries({ queryKey: queryKeys.inventory(item.project) });
    void qc.invalidateQueries({ queryKey: queryKeys.repository });
    void qc.invalidateQueries({ queryKey: queryKeys.activity(item.project) });
  };

  const openMr = async () => {
    setError("");
    setPending("open");
    try {
      const result = await apiPost<WriteResult>(
        `/api/projects/${encodeURIComponent(item.project)}/variables/merge-request`,
        {
          token: item.token,
          variable: item.name,
          branch: item.branch.trim(),
          comment: item.comment.trim(),
        },
      );
      const url = result.result["web_url"];
      refresh();
      onOpened(typeof url === "string" ? url : "");
    } catch (err) {
      setError(errorDetail(err));
    } finally {
      setPending(null);
    }
  };

  const discard = async () => {
    setError("");
    setPending("discard");
    try {
      await apiPost<WriteResult>(
        `/api/projects/${encodeURIComponent(item.project)}/variables/revert`,
        {
          token: item.token,
          variable: item.name,
          file: item.file,
        },
      );
      remove(item.token);
      refresh();
    } catch (err) {
      setError(errorDetail(err));
    } finally {
      setPending(null);
    }
  };

  return (
    <Overlay>
      <p className="text-[12.5px] font-medium">{t("variables.mrTitle")}</p>
      <p className="mt-1 text-[12px] text-muted-foreground">
        {t("variables.mrBody", { name: item.name, file: item.file || "inventory" })}
      </p>
      {me && !gitlabReady ? (
        <p className="mt-2 text-[12px] text-muted-foreground">{t("variables.mrGitlabRequired")}</p>
      ) : null}
      <div className="mt-3 grid gap-2">
        <div>
          <FieldLabel>{t("variables.mrBranch")}</FieldLabel>
          <FieldInput
            value={item.branch}
            onChange={(e) => update(item.token, { branch: e.target.value })}
            spellCheck={false}
          />
        </div>
        <div>
          <FieldLabel>{t("variables.mrComment")}</FieldLabel>
          <textarea
            value={item.comment}
            onChange={(e) => update(item.token, { comment: e.target.value })}
            rows={3}
            className="w-full rounded-sm border border-border bg-background px-2 py-1.5 text-[12px] outline-none focus:border-primary/60"
          />
        </div>
      </div>
      <div className="mt-3 flex flex-wrap items-center gap-2">
        <button
          type="button"
          className="h-7 rounded-sm bg-primary px-2.5 text-[12px] text-primary-foreground disabled:opacity-60"
          disabled={pending !== null || !gitlabReady || !item.branch.trim() || !item.comment.trim()}
          onClick={() => void openMr()}
        >
          {pending === "open" ? t("variables.mrOpening") : t("variables.mrOpen")}
        </button>
        <button
          type="button"
          className="h-7 rounded-sm border border-border px-2.5 text-[12px] disabled:opacity-60"
          disabled={pending !== null}
          onClick={() => void discard()}
        >
          {pending === "discard" ? t("variables.mrDiscarding") : t("variables.mrDiscard")}
        </button>
        <button
          type="button"
          className="h-7 rounded-sm px-2.5 text-[12px] text-muted-foreground disabled:opacity-60"
          disabled={pending !== null}
          onClick={() => close(item.token)}
        >
          {t("variables.mrClose")}
        </button>
      </div>
      {error ? <p className="mt-2 text-[12px] text-destructive">{error}</p> : null}
    </Overlay>
  );
}

function Overlay({ children }: { children: ReactNode }) {
  return (
    <div className="fixed inset-0 z-50 flex items-start justify-center bg-background/70 px-4 pt-24">
      <div className="w-full max-w-lg rounded-sm border border-primary/40 bg-surface px-4 py-3 shadow-lg">
        {children}
      </div>
    </div>
  );
}
