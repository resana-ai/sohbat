"use client";

import { DEVICE_KEY, sessionKey } from "./constants";

export interface Problem {
  type: string;
  title: string;
  status: number;
  detail?: string | null;
  code: string;
  trace_id?: string;
}

export class ApiProblem extends Error {
  constructor(public readonly problem: Problem) {
    super(problem.title);
  }
}

/** Preserve the original code while matching both API snake_case and RFC problem slugs. */
export function problemSlug(problem: Problem): string {
  return typeof problem.code === "string" ? problem.code.replaceAll("_", "-") : "other";
}

/** This browser's device id: opening the session on a second device closes the first (spec §3). */
export function deviceId(): string {
  try {
    let id = localStorage.getItem(DEVICE_KEY);
    if (!id) {
      id = `d${crypto.randomUUID().replace(/-/g, "").slice(0, 16)}`;
      localStorage.setItem(DEVICE_KEY, id);
    }
    return id;
  } catch {
    return `d${Math.random().toString(36).slice(2, 12)}`;
  }
}

export interface Joined {
  session_id: string;
  session_token: string;
  mode: string;
  transport: string;
  resumed: boolean;
  recording: boolean;
  device_id?: string;
  /** Present when the interview runs over the media server (voice modes); text otherwise. */
  livekit?: import("./media").MediaJoin | null;
}

export function saveSession(token: string, value: Joined): void {
  try {
    sessionStorage.setItem(sessionKey(token), JSON.stringify(value));
  } catch {
    /* private mode: the page still works until it is reloaded */
  }
}

export function loadSession(token: string): Joined | null {
  try {
    const raw = sessionStorage.getItem(sessionKey(token));
    return raw ? (JSON.parse(raw) as Joined) : null;
  } catch {
    return null;
  }
}

export async function call<T>(path: string, init: RequestInit & { json?: unknown; bearer?: string } = {}): Promise<T> {
  const headers = new Headers(init.headers);
  if (init.json !== undefined) headers.set("content-type", "application/json");
  if (init.bearer) headers.set("authorization", `Bearer ${init.bearer}`);
  if ((init.method ?? "GET") === "POST") headers.set("idempotency-key", crypto.randomUUID());
  headers.set("accept-language", document.documentElement.lang || "fa");
  const response = await fetch(`/api/v1${path}`, {
    ...init,
    headers,
    body: init.json !== undefined ? JSON.stringify(init.json) : init.body,
  });
  if (response.status === 204) return undefined as T;
  const text = await response.text();
  const body = text ? JSON.parse(text) : undefined;
  if (!response.ok) throw new ApiProblem(body as Problem);
  return body as T;
}

/** Choices made on the invitation page that the pre-check needs (kept for this tab only). */
export interface Prefs {
  textMode: boolean;
  accommodations: string[];
}

export function savePrefs(token: string, prefs: Prefs): void {
  try {
    sessionStorage.setItem(`sohbat.prefs.${token}`, JSON.stringify(prefs));
  } catch {
    /* the pre-check just starts with its own suggestion */
  }
}

export function loadPrefs(token: string): Prefs {
  try {
    const raw = sessionStorage.getItem(`sohbat.prefs.${token}`);
    return raw ? (JSON.parse(raw) as Prefs) : { textMode: false, accommodations: [] };
  } catch {
    return { textMode: false, accommodations: [] };
  }
}

/** Only after the server confirms withdrawal. Leave any other interview alone. */
export function clearInvitation(token: string): void {
  try {
    sessionStorage.removeItem(sessionKey(token));
    sessionStorage.removeItem(`sohbat.prefs.${token}`);
  } catch {
    // The server has already recorded the withdrawal, even in private browsing.
  }
}

/** Raw bytes (an audio answer) to an endpoint that takes the body as it is. */
export async function putBlob(path: string, blob: Blob, bearer: string): Promise<void> {
  const response = await fetch(`/api/v1${path}`, {
    method: "PUT",
    headers: {
      authorization: `Bearer ${bearer}`,
      "content-type": blob.type || "audio/webm",
      "idempotency-key": crypto.randomUUID(),
    },
    body: blob,
  });
  if (!response.ok) {
    const text = await response.text();
    throw new ApiProblem(
      text
        ? (JSON.parse(text) as Problem)
        : { type: "about:blank", title: "upload", status: response.status, code: "upload" },
    );
  }
}

class UploadStopped extends Error {}

function receivedBytes(response: Response, size: number, patch: boolean): number {
  if (!response.ok && !(patch && response.status === 409)) {
    if (response.status >= 500 || [408, 429].includes(response.status)) {
      throw new Error("upload-interrupted");
    }
    throw new UploadStopped("upload-stopped");
  }
  const offset = response.headers.get("upload-offset");
  const total = response.headers.get("upload-length");
  if (!offset || !/^\d+$/.test(offset) || Number(offset) > size || (total !== null && total !== String(size))) {
    throw new UploadStopped("invalid-upload-offset");
  }
  return Number(offset);
}

/**
 * Resumable upload (tus-style): ask the server how much it has, send the rest in pieces, and after a
 * dropped connection ask again and continue from there. Gives up only after a long run of failures.
 */
export async function uploadBlob(
  uploadId: string,
  blob: Blob,
  bearer: string,
  onProgress: (sent: number, total: number) => void,
  chunk = 256 * 1024,
  signal?: AbortSignal,
): Promise<void> {
  const url = `/api/v1/uploads/${uploadId}`;
  const auth = { authorization: `Bearer ${bearer}` };
  if (!Number.isSafeInteger(chunk) || chunk <= 0) throw new UploadStopped("invalid-chunk");
  let offset = 0;
  let highWater = 0;
  let resume = true;
  let failures = 0;
  while (resume || offset < blob.size) {
    signal?.throwIfAborted();
    try {
      if (resume) {
        const head = await fetch(url, { method: "HEAD", headers: auth, cache: "no-store", signal });
        offset = receivedBytes(head, blob.size, false);
        resume = false;
        if (offset === blob.size) {
          onProgress(offset, blob.size);
          return;
        }
      }
      const piece = blob.slice(offset, offset + chunk);
      const response = await fetch(url, {
        method: "PATCH",
        headers: {
          ...auth,
          "content-type": "application/offset+octet-stream",
          "upload-offset": String(offset),
          "tus-resumable": "1.0.0",
        },
        body: piece,
        signal,
      });
      // A 409 without an offset can mean a closed session. Never resend blindly.
      const next = receivedBytes(response, blob.size, true);
      if (next <= Math.max(offset, highWater)) throw new Error("upload-stalled");
      highWater = offset = next;
      failures = 0;
      onProgress(offset, blob.size);
    } catch (error) {
      if (error instanceof UploadStopped || signal?.aborted) throw error;
      failures += 1;
      if (failures > 8) throw new Error("upload-failed");
      resume = true;
      await new Promise((resolve) => setTimeout(resolve, Math.min(1000 * 2 ** failures, 15000)));
    }
  }
}
