import "server-only";
import { cookies, headers as requestHeaders } from "next/headers";
import { redirect } from "next/navigation";
import { getLocale } from "next-intl/server";
import { ORG_COOKIE, SESSION_COOKIE } from "../constants";
import { env } from "../env";

/** RFC 9457 problem body returned by the API on errors. */
export interface Problem {
  type: string;
  title: string;
  status: number;
  detail?: string | null;
  code: string;
  trace_id?: string;
  errors?: { loc?: (string | number)[]; msg?: string }[];
  [extra: string]: unknown;
}

export function isProblem(value: unknown): value is Problem {
  return typeof value === "object" && value !== null && "type" in value && "status" in value;
}

export interface Result<T> {
  data?: T;
  error?: unknown;
  response: Response;
}

type Query = Record<string, string | number | boolean | undefined | null>;
interface Options {
  params?: { query?: Query };
  body?: unknown;
  headers?: Record<string, string>;
}

/**
 * A small client for this product's API. It runs on the server only: the access token stays in an
 * httpOnly cookie and never reaches the browser. Answers keep the shape ``{ data, error, response }``.
 */
export async function api() {
  const jar = await cookies();
  const token = jar.get(SESSION_COOKIE)?.value;
  const org = jar.get(ORG_COOKIE)?.value;
  const base: Record<string, string> = { "Accept-Language": await getLocale() };
  if (token) base.Authorization = `Bearer ${token}`;
  if (org) base["X-Resana-Org"] = org;

  async function call<T>(method: string, path: string, options: Options = {}): Promise<Result<T>> {
    const url = new URL(path, env().API_INTERNAL_URL);
    for (const [key, value] of Object.entries(options.params?.query ?? {})) {
      if (value !== undefined && value !== null && value !== "") url.searchParams.set(key, String(value));
    }
    const headers: Record<string, string> = { ...base, ...options.headers };
    let body: BodyInit | undefined;
    if (options.body !== undefined) {
      headers["Content-Type"] = "application/json";
      body = JSON.stringify(options.body);
    }
    const response = await fetch(url, { method, headers, body, cache: "no-store" });
    if (response.status === 401) {
      const target = (await requestHeaders()).get("x-resana-return-to");
      if (target) redirect("/api/auth/refresh?returnTo=" + encodeURIComponent(target));
    }
    const text = await response.text();
    let parsed: unknown;
    try {
      parsed = text ? JSON.parse(text) : undefined;
    } catch {
      parsed = undefined;
    }
    return response.ok ? { data: parsed as T, response } : { error: parsed, response };
  }

  return {
    GET: <T = Record<string, unknown>>(path: string, options?: Options) => call<T>("GET", path, options),
    POST: <T = Record<string, unknown>>(path: string, options?: Options) => call<T>("POST", path, options),
    PUT: <T = Record<string, unknown>>(path: string, options?: Options) => call<T>("PUT", path, options),
    PATCH: <T = Record<string, unknown>>(path: string, options?: Options) => call<T>("PATCH", path, options),
    DELETE: <T = Record<string, unknown>>(path: string, options?: Options) => call<T>("DELETE", path, options),
  };
}
