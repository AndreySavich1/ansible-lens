import { createContext, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import {
  type Locale,
  type MessageKey,
  persistLocale,
  readStoredLocale,
  translate,
} from "./messages";

export type { Locale, MessageKey };

interface I18nState {
  locale: Locale;
  setLocale: (locale: Locale) => void;
  t: (key: MessageKey, vars?: Record<string, string | number>) => string;
}

const Ctx = createContext<I18nState | null>(null);

export function I18nProvider({ children }: { children: ReactNode }) {
  const [locale, setLocaleState] = useState<Locale>("en");

  useEffect(() => {
    setLocaleState(readStoredLocale());
  }, []);

  useEffect(() => {
    if (typeof document !== "undefined") {
      document.documentElement.lang = locale;
    }
  }, [locale]);

  const value = useMemo<I18nState>(
    () => ({
      locale,
      setLocale: (next) => {
        setLocaleState(next);
        persistLocale(next);
      },
      t: (key, vars) => translate(locale, key, vars),
    }),
    [locale],
  );

  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

const fallbackI18n: I18nState = {
  locale: "en",
  setLocale: () => {},
  t: (key, vars) => translate("en", key, vars),
};

export function useI18n() {
  const ctx = useContext(Ctx);
  return ctx ?? fallbackI18n;
}

export function useT() {
  return useI18n().t;
}
