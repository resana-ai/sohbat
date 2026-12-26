import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import en from "@/i18n/messages/en.json";
import { loadSession } from "@/lib/api";
import { renderUI } from "@/test/intl";
import { Check } from "./check";

const router = { push: vi.fn(), replace: vi.fn() };
vi.mock("@/i18n/navigation", () => ({ useRouter: () => router, Link: "a" }));
const probe = vi.fn();
vi.mock("@/lib/netcheck", () => ({
  probeUdp: async () => false,
  cameraBlocked: () => true,
  testMicrophone: () => probe(),
  measureNetwork: async () => ({ rtt: 140, downlink: 320 }),
}));

const network: { microphone: boolean; udp: boolean }[] = [];
let confirmed = false;
const joins: string[] = [];
beforeEach(() => {
  vi.clearAllMocks();
  sessionStorage.clear();
  network.length = 0;
  joins.length = 0;
  confirmed = false;
  vi.stubGlobal("fetch", async (url: string, options: RequestInit) => {
    if (url === "/api/v1/room/original") {
      return Response.json({ status: "opened", consents: { disclosure_confirmed: confirmed } });
    }
    const payload = JSON.parse(String(options.body));
    if (url === "/api/v1/room/original/network-check") {
      network.push(payload);
      return Response.json({
        recommended_mode: payload.microphone ? "voice" : "text",
        net_profile: "tcp_only",
        allowed_modes: ["voice", "text"],
      });
    }
    if (url === "/api/v1/room/original/join") {
      joins.push(payload.mode);
      return Response.json({ mode: "text", session_id: "session", recording: false });
    }
    throw new Error("Unexpected request");
  });
});
afterEach(() => vi.unstubAllGlobals());

it("returns to the same invitation without probes or joining before disclosure", async () => {
  renderUI(<Check token="original" />, "en");
  await waitFor(() => expect(router.replace).toHaveBeenCalledWith("/r/original"));
  expect(network).toHaveLength(0);
  expect(probe).not.toHaveBeenCalled();
  expect(joins).toHaveLength(0);
});

it("recovers from denial, preserves the UDP result and follows the joined mode for the same invitation", async () => {
  confirmed = true;
  const user = userEvent.setup();
  probe.mockResolvedValueOnce(false).mockResolvedValueOnce(true);
  renderUI(<Check token="original" />, "en");
  await screen.findByText(en.check.cameraBlocked);
  expect(probe).not.toHaveBeenCalled();
  await user.click(screen.getByRole("button", { name: en.check.micTest }));
  await screen.findByText(en.check.micRecovery);
  expect(joins).toHaveLength(0);
  await user.click(screen.getByRole("button", { name: en.check.micRetry }));
  await screen.findByText(en.check.micOk);
  expect(network.map((s) => [s.microphone, s.udp])).toEqual([
    [true, false],
    [false, false],
    [true, false],
  ]);
  await user.click(screen.getByTestId("start"));
  await waitFor(() => expect(router.push).toHaveBeenCalledWith("/r/original/text"));
  expect(joins).toEqual(["voice"]);
  expect(loadSession("original")).toMatchObject({ recording: false, session_id: "session" });
});
