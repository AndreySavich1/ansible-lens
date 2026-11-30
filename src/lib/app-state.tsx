import { createContext, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import {
  readStoredEnvironment,
  persistEnvironment,
  type EnvironmentId,
  type ProjectId,
} from "./types";
import { ACT_AS_KEY } from "./api/client";

interface AppState {
  project: ProjectId;
  environment: EnvironmentId;
  userId: string;
  /** False until the stored selection has been read from localStorage. */
  restored: boolean;
  setProject: (p: ProjectId) => void;
  setEnvironment: (e: EnvironmentId) => void;
  setUserId: (u: string) => void;
  searchOpen: boolean;
  setSearchOpen: (v: boolean) => void;
}

const Ctx = createContext<AppState | null>(null);

export function AppStateProvider({ children }: { children: ReactNode }) {
  const [project, setProjectState] = useState<ProjectId>("");
  const [environment, setEnvironmentState] = useState<EnvironmentId>(readStoredEnvironment);
  const [userId, setUserIdState] = useState<string>("");
  const [searchOpen, setSearchOpen] = useState(false);
  const [restored, setRestored] = useState(false);

  useEffect(() => {
    const p = window.localStorage.getItem("ax.project");
    const e = window.localStorage.getItem("ax.env") as EnvironmentId | null;
    window.localStorage.removeItem("ax.user");
    const u = window.localStorage.getItem(ACT_AS_KEY);
    if (p) setProjectState(p);
    if (e) setEnvironmentState(e);
    else persistEnvironment(readStoredEnvironment());
    if (u) setUserIdState(u);
    setRestored(true);
  }, []);

  const value = useMemo<AppState>(
    () => ({
      project,
      environment,
      userId,
      restored,
      searchOpen,
      setSearchOpen,
      setProject: (p) => {
        setProjectState(p);
        window.localStorage.setItem("ax.project", p);
      },
      setEnvironment: (e) => {
        setEnvironmentState(e);
        persistEnvironment(e);
      },
      setUserId: (u) => {
        setUserIdState(u);
        if (u) window.localStorage.setItem(ACT_AS_KEY, u);
        else window.localStorage.removeItem(ACT_AS_KEY);
      },
    }),
    [project, environment, userId, restored, searchOpen],
  );

  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export function useAppState() {
  const ctx = useContext(Ctx);
  if (!ctx) throw new Error("useAppState must be used inside AppStateProvider");
  return ctx;
}
