// @vitest-environment node
import { afterEach, expect, it, vi } from "vitest";
import { GET } from "./route";

const fetchPage = vi.hoisted(() => vi.fn());
vi.mock("@/lib/api/client", () => ({ api: async () => ({ GET: fetchPage }) }));
afterEach(() => fetchPage.mockReset());

it("passes only approved filters with a bounded page size and no shared cache", async () => {
  const data = { items: [], total: 0, next_cursor: null };
  fetchPage.mockResolvedValueOnce({ data, response: Response.json(data) });
  const response = await GET(
    new Request("https://site.test/api/kit-versions?q=team&version=2&status=retired&cursor=older&limit=100&org=other"),
  );
  expect(fetchPage).toHaveBeenCalledWith("/v1/kit-versions", {
    params: { query: { q: "team", version: "2", status: "retired", cursor: "older", limit: 12 } },
  });
  expect(response.headers.get("cache-control")).toContain("no-store");
  expect(await response.json()).toEqual(data);
});

it.each([401, 403, 422, 429])("preserves %i without forwarding internal error details", async (status) => {
  fetchPage.mockResolvedValueOnce({ error: { title: "internal" }, response: new Response(null, { status }) });
  const response = await GET(new Request("https://site.test/api/kit-versions"));
  expect(response.status).toBe(status);
  expect(await response.json()).toBeNull();
});

it("treats malformed or unreachable responses as retryable failures", async () => {
  const req = new Request("https://site.test/api/kit-versions");
  fetchPage.mockResolvedValueOnce({ response: Response.json({}) }).mockRejectedValueOnce(new Error("offline"));
  expect((await GET(req)).status).toBe(502);
  expect((await GET(req)).status).toBe(503);
});
