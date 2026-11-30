import { useState } from "react";
import { BrandLogo } from "@/components/brand-logo";
import { ApiError, apiPost } from "@/lib/api/client";
import type { WriteResult } from "@/lib/api/hooks";
import { useT } from "@/lib/i18n";

export function ChangePasswordGate({ canSkip }: { canSkip: boolean }) {
  const t = useT();
  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [pending, setPending] = useState(false);
  const [skipping, setSkipping] = useState(false);
  const [error, setError] = useState("");

  const reloadApp = () => {
    window.location.href = "/";
  };

  const submit = async (event: React.FormEvent) => {
    event.preventDefault();
    setError("");
    setPending(true);
    try {
      await apiPost<WriteResult>("/api/auth/password", {
        current_password: currentPassword,
        new_password: newPassword,
      });
      reloadApp();
    } catch (err) {
      setError(formatApiError(err));
    } finally {
      setPending(false);
    }
  };

  const skip = async () => {
    setError("");
    setSkipping(true);
    try {
      await apiPost<WriteResult>("/api/auth/password/skip");
      reloadApp();
    } catch (err) {
      setError(formatApiError(err));
    } finally {
      setSkipping(false);
    }
  };

  return (
    <div className="flex min-h-screen items-center justify-center bg-background px-4">
      <div className="w-full max-w-sm rounded-sm border border-border bg-surface p-6">
        <div className="mb-5 flex items-center gap-3">
          <BrandLogo className="size-10" />
          <div>
            <div className="text-[16px] font-semibold tracking-tight">Ansible Lens</div>
            <div className="text-[12px] text-muted-foreground">
              {t("login.changePasswordTitle")}
            </div>
          </div>
        </div>
        <p className="mb-3 text-[12px] text-muted-foreground">{t("login.changePasswordHint")}</p>
        {error ? (
          <div className="mb-3 rounded-sm border border-destructive/40 bg-destructive/10 px-2 py-1.5 text-[12px] text-destructive">
            {error}
          </div>
        ) : null}
        <form className="space-y-2" onSubmit={(event) => void submit(event)}>
          <input
            className="h-9 w-full rounded-sm border border-border bg-background px-2.5 text-[13px]"
            type="password"
            autoComplete="current-password"
            placeholder={t("login.currentPassword")}
            value={currentPassword}
            onChange={(e) => setCurrentPassword(e.target.value)}
            required
          />
          <input
            className="h-9 w-full rounded-sm border border-border bg-background px-2.5 text-[13px]"
            type="password"
            autoComplete="new-password"
            placeholder={t("login.newPassword")}
            value={newPassword}
            onChange={(e) => setNewPassword(e.target.value)}
            required
          />
          <button
            type="submit"
            disabled={pending || skipping}
            className="flex h-9 w-full items-center justify-center rounded-sm bg-primary px-3 text-[13px] font-medium text-primary-foreground hover:bg-primary/90 disabled:opacity-60"
          >
            {pending ? t("common.saving") : t("login.savePassword")}
          </button>
        </form>
        {canSkip ? (
          <button
            type="button"
            disabled={pending || skipping}
            onClick={() => void skip()}
            className="mt-3 w-full text-center text-[12px] text-muted-foreground hover:text-foreground disabled:opacity-60"
          >
            {skipping ? t("common.saving") : t("login.skipPasswordChange")}
          </button>
        ) : null}
      </div>
    </div>
  );
}

function formatApiError(error: unknown): string {
  if (error instanceof ApiError) {
    const body = error.body;
    if (body && typeof body === "object" && body !== null && "detail" in body) {
      return String((body as { detail: unknown }).detail);
    }
    return error.message;
  }
  if (error instanceof Error) return error.message;
  return String(error ?? "unknown error");
}
