// @vitest-environment node
import { NextRequest } from "next/server";
import { describe, expect, it, vi } from "vitest";

vi.mock("next-intl/middleware", () => ({ default: () => () => new Response(null, { status: 200 }) as never }));
vi.mock("./lib/keep-internal", () => ({ keepInternal: (response: Response) => response }));

import proxy from "./proxy";

const at = (path: string, cookies: Record<string, string> = {}) => {
  const headers = new Headers();
  const jar = Object.entries(cookies)
    .map(([k, v]) => `${k}=${v}`)
    .join("; ");
  if (jar) headers.set("cookie", jar);
  return new NextRequest(`http://sohbat.localhost:3800${path}`, { headers });
};

describe("the session gate", () => {
  it("lets the public pages through", () => {
    for (const path of ["/", "/fa", "/en/practice", "/practice/tpl_customer_support", "/fa/practice/tpl_x"]) {
      expect(proxy(at(path)).status).toBe(200);
    }
  });

  it("asks the renewal route first, because a page never sees the refresh token, and comes back to where the person was", () => {
    for (const path of [
      "/org/kits",
      "/fa/org/interviews/int_1",
      "/me/interviews",
      "/practice/plan",
      "/en/practice/sessions/ses_1",
    ]) {
      const response = proxy(at(`${path}?x=1`));
      expect(response.status).toBe(307);
      const target = new URL(response.headers.get("location") ?? "");
      expect(target.pathname).toBe("/api/auth/refresh");
      expect(target.searchParams.get("returnTo")).toBe(`${path}?x=1`);
    }
  });

  it("lets a signed-in person through", () => {
    expect(proxy(at("/org/kits", { sohbat_session: "t" })).status).toBe(200);
  });
});
