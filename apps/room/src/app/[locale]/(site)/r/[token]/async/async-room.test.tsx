import { fireEvent, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { saveSession } from "@/lib/api";
import { renderUI } from "@/test/intl";
import { AsyncRoom } from "./async-room";

const replace = vi.fn();
vi.mock("@/i18n/navigation", () => ({ useRouter: () => ({ push: vi.fn(), replace }), Link: "a" }));
afterEach(() => {
  vi.unstubAllGlobals();
  sessionStorage.clear();
  replace.mockClear();
});

it("shows the questions again after a reload, with this tab's session", async () => {
  saveSession("iv_1", {
    session_id: "ses_1",
    session_token: "t1",
    mode: "async",
    transport: "text",
    resumed: false,
    recording: false,
  });
  const question = {
    id: "q1",
    order: 1,
    text_fa: "پرسش یکم",
    text_en: "first question",
    time_limit_sec: 60,
    answered: true,
  };
  const fetchMock = vi.fn(
    async (_url: string, _init?: RequestInit) =>
      new Response(JSON.stringify({ language: "en", recording: false, status: "live", questions: [question] }), {
        status: 200,
      }),
  );
  vi.stubGlobal("fetch", fetchMock);
  for (let visit = 0; visit < 2; visit++) {
    const { unmount } = renderUI(<AsyncRoom token="iv_1" />);
    expect(await screen.findByText(/first question|پرسش یکم/)).toBeInTheDocument();
    unmount();
  }
  expect(fetchMock).toHaveBeenCalledTimes(2);
  expect(fetchMock.mock.calls[0]?.[0]).toBe("/api/v1/sessions/ses_1/state");
  expect(new Headers(fetchMock.mock.calls[0]?.[1]?.headers).get("authorization")).toBe("Bearer t1");
  expect(replace).not.toHaveBeenCalled();
});

it("goes back to the check page when this tab has no session", async () => {
  vi.stubGlobal("fetch", vi.fn());
  renderUI(<AsyncRoom token="iv_none" />);
  await waitFor(() => expect(replace).toHaveBeenCalledWith("/r/iv_none/check"));
  expect(fetch).not.toHaveBeenCalled();
});

it.each([
  [false, true],
  [true, false],
])("requires both the session and current consent to record", async (joined, recording) => {
  saveSession("iv_1", {
    session_id: "ses_1",
    session_token: "t1",
    mode: "async",
    transport: "text",
    resumed: false,
    recording: joined,
  });
  const question = { id: "q1", order: 1, text_fa: "۱", text_en: "First question", time_limit_sec: 60, answered: false };
  vi.stubGlobal(
    "fetch",
    async () => new Response(JSON.stringify({ language: "en", recording, status: "live", questions: [question] })),
  );
  renderUI(<AsyncRoom token="iv_1" />, "en");
  await screen.findByText(/First question/);
  expect(screen.queryByRole("button", { name: /Record audio/ })).toBeNull();
});

it("allows only one question to hold the microphone, including while permission is pending", async () => {
  saveSession("iv_1", {
    session_id: "ses_1",
    session_token: "t1",
    mode: "async",
    transport: "text",
    resumed: false,
    recording: true,
  });
  const questions = [1, 2].map((order) => ({
    id: String(order),
    order,
    text_fa: "۱",
    text_en: "Question",
    answered: false,
  }));
  vi.stubGlobal(
    "fetch",
    async () => new Response(JSON.stringify({ language: "en", recording: true, status: "live", questions })),
  );
  vi.stubGlobal("MediaRecorder", class {});
  const devices = Object.getOwnPropertyDescriptor(navigator, "mediaDevices");
  let refuse!: () => void;
  const pending = new Promise((_resolve, reject) => {
    refuse = () => reject(new Error("blocked"));
  });
  Object.defineProperty(navigator, "mediaDevices", { configurable: true, value: { getUserMedia: () => pending } });
  try {
    renderUI(<AsyncRoom token="iv_1" />, "en");
    const record = await screen.findAllByRole("button", { name: /Record audio/ });
    fireEvent.click(record[0]!);
    expect(record[1]).toBeDisabled();
    expect(record[0]).toBeDisabled();
    refuse();
    await waitFor(() => expect(record[1]).toBeEnabled());
  } finally {
    if (devices) Object.defineProperty(navigator, "mediaDevices", devices);
    else Reflect.deleteProperty(navigator, "mediaDevices");
  }
});
