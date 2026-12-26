import { afterEach, expect, it, vi } from "vitest";
import { call, putBlob, uploadBlob } from "./api";

afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

const bytes = () => new Blob(["abcdef"]);
function at(offset: string, status: number = 200, length = "6") {
  const headers = new Headers({ "Upload-Length": length });
  if (offset) headers.set("Upload-Offset", offset);
  return new Response(null, { status, headers });
}

it("uses the stored offset, handles a server-confirmed advance and sends just the tail", async () => {
  const progress = vi.fn();
  const fetcher = vi
    .fn<typeof fetch>()
    .mockResolvedValueOnce(at("1"))
    .mockResolvedValueOnce(at("4", 409))
    .mockResolvedValueOnce(at("6", 204));
  vi.stubGlobal("fetch", fetcher);
  await uploadBlob("up_local", bytes(), "private", progress, 3);
  const [head, first, second] = fetcher.mock.calls.map(([, init]) => init!);
  expect(head).toMatchObject({ method: "HEAD", cache: "no-store" });
  expect(first).toMatchObject({ method: "PATCH", headers: { "upload-offset": "1", authorization: "Bearer private" } });
  expect(first!.body).toHaveProperty("size", 3);
  expect(second!.body).toHaveProperty("size", 2);
  expect(second!.headers).toMatchObject({ "upload-offset": "4" });
  expect(progress.mock.calls).toEqual([
    [4, 6],
    [6, 6],
  ]);
});

it("acknowledges an upload already completed in an earlier visit", async () => {
  const fetcher = vi.fn().mockResolvedValue(at("6"));
  vi.stubGlobal("fetch", fetcher);
  const progress = vi.fn();
  await uploadBlob("up_local", bytes(), "private", progress);
  expect(progress).toHaveBeenCalledWith(6, 6);
  expect(fetcher).toHaveBeenCalledTimes(1);
});

it.each([
  [403, "0", "6"],
  [404, "0", "6"],
  [409, "", "6"],
  [200, "7", "6"],
  [200, "-1", "6"],
  [200, "4.5", "6"],
  [200, "3", "7"],
  [200, "", "6"],
] as const)("does not send audio after an invalid HEAD result (%s, %s/%s)", async (status, offset, length) => {
  const fetcher = vi
    .fn()
    .mockResolvedValueOnce(at(offset, status, length))
    .mockResolvedValue(at("6", 204));
  vi.stubGlobal("fetch", fetcher);
  await expect(uploadBlob("up_local", bytes(), "private", vi.fn())).rejects.toThrow();
  expect(fetcher).toHaveBeenCalledTimes(1);
});

it.each([
  [401, "0"],
  [403, "0"],
  [404, "0"],
  [409, ""],
  [204, "7"],
] as const)("stops on a closed or malformed PATCH result (%s, %s)", async (status, offset) => {
  vi.useFakeTimers();
  const fetcher = vi
    .fn()
    .mockResolvedValueOnce(at("0"))
    .mockResolvedValueOnce(at(offset, status))
    .mockResolvedValue(at("6", 204));
  vi.stubGlobal("fetch", fetcher);
  const stopped = expect(uploadBlob("up_local", bytes(), "private", vi.fn())).rejects.toThrow();
  await vi.runAllTimersAsync();
  await stopped;
  expect(fetcher).toHaveBeenCalledTimes(2);
});

it("rechecks progress after timeouts, temporary failures and an interrupted response", async () => {
  vi.useFakeTimers();
  const fetcher = vi
    .fn<typeof fetch>()
    .mockRejectedValueOnce(new Error("offline"))
    .mockResolvedValueOnce(at("0", 429))
    .mockResolvedValueOnce(at("0"))
    .mockRejectedValueOnce(new Error("interrupted"))
    .mockResolvedValueOnce(at("3"))
    .mockResolvedValueOnce(at("6", 204));
  const progress = vi.fn();
  vi.stubGlobal("fetch", fetcher);
  const completion = uploadBlob("up_local", bytes(), "private", progress, 3);
  await vi.runAllTimersAsync();
  await completion;
  expect(fetcher.mock.calls.map(([, init]) => init?.method)).toEqual([
    "HEAD",
    "HEAD",
    "HEAD",
    "PATCH",
    "HEAD",
    "PATCH",
  ]);
  expect(fetcher.mock.calls[5]?.[1]?.headers).toMatchObject({ "upload-offset": "3" });
  expect(progress).toHaveBeenLastCalledWith(6, 6);
});

it("bounds a repeated no-progress conflict instead of resending forever", async () => {
  vi.useFakeTimers();
  let count = 0;
  const fetcher = vi.fn<typeof fetch>(async (_, init) => {
    // Fail the regression deterministically even against an unbounded old client.
    if (++count > 24) return at("6", 204);
    return at("0", init?.method === "HEAD" ? 200 : 409);
  });
  vi.stubGlobal("fetch", fetcher);
  const stopped = expect(uploadBlob("up_local", bytes(), "private", vi.fn())).rejects.toThrow("upload-failed");
  await vi.runAllTimersAsync();
  await stopped;
  expect(count).toEqual(18);
});

it("does not start an aborted transfer", async () => {
  const ctrl = new AbortController();
  ctrl.abort();
  const fetcher = vi.fn().mockResolvedValue(at("6", 204));
  vi.stubGlobal("fetch", fetcher);
  await expect(uploadBlob("up_local", bytes(), "private", vi.fn(), 2, ctrl.signal)).rejects.toThrow();
  expect(fetcher).not.toHaveBeenCalled();
});

it("preserves the response code on raw uploads and accepts empty 204 responses", async () => {
  const fetcher = vi
    .fn<typeof fetch>()
    .mockResolvedValueOnce(new Response(null, { status: 204 }))
    .mockResolvedValueOnce(new Response('{"title":"Consent withdrawn","code":"consent-required"}', { status: 403 }))
    .mockResolvedValueOnce(new Response(null, { status: 410 }))
    .mockResolvedValueOnce(new Response(null, { status: 204 }));
  vi.stubGlobal("fetch", fetcher);
  await putBlob("/local", bytes(), "private");
  expect(fetcher.mock.calls[0]?.[1]?.headers).toMatchObject({
    "content-type": "audio/webm",
    authorization: "Bearer private",
  });
  await expect(putBlob("/local", bytes(), "private")).rejects.toMatchObject({ problem: { code: "consent-required" } });
  await expect(putBlob("/local", bytes(), "private")).rejects.toMatchObject({ problem: { status: 410 } });
  await expect(call("/local", { method: "DELETE" })).resolves.toBeUndefined();
});
