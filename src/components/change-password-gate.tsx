import { useState } from "react";
import { BrandLogo } from "@/components/brand-logo";
import { ThemeToggle } from "@/components/theme-toggle";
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
    <div className="clerk-auth">
      <div className="absolute right-4 top-4 z-10">
        <ThemeToggle />
      </div>
      <div className="clerk-auth__root">
        <div className="clerk-auth__card">
          <BrandLogo className="clerk-auth__logo size-10" />
          <h1 className="clerk-auth__title">{t("login.changePasswordTitle")}</h1>
          <p className="clerk-auth__description">{t("login.changePasswordHint")}</p>
          {error ? <p className="clerk-auth__error">{error}</p> : null}
          <form autoComplete="off" onSubmit={(event) => void submit(event)}>
            <div className="clerk-auth__field">
              <label htmlFor="lens-current-password">{t("login.currentPassword")}</label>
              <input
                id="lens-current-password"
                type="password"
                autoComplete="current-password"
                placeholder={t("login.currentPassword")}
                value={currentPassword}
                onChange={(event) => setCurrentPassword(event.target.value)}
                required
              />
            </div>
            <div className="clerk-auth__field">
              <label htmlFor="lens-new-password">{t("login.newPassword")}</label>
              <input
                id="lens-new-password"
                type="password"
                autoComplete="new-password"
                placeholder={t("login.newPassword")}
                value={newPassword}
                onChange={(event) => setNewPassword(event.target.value)}
                required
              />
            </div>
            <button
              className="clerk-auth__btn clerk-auth__btn--primary"
              type="submit"
              disabled={pending || skipping}
            >
              {pending ? t("common.saving") : t("login.savePassword")}
            </button>
          </form>
          {canSkip ? (
            <button
              type="button"
              className="clerk-auth__switch"
              disabled={pending || skipping}
              onClick={() => void skip()}
            >
              {skipping ? t("common.saving") : t("login.skipPasswordChange")}
            </button>
          ) : null}
        </div>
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
