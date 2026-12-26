// @vitest-environment node
import { NextRequest } from "next/server";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { seal } from "@/lib/oidc";

vi.stubEnv("APP_URL", "http://sohbat.localhost:3800");
vi.stubEnv("OIDC_ISSUER", "http://core.localhost:8080");

const DISCOVERY = {
  authorization_endpoint: "http://core.localhost:8080/oauth/authorize",
  token_endpoint: "http://core.localhost:8080/oauth/token",
  end_session_endpoint: "http://core.localhost:8080/oauth/logout",
};

const calls: { url: string; body?: string }[] = [];
let tokenAnswer: { status: number; body: unknown } = { status: 200, body: {} };

beforeEach(() => {
  calls.length = 0;
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: string | URL, init?: RequestInit) => {
      const url = String(input);
      calls.push({ url, body: init?.body ? String(init.body) : undefined });
      if (url.endsWith("/.well-known/openid-configuration")) return Response.json(DISCOVERY);
      if (url.endsWith("/oauth/token")) return Response.json(tokenAnswer.body, { status: tokenAnswer.status });
      if (url.endsWith("/v1/me")) return Response.json({ org_id: "org_1", orgs: ["org_1"] });
      return new Response(null, { status: 204 });
    }),
  );
});
afterEach(() => vi.unstubAllGlobals());

const request = (path: string, cookies: Record<string, string> = {}, method = "GET") =>
  new NextRequest(`http://sohbat.localhost:3800${path}`, {
    method,
    headers: {
      cookie: Object.entries(cookies)
        .map(([k, v]) => `${k}=${v}`)
        .join("; "),
    },
  });

describe("signing in", () => {
  it("starts an authorization code flow with PKCE, the product's own client and offline access", async () => {
    const { GET } = await import("./api/auth/login/route");
    const response = await GET(request("/api/auth/login?returnTo=/org/kits"));
    const target = new URL(response.headers.get("location") ?? "");
    expect(target.origin + target.pathname).toBe("http://core.localhost:8080/oauth/authorize");
    expect(target.searchParams.get("client_id")).toBe("sohbat-web");
    expect(target.searchParams.get("code_challenge_method")).toBe("S256");
    expect(target.searchParams.get("redirect_uri")).toBe("http://sohbat.localhost:3800/api/auth/callback");
    expect(target.searchParams.get("scope")).toContain("offline_access");
    expect(response.headers.get("set-cookie")).toContain("sohbat_oidc=");
  });

  it("keeps the access token and the refresh token in httpOnly cookies of the product", async () => {
    tokenAnswer = { status: 200, body: { access_token: "at", refresh_token: "rt", expires_in: 900 } };
    const pending = await seal({ state: "s1", verifier: "v1", returnTo: "/org/kits" });
    const { GET } = await import("./api/auth/callback/route");
    const response = await GET(request("/api/auth/callback?code=c&state=s1", { sohbat_oidc: pending }));
    expect(response.headers.get("location")).toBe("http://sohbat.localhost:3800/org/kits");
    const set = response.headers.getSetCookie();
    const named = (name: string) => set.find((c) => c.startsWith(`${name}=`)) ?? "";
    expect(named("sohbat_session")).toMatch(/^sohbat_session=at;/);
    expect(named("sohbat_session")).toMatch(/HttpOnly/i);
    expect(named("sohbat_refresh")).toMatch(/^sohbat_refresh=rt;/);
    expect(named("sohbat_refresh")).toMatch(/HttpOnly/i);
    expect(named("sohbat_refresh")).toContain("Path=/api/auth");
    expect(named("sohbat_org")).toContain("org_1");
    expect(set.some((c) => c.startsWith("resana_"))).toBe(false);
    expect(calls.find((c) => c.url.endsWith("/oauth/token"))?.body).toContain("code_verifier=v1");
  });

  it("refuses a callback whose state does not match", async () => {
    const pending = await seal({ state: "s1", verifier: "v1", returnTo: "/" });
    const { GET } = await import("./api/auth/callback/route");
    const response = await GET(request("/api/auth/callback?code=c&state=other", { sohbat_oidc: pending }));
    expect(response.headers.get("location")).toContain("auth=failed");
  });
});

describe("staying signed in", () => {
  it("swaps the refresh token for a new pair and returns to the page", async () => {
    tokenAnswer = { status: 200, body: { access_token: "at2", refresh_token: "rt2", expires_in: 900 } };
    const { GET } = await import("./api/auth/refresh/route");
    const response = await GET(request("/api/auth/refresh?returnTo=/org/usage", { sohbat_refresh: "rt" }));
    expect(response.headers.get("location")).toBe("http://sohbat.localhost:3800/org/usage");
    const cookies = response.headers.getSetCookie().join("\n");
    expect(cookies).toContain("sohbat_session=at2");
    expect(cookies).toContain("sohbat_refresh=rt2");
    expect(calls.find((c) => c.url.endsWith("/oauth/token"))?.body).toContain("grant_type=refresh_token");
  });

  it("signs in again when the refresh token is refused or missing", async () => {
    tokenAnswer = { status: 400, body: { error: "invalid_grant" } };
    const { GET } = await import("./api/auth/refresh/route");
    for (const jar of [{ sohbat_refresh: "refused" }, {}] as Record<string, string>[]) {
      const response = await GET(request("/api/auth/refresh?returnTo=/org/usage", jar));
      expect(new URL(response.headers.get("location") ?? "").pathname).toBe("/api/auth/login");
    }
  });

  it("never follows a return path that leaves the site", async () => {
    tokenAnswer = { status: 200, body: { access_token: "a", expires_in: 900 } };
    const { GET } = await import("./api/auth/refresh/route");
    const response = await GET(request("/api/auth/refresh?returnTo=https://evil.example", { sohbat_refresh: "rt" }));
    expect(response.headers.get("location")).toBe("http://sohbat.localhost:3800/");
  });
});

describe("signing out", () => {
  it("revokes the refresh token at Core, clears the cookies and ends the Core session", async () => {
    const { POST } = await import("./api/auth/logout/route");
    const response = await POST(request("/api/auth/logout", { sohbat_refresh: "rt", sohbat_session: "at" }, "POST"));
    expect(response.status).toBe(303);
    expect(response.headers.get("location")).toContain("/oauth/logout");
    expect(calls.some((c) => c.url.endsWith("/oauth/revoke") && c.body?.includes("token=rt"))).toBe(true);
    const cleared = response.headers.getSetCookie().join("\n");
    expect(cleared).toMatch(/sohbat_session=;/);
    expect(cleared).toMatch(/sohbat_refresh=;/);
  });
});
