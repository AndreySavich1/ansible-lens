import { createFileRoute, useNavigate } from "@tanstack/react-router";
import { AnimatePresence, motion, MotionConfig } from "motion/react";
import { useEffect, useId, useLayoutEffect, useState, type ComponentProps } from "react";
import { BrandLogo } from "@/components/brand-logo";
import { ThemeToggle } from "@/components/theme-toggle";
import { useAuthProviders, type WriteResult } from "@/lib/api/hooks";
import { ApiError, apiPost, authLoginUrl, clearActAs } from "@/lib/api/client";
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

const TEXT_VARIANTS = {
  initial: { opacity: 0, filter: "blur(10px)", y: -10 },
  animate: { opacity: 1, filter: "blur(0px)", y: 0 },
  exit: { opacity: 0, filter: "blur(10px)", y: 10 },
};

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

function Spinner({ size = 12 }: { size?: number }) {
  return (
    <span className="clerk-spinner" style={{ width: size, height: size }} aria-hidden="true">
      {Array.from({ length: 12 }).map((_, i) => (
        <span
          key={i}
          className="clerk-spinner__bar"
          style={{
            transform: `rotate(${i * 30}deg) translate(146%)`,
            animationDelay: `-${1.2 - i * 0.1}s`,
          }}
        />
      ))}
    </span>
  );
}

function ConditionalField({
  open,
  label,
  autoFocus,
  ...props
}: ComponentProps<"input"> & { open: boolean; label: string }) {
  const [height, setHeight] = useState(0);
  const [node, setNode] = useState<HTMLDivElement | null>(null);
  const generatedId = useId();
  const id = props.id ?? generatedId;

  useLayoutEffect(() => {
    if (!node) return;
    const update = () => setHeight(node.offsetHeight);
    update();
    const observer = new ResizeObserver(update);
    observer.observe(node);
    return () => observer.disconnect();
  }, [node]);

  return (
    <motion.div
      className="clerk-auth__reveal"
      initial={false}
      animate={{ height: open ? height : 0 }}
      style={{ willChange: "height" }}
    >
      <div ref={setNode} className="clerk-auth__reveal-inner">
        <AnimatePresence initial={false} mode="popLayout">
          {open ? (
            <motion.div
              key={id}
              className="clerk-auth__field"
              initial={{ opacity: 0, y: -8 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: 0 }}
            >
              <label htmlFor={id}>{label}</label>
              <input id={id} autoFocus={autoFocus} {...props} />
            </motion.div>
          ) : null}
        </AnimatePresence>
      </div>
    </motion.div>
  );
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
  const [detailsOpen, setDetailsOpen] = useState(false);
  const [pending, setPending] = useState(false);
  const [formError, setFormError] = useState("");

  const detailsVisible = mode === "register" || detailsOpen;

  useEffect(() => {
    if (!detailsVisible) return;
    const handleKeyUp = (event: KeyboardEvent) => {
      if (event.key !== "Escape") return;
      event.preventDefault();
      setPassword("");
      setDisplayName("");
      setFormError("");
      setDetailsOpen(false);
      setMode("login");
    };
    window.addEventListener("keyup", handleKeyUp);
    return () => window.removeEventListener("keyup", handleKeyUp);
  }, [detailsVisible]);

  const submit = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!detailsVisible) {
      setDetailsOpen(true);
      return;
    }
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

  const switchMode = () => {
    setFormError("");
    setPassword("");
    if (mode === "login") {
      setMode("register");
      setDetailsOpen(true);
      return;
    }
    setDisplayName("");
    setMode("login");
    setDetailsOpen(false);
  };

  const pageError = loginErrorMessage(error, t);
  const buttonLabel =
    mode === "register"
      ? t("login.register")
      : detailsVisible
        ? t("login.signIn")
        : t("login.continue");

  return (
    <MotionConfig
      transition={{ type: "spring", bounce: 0.3, visualDuration: 0.4 }}
      reducedMotion="user"
    >
      <div className="clerk-auth">
        <div className="absolute right-4 top-4 z-10">
          <ThemeToggle />
        </div>
        <div className="clerk-auth__root">
          <div className="clerk-auth__card">
            <BrandLogo className="clerk-auth__logo size-10" />
            <AnimatePresence initial={false} mode="popLayout">
              <motion.h1
                key={mode}
                className="clerk-auth__title"
                variants={TEXT_VARIANTS}
                initial="initial"
                animate="animate"
                exit="exit"
              >
                {mode === "register" ? t("login.createTitle") : t("login.welcome")}
              </motion.h1>
            </AnimatePresence>
            <AnimatePresence initial={false} mode="popLayout">
              <motion.p
                key={`${mode}-copy`}
                className="clerk-auth__description"
                variants={TEXT_VARIANTS}
                initial="initial"
                animate="animate"
                exit="exit"
              >
                {mode === "register" ? t("login.registerSubtitle") : t("login.subtitle")}
              </motion.p>
            </AnimatePresence>

            {mode === "login" && data?.default_credentials ? (
              <p className="clerk-auth__hint">{t("login.defaultHint")}</p>
            ) : null}
            {pageError ? <p className="clerk-auth__error">{pageError}</p> : null}
            {formError ? <p className="clerk-auth__error">{formError}</p> : null}

            <form autoComplete="off" onSubmit={(event) => void submit(event)}>
              <div className="clerk-auth__field">
                <label htmlFor="lens-username">{t("login.username")}</label>
                <input
                  id="lens-username"
                  name="username"
                  autoComplete="username"
                  placeholder={t("login.username")}
                  value={username}
                  onChange={(event) => setUsername(event.target.value)}
                  required
                />
              </div>
              <ConditionalField
                open={mode === "register" && detailsVisible}
                label={t("login.displayName")}
                name="name"
                autoComplete="name"
                placeholder={t("login.displayName")}
                value={displayName}
                onChange={(event) => setDisplayName(event.target.value)}
              />
              <ConditionalField
                open={detailsVisible}
                label={t("login.password")}
                name="password"
                type="password"
                autoComplete={mode === "register" ? "new-password" : "current-password"}
                placeholder={t("login.password")}
                value={password}
                autoFocus={mode === "login"}
                onChange={(event) => setPassword(event.target.value)}
                required={detailsVisible}
              />
              <button
                className="clerk-auth__btn clerk-auth__btn--primary"
                type="submit"
                disabled={pending}
              >
                {pending ? <Spinner /> : <span>{buttonLabel}</span>}
              </button>
            </form>

            {allowRegistration ? (
              <button type="button" className="clerk-auth__switch" onClick={switchMode}>
                {mode === "login" ? t("login.needAccount") : t("login.haveAccount")}
              </button>
            ) : null}

            {isLoading ? (
              <p className="clerk-auth__hint">{t("common.loading")}</p>
            ) : providers.length > 0 ? (
              <div className="clerk-auth__providers">
                <div className="clerk-auth__or">{t("login.orContinue")}</div>
                {providers.map((provider) => (
                  <a
                    key={provider.id}
                    href={authLoginUrl(provider.login_path)}
                    onClick={clearActAs}
                    className="clerk-auth__btn"
                  >
                    {t("login.continueWith", { provider: provider.label })}
                  </a>
                ))}
              </div>
            ) : null}
          </div>
        </div>
      </div>
    </MotionConfig>
  );
}
