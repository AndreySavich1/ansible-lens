import { readStoredEnvironment } from "@/lib/types";

export const ACT_AS_KEY = "ax.actAs";

export function clearActAs(): void {
  if (typeof window === "undefined") return;
  window.localStorage.removeItem(ACT_AS_KEY);
  window.localStorage.removeItem("ax.user");
}

const API_BASE = (import.meta.env["VITE_API_URL"] as string | undefined)?.replace(/\/$/, "") || "";

export class ApiError extends Error {
  status: number;
  body: unknown;

  constructor(status: number, message: string, body?: unknown) {
    super(message);
    this.status = status;
    this.body = body;
  }
}

function authHeaders(): Record<string, string> {
  const headers: Record<string, string> = { Accept: "application/json" };
  if (typeof window !== "undefined") {
    const actAs = window.localStorage.getItem(ACT_AS_KEY);
    if (actAs) headers["X-User-Id"] = actAs;
    headers["X-Environment"] = readStoredEnvironment();
  }
  return headers;
}

async function parseError(response: Response, path: string): Promise<ApiError> {
  let body: unknown = undefined;
  try {
    body = await response.json();
  } catch {
    body = await response.text();
  }
  return new ApiError(response.status, `API ${response.status} ${path}`, body);
}

export async function apiGetBlob(path: string): Promise<Blob> {
  if (typeof window === "undefined") {
    throw new ApiError(0, `SSR skipped ${path}`);
  }
  const url = `${API_BASE}${path.startsWith("/") ? path : `/${path}`}`;
  const response = await fetch(url, {
    headers: authHeaders(),
    credentials: "include",
  });
  if (!response.ok) {
    throw await parseError(response, path);
  }
  return response.blob();
}

export async function apiGet<T>(path: string): Promise<T> {
  if (typeof window === "undefined") {
    throw new ApiError(0, `SSR skipped ${path}`);
  }
  const url = `${API_BASE}${path.startsWith("/") ? path : `/${path}`}`;
  const response = await fetch(url, {
    headers: authHeaders(),
    credentials: "include",
  });
  if (!response.ok) {
    throw await parseError(response, path);
  }
  return response.json() as Promise<T>;
}

export async function apiPost<T>(path: string, body?: unknown): Promise<T> {
  const url = `${API_BASE}${path.startsWith("/") ? path : `/${path}`}`;
  const headers = { ...authHeaders(), "Content-Type": "application/json" };
  const init: RequestInit = {
    method: "POST",
    headers,
    credentials: "include",
  };
  if (body !== undefined) {
    init.body = JSON.stringify(body);
  }
  const response = await fetch(url, init);
  if (!response.ok) {
    throw await parseError(response, path);
  }
  return response.json() as Promise<T>;
}

export async function apiPatch<T>(path: string, body?: unknown): Promise<T> {
  const url = `${API_BASE}${path.startsWith("/") ? path : `/${path}`}`;
  const headers = { ...authHeaders(), "Content-Type": "application/json" };
  const init: RequestInit = {
    method: "PATCH",
    headers,
    credentials: "include",
  };
  if (body !== undefined) {
    init.body = JSON.stringify(body);
  }
  const response = await fetch(url, init);
  if (!response.ok) {
    throw await parseError(response, path);
  }
  return response.json() as Promise<T>;
}

export async function apiPut<T>(path: string, body?: unknown): Promise<T> {
  const url = `${API_BASE}${path.startsWith("/") ? path : `/${path}`}`;
  const headers = { ...authHeaders(), "Content-Type": "application/json" };
  const init: RequestInit = {
    method: "PUT",
    headers,
    credentials: "include",
  };
  if (body !== undefined) {
    init.body = JSON.stringify(body);
  }
  const response = await fetch(url, init);
  if (!response.ok) {
    throw await parseError(response, path);
  }
  return response.json() as Promise<T>;
}

export async function apiDelete<T>(path: string): Promise<T> {
  const url = `${API_BASE}${path.startsWith("/") ? path : `/${path}`}`;
  const response = await fetch(url, {
    method: "DELETE",
    headers: authHeaders(),
    credentials: "include",
  });
  if (!response.ok) {
    throw await parseError(response, path);
  }
  return response.json() as Promise<T>;
}

export function authLoginUrl(loginPath: string): string {
  const origin = typeof window !== "undefined" ? window.location.origin : "";
  const base = `${API_BASE}${loginPath}`;
  const sep = base.includes("?") ? "&" : "?";
  return `${base}${sep}redirect_origin=${encodeURIComponent(origin)}`;
}
