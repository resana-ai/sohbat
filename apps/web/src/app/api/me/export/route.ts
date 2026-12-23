import { type NextRequest, NextResponse } from "next/server";
import { ORG_COOKIE, SESSION_COOKIE } from "@/lib/constants";
import { env } from "@/lib/env";

/** Everything Sohbat holds on the signed-in person, as a file (the same package as a data request). */
export async function GET(request: NextRequest) {
  const token = request.cookies.get(SESSION_COOKIE)?.value;
  if (!token) return NextResponse.redirect(new URL("/api/auth/login", request.url));
  const org = request.cookies.get(ORG_COOKIE)?.value;
  const response = await fetch(`${env().API_INTERNAL_URL}/v1/me/export`, {
    headers: { Authorization: `Bearer ${token}`, ...(org ? { "X-Resana-Org": org } : {}) },
    cache: "no-store",
  });
  return new NextResponse(response.body, {
    status: response.status,
    headers: {
      "Content-Type": "application/json",
      "Content-Disposition": 'attachment; filename="sohbat-my-data.json"',
    },
  });
}
