import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, it, vi } from "vitest";
import { ClipPlayer } from "@/app/[locale]/(site)/org/sessions/[id]/clip-player";

const warning = vi.hoisted(() => vi.fn());
vi.mock("@resana/ui/toast", () => ({ toast: warning }));

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.clearAllMocks();
});

it("requests a fresh recording link on each try and releases the player after an error", async () => {
  const user = userEvent.setup();
  const request = vi
    .fn()
    .mockRejectedValueOnce(new Error("offline"))
    .mockResolvedValueOnce({ ok: false, status: 404 })
    .mockResolvedValueOnce({ ok: true, json: async () => ({}) })
    .mockResolvedValueOnce({ ok: true, json: async () => ({ url: "https://example.test/recording" }) });
  vi.stubGlobal("fetch", request);
  render(<ClipPlayer sessionId="session id" label="Play" unavailable="Unavailable" startMs={87100} />);
  const play = screen.getByRole("button", { name: "Play" });
  expect(request).not.toHaveBeenCalled();
  for (let attempt = 1; attempt <= 3; attempt++) {
    await user.click(play);
    await waitFor(() => expect(warning).toHaveBeenCalledTimes(attempt));
    expect(play).toBeEnabled();
    expect(document.querySelector("audio")).toBeNull();
  }
  await user.click(play);
  expect(request).toHaveBeenLastCalledWith(
    "/api/media?session=session%20id&start_ms=87100",
    expect.objectContaining({ cache: "no-store" }),
  );
  await waitFor(() => expect(document.querySelector("audio")).toHaveAttribute("src", "https://example.test/recording"));
  fireEvent.error(document.querySelector("audio")!);
  expect(document.querySelector("audio")).toBeNull();
  expect(warning).toHaveBeenCalledTimes(4);
});
