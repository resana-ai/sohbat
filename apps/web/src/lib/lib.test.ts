// @vitest-environment node
import { describe, expect, it } from "vitest";
import { clock, pick } from "./time";
import { flag, int, latin, list, rials, text } from "./form";
import { formatter } from "./format";
import { keepInternal } from "./keep-internal";
import { pkceChallenge, randomToken, safeReturnTo, seal, unseal } from "./oidc";
import { isProblem } from "./api/client";
import { SESSION_COOKIE, ORG_COOKIE, OIDC_COOKIE, REFRESH_COOKIE } from "./constants";

describe("cookies", () => {
  it("never use Core's names: they carry the product", () => {
    for (const name of [SESSION_COOKIE, ORG_COOKIE, OIDC_COOKIE, REFRESH_COOKIE]) {
      expect(name.startsWith("sohbat_")).toBe(true);
      expect(["resana_session", "resana_csrf", "resana_locale", "resana_federation"]).not.toContain(name);
    }
  });
});

describe("time", () => {
  it("shows the moment a quote starts", () => {
    expect(clock(83_000)).toBe("1:23");
    expect(clock(-5)).toBe("0:00");
  });
  it("picks the text of the reader's language and falls back to the other", () => {
    expect(pick("en", "فارسی", "English")).toBe("English");
    expect(pick("fa", "فارسی", "English")).toBe("فارسی");
    expect(pick("fa", "", "English")).toBe("English");
    expect(pick("en", null, undefined)).toBe("");
  });
});

describe("form fields as people type them in Iran", () => {
  const form = (entries: Record<string, string | string[]>) => {
    const f = new FormData();
    for (const [k, v] of Object.entries(entries)) for (const x of Array.isArray(v) ? v : [v]) f.append(k, x);
    return f;
  };
  it("reads Persian digits and separators", () => {
    expect(latin("۱٬۲۳۴ ۵")).toBe("12345");
    expect(int(form({ n: "۱۵۰٬۰۰۰" }), "n")).toBe(150000);
    expect(int(form({ n: "abc" }), "n")).toBeUndefined();
    expect(rials(form({ n: "۱۲" }), "n")).toBe(120);
  });
  it("trims text and treats empty as missing; reads switches and lists", () => {
    expect(text(form({ a: "  x  " }), "a")).toBe("x");
    expect(text(form({ a: "   " }), "a")).toBeUndefined();
    expect(flag(form({ a: "on" }), "a")).toBe(true);
    expect(flag(form({}), "a")).toBe(false);
    expect(list(form({ m: ["voice", "", "text"] }), "m")).toEqual(["voice", "text"]);
  });
});

describe("display formats", () => {
  it("uses Persian digits and the Jalali calendar in Persian", () => {
    const f = formatter("fa");
    expect(f.digits(2026)).toBe("۲۰۲۶");
    expect(f.date("2026-12-17T10:00:00Z")).toMatch(/[۰-۹]/);
    expect(f.date(null)).toBe("—");
    expect(f.percent(0.5)).toMatch(/۵۰/);
    expect(formatter("en").digits(7)).toBe("7");
  });
});

describe("sign in with Resana", () => {
  it("only returns to a path of this site", () => {
    expect(safeReturnTo("/org/kits")).toBe("/org/kits");
    for (const bad of ["https://evil.example", "//evil.example", "/\\evil", "", null, undefined]) {
      expect(safeReturnTo(bad as string | null)).toBe("/");
    }
  });
  it("makes unguessable state and a PKCE challenge that is the S256 of the verifier", async () => {
    expect(randomToken()).not.toBe(randomToken());
    // RFC 7636 appendix B
    expect(await pkceChallenge("dBjftJeZ4CVP-mB92K27uhbUJU1p1r_wW1gFWFOEjXk")).toBe(
      "E9Melhoa2OwvFrEMTJguCHaoeK1t8URWbuGJSstw-cM",
    );
  });
  it("seals what it keeps in a cookie and refuses a tampered one", async () => {
    const sealed = await seal({ state: "s", verifier: "v", returnTo: "/x" });
    expect(await unseal(sealed)).toEqual({ state: "s", verifier: "v", returnTo: "/x" });
    expect(await unseal(`${sealed.slice(0, -2)}xx`)).toBeNull();
    expect(await unseal(undefined)).toBeNull();
    expect(await unseal("nonsense")).toBeNull();
  });
});

describe("problems", () => {
  it("are recognised by their RFC 9457 shape", () => {
    expect(isProblem({ type: "https://sohbat.resana.ai/problems/x", status: 409 })).toBe(true);
    expect(isProblem({ detail: "x" })).toBe(false);
    expect(isProblem(null)).toBe(false);
  });
});

describe("the standalone server", () => {
  it("keeps a locale rewrite on its own origin", () => {
    const response = { headers: new Headers({ "x-middleware-rewrite": "http://0.0.0.0:3800/fa/practice" }) };
    const request = { url: "http://0.0.0.0:3800/practice", nextUrl: { origin: "http://0.0.0.0:3800" } };
    const out = keepInternal(response as never, request as never);
    expect(out.headers.get("x-middleware-rewrite")).toBe("http://0.0.0.0:3800/fa/practice");
  });
});
