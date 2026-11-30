import { createFileRoute, useNavigate } from "@tanstack/react-router";
import { useState } from "react";
import { BrandLogo } from "@/components/brand-logo";
import { useAuthProviders, type WriteResult } from "@/lib/api/hooks";
import { ApiError, apiPost, authLoginUrl, clearActAs } from "@/lib/api/client";
import { ThemeToggle } from "@/components/theme-toggle";
import { useT } from "@/lib/i18n";
import type { MessageKey } from "@/lib/i18n/messages";

export const Route = createFileRoute("/login")({
  validateSearch: (search: Record<string, unknown>) => ({
    error: typeof search["error"] === "string" ? search["error"] : "",
  }),
  head: () => ({
    meta: [{ title: "Sign in — Ansible Lens" }],
  }),
  component: LoginPage,
});

function loginErrorMessage(error: string, t: (key: MessageKey) => string): string {
  if (!error) return "";
  if (error === "invalid_state") return t("login.errorInvalidState");
  if (error === "access_denied") return t("login.errorAccessDenied");
  return error;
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

function LoginPage() {
  const t = useT();
  const navigate = useNavigate();
  const { error } = Route.useSearch();
  const { data, isLoading } = useAuthProviders();
  const providers = data?.providers ?? [];
  const allowRegistration = data?.allow_registration !== false;
  const [mode, setMode] = useState<"login" | "register">("login");
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [displayName, setDisplayName] = useState("");
  const [pending, setPending] = useState(false);
  const [formError, setFormError] = useState("");

  const submit = async (event: React.FormEvent) => {
    event.preventDefault();
    setFormError("");
    setPending(true);
    try {
      const path = mode === "register" ? "/api/auth/register" : "/api/auth/login";
      const body =
        mode === "register"
          ? { username, password, display_name: displayName }
          : { username, password };
      const result = await apiPost<WriteResult>(path, body);
      const user = result.result as { id?: string } | undefined;
      if (user?.id && typeof window !== "undefined") {
        clearActAs();
        window.location.replace("/");
        return;
      }
      await navigate({ to: "/" });
    } catch (err) {
      setFormError(formatApiError(err));
    } finally {
      setPending(false);
    }
  };

  return (
    <div className="flex min-h-screen items-center justify-center bg-background px-4">
      <div className="absolute right-4 top-4">
        <ThemeToggle />
      </div>
      <div className="w-full max-w-sm rounded-sm border border-border bg-surface p-6">
        <div className="mb-5 flex items-center gap-3">
          <BrandLogo className="size-10" />
          <div>
            <div className="text-[16px] font-semibold tracking-tight">Ansible Lens</div>
            <div className="text-[12px] text-muted-foreground">
              {mode === "register" ? t("login.registerSubtitle") : t("login.subtitle")}
            </div>
          </div>
        </div>

        {error ? (
          <div className="mb-3 rounded-sm border border-destructive/40 bg-destructive/10 px-2 py-1.5 text-[12px] text-destructive">
            {loginErrorMessage(error, t)}
          </div>
        ) : null}
        {formError ? (
          <div className="mb-3 rounded-sm border border-destructive/40 bg-destructive/10 px-2 py-1.5 text-[12px] text-destructive">
            {formError}
          </div>
        ) : null}

        {mode === "login" && data?.default_credentials ? (
          <p className="mb-3 text-[12px] text-muted-foreground">{t("login.defaultHint")}</p>
        ) : null}

        <form className="space-y-2" autoComplete="off" onSubmit={(event) => void submit(event)}>
          <input
            className="h-9 w-full rounded-sm border border-border bg-background px-2.5 text-[13px]"
            autoComplete="off"
            name="lens-username"
            placeholder={t("login.username")}
            value={username}
            onChange={(e) => setUsername(e.target.value)}
            required
          />
          {mode === "register" ? (
            <input
              className="h-9 w-full rounded-sm border border-border bg-background px-2.5 text-[13px]"
              placeholder={t("login.displayName")}
              value={displayName}
              onChange={(e) => setDisplayName(e.target.value)}
            />
          ) : null}
          <input
            className="h-9 w-full rounded-sm border border-border bg-background px-2.5 text-[13px]"
            type="password"
            autoComplete="off"
            name="lens-password"
            placeholder={t("login.password")}
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            required
          />
          <button
            type="submit"
            disabled={pending}
            className="flex h-9 w-full items-center justify-center rounded-sm bg-primary px-3 text-[13px] font-medium text-primary-foreground hover:bg-primary/90 disabled:opacity-60"
          >
            {pending
              ? t("common.saving")
              : mode === "register"
                ? t("login.register")
                : t("login.signIn")}
          </button>
        </form>

        {allowRegistration ? (
          <button
            type="button"
            className="mt-3 w-full text-center text-[12px] text-primary hover:underline"
            onClick={() => {
              setMode(mode === "login" ? "register" : "login");
              setFormError("");
              setPassword("");
              setUsername("");
            }}
          >
            {mode === "login" ? t("login.needAccount") : t("login.haveAccount")}
          </button>
        ) : null}

        {isLoading ? (
          <div className="mt-4 text-[12px] text-muted-foreground">{t("common.loading")}</div>
        ) : providers.length > 0 ? (
          <div className="mt-5 space-y-2 border-t border-border pt-4">
            <div className="text-[11px] font-semibold uppercase tracking-[0.12em] text-muted-foreground">
              {t("login.orContinue")}
            </div>
            {providers.map((provider) => (
              <a
                key={provider.id}
                href={authLoginUrl(provider.login_path)}
                onClick={clearActAs}
                className="flex h-9 items-center justify-center rounded-sm border border-border px-3 text-[13px] font-medium hover:bg-surface-2"
              >
                {t("login.continueWith", { provider: provider.label })}
              </a>
            ))}
          </div>
        ) : null}
      </div>
    </div>
  );
}
