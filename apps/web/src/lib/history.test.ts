import { expect, it } from "vitest";
import { canRequestReview, historyPage } from "./history";

it("retains public cursors and recovers only the stale page, never an authorization or service failure", () => {
  const data = { items: [{ title: "Evening shift" }], next_cursor: "next" };
  expect(historyPage({ response: new Response(), data }, "previous")).toEqual(data);
  const error = { type: "about:blank", code: "invalid_cursor", status: 400 };
  const stale = { response: new Response(null, { status: 400 }), error };
  expect(historyPage(stale, "old")).toEqual({ items: [] });
  expect(() => historyPage(stale, undefined)).toThrow();
  expect(() => historyPage({ ...stale, error: { ...error, code: "validation-error" } }, "old")).toThrow();
  for (const status of [403, 503]) {
    expect(() => historyPage({ response: new Response(null, { status }), error }, "old")).toThrow();
  }
});

it("only offers human review for a completed session within the API's review window", () => {
  const now = Date.parse("2026-12-20T05:00:00Z");
  expect(canRequestReview("2026-12-06T08:30:00+03:30", now)).toBe(true);
  expect(canRequestReview("2026-12-06T04:59:59.999Z", now)).toBe(false);
  expect(canRequestReview("2026-12-20T05:00:01Z", now)).toBe(false);
  expect(canRequestReview(null, now)).toBe(false);
  expect(canRequestReview("unavailable", now)).toBe(false);
});
