import { createContext, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { flushSync } from "react-dom";

export type Theme = "dark" | "light";

const STORAGE_KEY = "ax.theme";

interface ThemeState {
  theme: Theme;
  setTheme: (theme: Theme) => void;
  toggleTheme: (origin?: { x: number; y: number }) => void;
}

type ThemeTransitionDocument = Document & {
  startViewTransition?: (callback: () => void) => { ready: Promise<void> };
};

const Ctx = createContext<ThemeState | null>(null);

export function readStoredTheme(): Theme {
  if (typeof window === "undefined") return "dark";
  return window.localStorage.getItem(STORAGE_KEY) === "light" ? "light" : "dark";
}

export function applyThemeClass(theme: Theme) {
  if (typeof document === "undefined") return;
  const root = document.documentElement;
  root.classList.toggle("dark", theme === "dark");
  root.style.colorScheme = theme;
}

export function ThemeProvider({ children }: { children: ReactNode }) {
  const [theme, setThemeState] = useState<Theme>("dark");

  useEffect(() => {
    const next = readStoredTheme();
    setThemeState(next);
    applyThemeClass(next);
  }, []);

  const value = useMemo<ThemeState>(
    () => ({
      theme,
      setTheme: (next) => {
        setThemeState(next);
        window.localStorage.setItem(STORAGE_KEY, next);
        applyThemeClass(next);
      },
      toggleTheme: (origin) => {
        const next: Theme = theme === "dark" ? "light" : "dark";
        const apply = () => {
          flushSync(() => setThemeState(next));
          window.localStorage.setItem(STORAGE_KEY, next);
          applyThemeClass(next);
        };

        const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
        const viewDocument = document as ThemeTransitionDocument;
        if (!origin || reduced || typeof viewDocument.startViewTransition !== "function") {
          apply();
          return;
        }

        const { x, y } = origin;
        const xPct = (x / window.innerWidth) * 100;
        const yPct = (y / window.innerHeight) * 100;
        const root = document.documentElement;
        root.style.setProperty("--theme-x", `${xPct}%`);
        root.style.setProperty("--theme-y", `${yPct}%`);
        void root.offsetHeight;

        const style = document.createElement("style");
        style.textContent = `@keyframes theme-reveal{from{clip-path:circle(0px at ${xPct}% ${yPct}%)}to{clip-path:circle(150% at ${xPct}% ${yPct}%)}}`;
        document.head.appendChild(style);

        try {
          const transition = viewDocument.startViewTransition(() => apply());
          const remove = () => style.remove();
          transition.finished.then(remove, remove);
        } catch {
          style.remove();
          apply();
        }
      },
    }),
    [theme],
  );

  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export function useTheme() {
  const ctx = useContext(Ctx);
  if (!ctx) throw new Error("useTheme must be used inside ThemeProvider");
  return ctx;
}
