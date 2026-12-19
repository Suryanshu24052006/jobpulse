export type Status = "pending" | "up" | "down" | "paused";

export interface User {
  email: string;
  alert_webhook: string | null;
  status_slug: string;
}

export interface Check {
  ok: boolean;
  latency_ms: number | null;
  detail: string;
  created_at: string;
}

export interface Incident {
  id: number;
  cause: string;
  started_at: string;
  resolved_at: string | null;
}

export interface Monitor {
  id: number;
  name: string;
  kind: "http" | "heartbeat";
  url: string | null;
  ping_token: string;
  interval_seconds: number;
  grace_seconds: number;
  is_public: boolean;
  status: Status;
  last_checked_at: string | null;
  next_check_at: string | null;
  uptime_24h: number | null;
  recent: Check[];
}

export interface MonitorDetail extends Monitor {
  incidents: Incident[];
}

export interface PublicMonitor {
  name: string;
  status: Status;
  last_checked_at: string | null;
  uptime_7d: number | null;
}

export class ApiError extends Error {
  constructor(
    readonly status: number,
    message: string,
  ) {
    super(message);
  }
}

/** FastAPI sends a plain message, or a list when a form field is invalid. */
function readError(body: { detail?: string | { msg: string }[] } | null): string {
  if (typeof body?.detail === "string") return body.detail;
  if (Array.isArray(body?.detail)) {
    return body.detail.map((item) => item.msg.replace("Value error, ", "")).join(". ");
  }
  return "Something went wrong. Please try again.";
}

export async function api<T = void>(path: string, method = "GET", body?: unknown): Promise<T> {
  const response = await fetch(`/api${path}`, {
    method,
    headers: body === undefined ? undefined : { "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  // The login ran out while the page was open. Reloading brings back the login form.
  if (response.status === 401 && path !== "/me" && !path.startsWith("/auth/")) {
    window.location.reload();
  }
  if (!response.ok) {
    throw new ApiError(response.status, readError(await response.json().catch(() => null)));
  }
  return (response.status === 204 ? undefined : await response.json()) as T;
}

export const errorText = (error: unknown) =>
  error instanceof ApiError ? error.message : "Can't reach the server. Is it running?";
