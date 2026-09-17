import type { ApiError } from "@/types";

// Same-origin base: next.config.ts rewrites /api/v1/* to the backend service.
const BASE = "/api/v1";

export class ApiRequestError extends Error {
  code: string;
  status: number;
  retryable: boolean;

  constructor(status: number, error: ApiError) {
    super(error.message);
    this.code = error.code;
    this.status = status;
    this.retryable = error.retryable;
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${BASE}${path}`, {
    credentials: "include",
    ...init,
    headers: { "Content-Type": "application/json", ...init?.headers },
  });

  if (!response.ok) {
    let error: ApiError = {
      code: "UNKNOWN",
      message: `Request failed with status ${response.status}`,
      retryable: response.status >= 500,
    };
    try {
      const body = await response.json();
      if (body?.error?.message) error = { ...error, ...body.error };
      else if (typeof body?.detail === "string") error.message = body.detail;
    } catch {
      // Non-JSON error body; keep the generic envelope.
    }
    throw new ApiRequestError(response.status, error);
  }
  if (response.status === 204) return undefined as T;
  return response.json() as Promise<T>;
}

export const api = {
  get: <T>(path: string) => request<T>(path),
  post: <T>(path: string, body?: unknown) =>
    request<T>(path, { method: "POST", body: body === undefined ? undefined : JSON.stringify(body) }),
  patch: <T>(path: string, body: unknown) => request<T>(path, { method: "PATCH", body: JSON.stringify(body) }),
  del: <T>(path: string) => request<T>(path, { method: "DELETE" }),
};
