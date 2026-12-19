import { type NextRequest, NextResponse } from "next/server";

const API = process.env.API_INTERNAL_URL ?? "http://localhost:8800";
const FORWARD = [
  "authorization",
  "content-type",
  "idempotency-key",
  "accept-language",
  "upload-offset",
  "upload-length",
  "tus-resumable",
  "if-match",
];
const BACK = [
  "content-type",
  "etag",
  "upload-offset",
  "upload-length",
  "tus-resumable",
  "retry-after",
  "ratelimit-remaining",
  "cache-control",
];

/** The room talks to the product API through its own origin (no CORS, one cookie-less hop). */
async function handle(request: NextRequest, context: { params: Promise<{ path: string[] }> }) {
  const { path } = await context.params;
  const url = new URL(`/v1/${path.join("/")}`, API);
  url.search = request.nextUrl.search;
  const headers = new Headers();
  for (const name of FORWARD) {
    const value = request.headers.get(name);
    if (value) headers.set(name, value);
  }
  const forwarded = request.headers.get("x-forwarded-for") ?? request.headers.get("x-real-ip");
  if (forwarded) headers.set("x-forwarded-for", forwarded);
  const hasBody = !["GET", "HEAD"].includes(request.method);
  const response = await fetch(url, {
    method: request.method,
    headers,
    body: hasBody ? await request.arrayBuffer() : undefined,
    cache: "no-store",
  });
  const out = new Headers();
  for (const name of BACK) {
    const value = response.headers.get(name);
    if (value) out.set(name, value);
  }
  return new NextResponse(request.method === "HEAD" ? null : response.body, { status: response.status, headers: out });
}

export { handle as GET, handle as POST, handle as PUT, handle as PATCH, handle as DELETE, handle as HEAD };
