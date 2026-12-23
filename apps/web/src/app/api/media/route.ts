import { type NextRequest, NextResponse } from "next/server";
import { ORG_COOKIE, SESSION_COOKIE } from "@/lib/constants";
import { env } from "@/lib/env";

/** A five-minute playback link that starts at a quote; the browser plays it, nothing is downloaded. */
export async function GET(request: NextRequest) {
  const token = request.cookies.get(SESSION_COOKIE)?.value;
  const session = request.nextUrl.searchParams.get("session");
  if (!token || !session) return NextResponse.json({ error: "unauthenticated" }, { status: 401 });
  const org = request.cookies.get(ORG_COOKIE)?.value;
  const query = new URLSearchParams();
  for (const key of ["start_ms", "question_id"]) {
    const value = request.nextUrl.searchParams.get(key);
    if (value) query.set(key, value);
  }
  const response = await fetch(
    `${env().API_INTERNAL_URL}/v1/sessions/${encodeURIComponent(session)}/media-url?${query}`,
    {
      headers: { Authorization: `Bearer ${token}`, ...(org ? { "X-Resana-Org": org } : {}) },
      cache: "no-store",
    },
  );
  return new NextResponse(await response.text(), {
    status: response.status,
    headers: {
      "Content-Type": response.headers.get("content-type") ?? "application/json",
      "Cache-Control": "no-store",
    },
  });
}
