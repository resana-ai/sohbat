import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, it, vi } from "vitest";
import { MESSAGES, renderUI } from "@/test/intl";
import { Preparation } from "./preparation";

const listen = vi.fn();
vi.mock("@/lib/netcheck", () => ({
  testMicrophone: (level: (volume: number) => void, ms: number, signal: AbortSignal) => listen(level, ms, signal),
}));
const policy = {
  text_always_available: true,
  max_answer_characters: 6000,
  max_recording_bytes: 41943040,
  slow_round_trip_ms: 600,
  low_downlink_kbps: 128,
};
afterEach(() => {
  vi.unstubAllGlobals();
  listen.mockReset();
});

it.each(["en", "fa"] as const)("measures the actual interview route only on request, in %s", async (locale) => {
  const user = userEvent.setup();
  const requests = vi.fn(async () => Response.json(policy));
  vi.stubGlobal("fetch", requests);
  const m = MESSAGES[locale];
  renderUI(<Preparation />, locale);
  expect(requests).not.toHaveBeenCalled();
  await user.click(screen.getByRole("button", { name: m.preparation.test }));
  expect(await screen.findByText(m.preparation.steady)).toBeVisible();
  expect(requests).toHaveBeenCalledTimes(3);
  expect(requests).toHaveBeenCalledWith(
    "/api/v1/public/room-preparation",
    expect.objectContaining({
      credentials: "omit",
      cache: "no-store",
      referrerPolicy: "no-referrer",
      body: undefined,
    }),
  );
  expect(listen).not.toHaveBeenCalled();
  expect(screen.getByText(locale === "en" ? /6000/ : /۶۰۰۰/)).toBeInTheDocument();
});

it("leaves the text option visible on a failed request and allows a fresh check", async () => {
  const user = userEvent.setup();
  const m = MESSAGES.en.preparation;
  const requests = vi.fn(async () => Response.json(policy)).mockResolvedValueOnce(new Response("", { status: 503 }));
  vi.stubGlobal("fetch", requests);
  renderUI(<Preparation />, "en");
  await user.click(screen.getByRole("button", { name: m.test }));
  expect(await screen.findByText(m.unreachable)).toBeVisible();
  expect(screen.getByText(m.text)).toBeVisible();
  await user.click(screen.getByRole("button", { name: m.retry }));
  expect(await screen.findByText(m.steady)).toBeVisible();
  expect(requests).toHaveBeenCalledTimes(4);
});

it("offers text for a slow connection even without an estimate of download speed", async () => {
  const user = userEvent.setup();
  const m = MESSAGES.en.preparation;
  let stamp = 0;
  const time = vi.spyOn(performance, "now").mockImplementation(() => stamp);
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => {
      stamp += 750;
      return Response.json(policy);
    }),
  );
  try {
    renderUI(<Preparation />, "en");
    await user.click(screen.getByRole("button", { name: m.test }));
    expect(await screen.findByText(m.slow)).toBeVisible();
    expect(screen.getByText(/750 ms/)).toBeVisible();
  } finally {
    time.mockRestore();
  }
});

it("never sends microphone samples, lets the candidate cancel and ignores late results", async () => {
  const user = userEvent.setup();
  const request = vi.fn();
  vi.stubGlobal("fetch", request);
  const m = MESSAGES.en;
  let answer: (value: boolean) => void = () => {};
  listen.mockImplementationOnce(
    () =>
      new Promise<boolean>((resolve) => {
        answer = resolve;
      }),
  );
  const view = renderUI(<Preparation />, "en");
  await user.click(screen.getByRole("button", { name: m.check.micTest }));
  expect(listen.mock.calls[0]![2].aborted).toBe(false);
  await user.click(screen.getByRole("button", { name: m.preparation.stop }));
  expect(listen.mock.calls[0]![2].aborted).toBe(true);
  answer(true);
  await waitFor(() => expect(screen.queryByText(m.check.micOk)).not.toBeInTheDocument());
  expect(request).not.toHaveBeenCalled();
  listen.mockImplementationOnce(() => new Promise<boolean>(() => {}));
  await user.click(screen.getByRole("button", { name: m.check.micTest }));
  view.unmount();
  expect(listen.mock.calls[1]![2].aborted).toBe(true);
});

it("recovers from denied audio permission with no effect on the interview", async () => {
  const user = userEvent.setup();
  const m = MESSAGES.en;
  listen.mockResolvedValueOnce(false).mockResolvedValueOnce(true);
  renderUI(<Preparation />, "en");
  await user.click(screen.getByRole("button", { name: m.check.micTest }));
  expect(await screen.findByText(m.check.micRecovery)).toBeVisible();
  await user.click(screen.getByRole("button", { name: m.check.micRetry }));
  expect(await screen.findByText(m.check.micOk)).toBeVisible();
  expect(screen.getByText(m.preparation.text)).toBeVisible();
});
