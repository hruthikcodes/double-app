/** Thin fetch wrapper for the NextBanyan API (cookie auth, error envelope, one silent refresh). */

import { isSomeoneElse, switchedTo } from "./session";

export type ApiErrorBody = {
  error: { code: string; message: string; details?: unknown };
};

export class ApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly details: unknown;

  constructor(status: number, code: string, message: string, details?: unknown) {
    super(message);
    this.status = status;
    this.code = code;
    this.details = details;
  }
}

export type Page<T> = { items: T[]; total: number; page: number; page_size: number };

type Query = Record<string, string | number | boolean | null | undefined | string[]>;
type Options = {
  method?: "GET" | "POST" | "PUT" | "PATCH" | "DELETE";
  body?: unknown;
  query?: Query;
  signal?: AbortSignal;
};

const BASE = "/api/v1";
const NO_REFRESH = ["/auth/login", "/auth/signup", "/auth/refresh", "/auth/logout"];

let refreshing: Promise<string | null> | null = null;

/** Resolves to the id of the account we're logged in to, or null when we aren't any more. */
function refreshSession(): Promise<string | null> {
  refreshing ??= fetch(`${BASE}/auth/refresh`, { method: "POST", credentials: "include" })
    .then(async (r) => (r.ok ? ((await r.json()) as { user: { id: string } }).user.id : null))
    .catch(() => null)
    .finally(() => {
      refreshing = null;
    });
  return refreshing;
}

export function buildUrl(path: string, query?: Query): string {
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(query ?? {})) {
    if (value == null || value === "") continue;
    if (Array.isArray(value)) value.forEach((v) => params.append(key, v));
    else params.set(key, String(value));
  }
  const qs = params.toString();
  return `${BASE}${path}${qs ? `?${qs}` : ""}`;
}

async function toError(res: Response): Promise<ApiError> {
  try {
    const data = (await res.json()) as Partial<ApiErrorBody>;
    if (data.error) {
      return new ApiError(res.status, data.error.code, data.error.message, data.error.details);
    }
  } catch {
    /* non-JSON error body */
  }
  const message =
    res.status >= 500
      ? "The server had a problem. Please try again in a moment."
      : "Request failed.";
  return new ApiError(res.status, "http_error", message);
}

export async function api<T>(path: string, options: Options = {}): Promise<T> {
  const { method = "GET", body, query, signal } = options;
  const init: RequestInit = { method, credentials: "include", signal, headers: {} };
  if (body instanceof FormData) {
    init.body = body;
  } else if (body !== undefined) {
    (init.headers as Record<string, string>)["Content-Type"] = "application/json";
    init.body = JSON.stringify(body);
  }

  let res: Response;
  try {
    res = await fetch(buildUrl(path, query), init);
  } catch {
    throw new ApiError(0, "network_error", "Can't reach NextBanyan. Check your connection and try again.");
  }

  if (res.status === 401 && !NO_REFRESH.includes(path)) {
    const account = await refreshSession();
    if (account && isSomeoneElse(account)) {
      // An admin's time in someone's account is over, and this was meant for that account.
      switchedTo(account);
      window.location.assign("/admin");
      return new Promise<never>(() => {});
    }
    if (account) res = await fetch(buildUrl(path, query), init);
  }
  if (!res.ok) throw await toError(res);
  if (res.status === 204) return undefined as T;
  const type = res.headers.get("content-type") ?? "";
  return (type.includes("application/json") ? await res.json() : await res.text()) as T;
}

export function errorMessage(err: unknown, fallback = "Something went wrong."): string {
  if (err instanceof ApiError) return err.message;
  if (err instanceof Error && err.message) return err.message;
  return fallback;
}
