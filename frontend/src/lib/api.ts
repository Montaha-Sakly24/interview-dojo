// Small typed client for the FastAPI backend.
// - Adds the access token to every request.
// - On a 401, uses the refresh token once to get a new pair, then retries.
// - Turns the backend's {"error": {"code", "message"}} body into an ApiError.

import type { TokenPair } from "./types";

export const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000/api/v1";

const ACCESS = "dojo.access";
const REFRESH = "dojo.refresh";

export class ApiError extends Error {
  constructor(
    public status: number,
    public code: string,
    message: string,
  ) {
    super(message);
  }
}

export const tokens = {
  get access() {
    return typeof window === "undefined" ? null : localStorage.getItem(ACCESS);
  },
  get refresh() {
    return typeof window === "undefined" ? null : localStorage.getItem(REFRESH);
  },
  save(pair: TokenPair) {
    localStorage.setItem(ACCESS, pair.access_token);
    localStorage.setItem(REFRESH, pair.refresh_token);
  },
  clear() {
    localStorage.removeItem(ACCESS);
    localStorage.removeItem(REFRESH);
  },
};

// Several requests can get a 401 at the same time: they share one refresh call.
let refreshing: Promise<boolean> | null = null;

async function refreshTokens(): Promise<boolean> {
  const refresh = tokens.refresh;
  if (!refresh) return false;
  refreshing ??= fetch(`${API_URL}/auth/refresh`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ refresh_token: refresh }),
  })
    .then(async (res) => {
      if (!res.ok) return false;
      tokens.save(await res.json());
      return true;
    })
    .catch(() => false)
    .finally(() => {
      refreshing = null;
    });
  return refreshing;
}

async function toError(res: Response): Promise<ApiError> {
  try {
    const body = await res.json();
    if (body?.error) return new ApiError(res.status, body.error.code, body.error.message);
    // FastAPI's own validation errors: {"detail": [{"msg": ...}]}
    if (Array.isArray(body?.detail)) {
      return new ApiError(res.status, "validation_error", body.detail.map((d: { msg: string }) => d.msg).join(" "));
    }
  } catch {
    // not JSON
  }
  return new ApiError(res.status, "http_error", `Request failed (${res.status}).`);
}

export async function api<T>(path: string, init: RequestInit = {}, retry = true): Promise<T> {
  const headers = new Headers(init.headers);
  if (tokens.access) headers.set("Authorization", `Bearer ${tokens.access}`);
  if (init.body && !(init.body instanceof FormData) && !(init.body instanceof URLSearchParams)) {
    headers.set("Content-Type", "application/json");
  }

  let res: Response;
  try {
    res = await fetch(`${API_URL}${path}`, { ...init, headers });
  } catch {
    throw new ApiError(0, "network_error", "Can't reach the API. Is the backend running?");
  }

  if (res.status === 401 && retry && (await refreshTokens())) {
    return api<T>(path, init, false);
  }
  if (!res.ok) {
    if (res.status === 401) tokens.clear();
    throw await toError(res);
  }
  return (res.status === 204 ? undefined : await res.json()) as T;
}

export const json = (body: unknown): RequestInit => ({ method: "POST", body: JSON.stringify(body) });
