import { createContext, useContext, useEffect, useMemo, useState, type ReactNode } from "react";

const STORAGE_KEY = "ax.pending-changes";

export type PendingChange = {
  token: string;
  project: string;
  name: string;
  file: string;
  branch: string;
  comment: string;
  dialogOpen: boolean;
};

type PendingChangesValue = {
  items: PendingChange[];
  offer: (item: Omit<PendingChange, "dialogOpen">) => void;
  open: (token: string) => void;
  close: (token: string) => void;
  update: (token: string, patch: Partial<Pick<PendingChange, "branch" | "comment">>) => void;
  remove: (token: string) => void;
  clear: () => void;
};

const Ctx = createContext<PendingChangesValue | null>(null);

function readStored(): PendingChange[] {
  if (typeof window === "undefined") return [];
  try {
    const raw = window.sessionStorage.getItem(STORAGE_KEY);
    if (!raw) return [];
    const parsed = JSON.parse(raw) as PendingChange[];
    return Array.isArray(parsed) ? parsed : [];
  } catch {
    return [];
  }
}

export function suggestBranch(name: string, token: string): string {
  const slug =
    name
      .toLowerCase()
      .replace(/[^a-z0-9._-]+/g, "-")
      .replace(/^-+|-+$/g, "")
      .slice(0, 40) || "change";
  const suffix =
    token
      .replace(/[^a-z0-9]/gi, "")
      .slice(0, 8)
      .toLowerCase() || "edit";
  return `lens/${slug}-${suffix}`;
}

export function PendingChangesProvider({ children }: { children: ReactNode }) {
  const [items, setItems] = useState<PendingChange[]>([]);

  useEffect(() => {
    setItems(readStored());
  }, []);

  useEffect(() => {
    if (typeof window === "undefined") return;
    window.sessionStorage.setItem(STORAGE_KEY, JSON.stringify(items));
  }, [items]);

  const value = useMemo<PendingChangesValue>(
    () => ({
      items,
      offer: (item) =>
        setItems((current) => [
          ...current
            .filter((entry) => entry.token !== item.token)
            .map((entry) => ({ ...entry, dialogOpen: false })),
          { ...item, dialogOpen: true },
        ]),
      open: (token) =>
        setItems((current) =>
          current.map((entry) => ({ ...entry, dialogOpen: entry.token === token })),
        ),
      close: (token) =>
        setItems((current) =>
          current.map((entry) => (entry.token === token ? { ...entry, dialogOpen: false } : entry)),
        ),
      update: (token, patch) =>
        setItems((current) =>
          current.map((entry) => (entry.token === token ? { ...entry, ...patch } : entry)),
        ),
      remove: (token) => setItems((current) => current.filter((entry) => entry.token !== token)),
      clear: () => setItems([]),
    }),
    [items],
  );

  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export function usePendingChanges(): PendingChangesValue {
  const ctx = useContext(Ctx);
  if (!ctx) {
    throw new Error("usePendingChanges must be used inside PendingChangesProvider");
  }
  return ctx;
}
