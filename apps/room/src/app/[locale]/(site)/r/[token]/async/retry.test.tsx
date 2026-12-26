import { act, fireEvent, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { saveSession } from "@/lib/api";
import { AnswerRecorder } from "@/lib/recorder";
import type { Recognition } from "@/lib/speech";
import { renderUI } from "@/test/intl";
import { AsyncRoom } from "./async-room";

const push = vi.fn();
vi.mock("@/i18n/navigation", () => ({ useRouter: () => ({ push, replace: vi.fn() }), Link: "a" }));
afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  sessionStorage.clear();
  push.mockClear();
});

function state(answered = false, recording = false, language = "en") {
  return Response.json({
    language,
    recording,
    status: "live",
    questions: [{ id: "question", order: 1, text_fa: "شرح تجربه", text_en: "Tell us about your work.", answered }],
  });
}
const problem = (code: string, status = 409) => Response.json({ code, status, title: code }, { status });
const answer = () => screen.getByRole("textbox");
const button = (name: string | RegExp) => screen.getByRole("button", { name });
function open(responses: Response[], recording = false) {
  saveSession("iv_private", {
    session_id: "ses_local",
    session_token: "private",
    mode: "async",
    transport: "text",
    resumed: false,
    recording,
  });
  const http = vi.fn<typeof fetch>();
  for (const response of responses) http.mockResolvedValueOnce(response);
  vi.stubGlobal("fetch", http);
  renderUI(<AsyncRoom token="iv_private" />, "en");
  return http;
}

it("can retry a dropped initial session read without leaving the invitation", async () => {
  const http = open([problem("offline", 503), state()]);
  fireEvent.click(await screen.findByRole("button", { name: "Try again" }));
  expect(await screen.findByRole("textbox")).toBeEnabled();
  expect(http.mock.calls.map(([path]) => path)).toEqual(Array(2).fill("/api/v1/sessions/ses_local/state"));
});

it("keeps the draft on a failed write and locks it only while saving", async () => {
  const http = open([state(), problem("could-not-save", 503)]);
  const box = await screen.findByRole("textbox");
  expect(button("Save answer")).toBeDisabled();
  fireEvent.change(box, { target: { value: "  My answer.  " } });
  fireEvent.click(button("Save answer"));
  await screen.findByText("could-not-save");
  expect(box).toHaveValue("  My answer.  ");
  expect(box).toBeEnabled();
  let finish!: (value: Response) => void;
  http
    .mockImplementationOnce(
      () =>
        new Promise<Response>((done) => {
          finish = done;
        }),
    )
    .mockResolvedValueOnce(state(true));
  fireEvent.click(button("Save answer"));
  expect(box).toBeDisabled();
  expect(http.mock.calls[2]?.[0]).toBe("/api/v1/sessions/ses_local/async-answers");
  expect(JSON.parse(String(http.mock.calls[2]?.[1]?.body))).toMatchObject({
    question_id: "question",
    text: "My answer.",
    source: "text",
    bytes_total: 0,
  });
  finish(Response.json({ upload_id: null }));
  await screen.findByText("Answered");
  expect(screen.getByTestId("finish")).toBeEnabled();
  expect(screen.queryByText("could-not-save")).toBeNull();
});

it("retries only the read after a successful answer receipt", async () => {
  const http = open([state(), Response.json({ upload_id: null }), problem("state-delayed", 503), state(true)]);
  fireEvent.change(await screen.findByRole("textbox"), { target: { value: "My answer." } });
  fireEvent.click(button("Save answer"));
  await screen.findByText("state-delayed");
  expect(answer()).toBeDisabled();
  fireEvent.click(button("Try again"));
  await screen.findByText("Answered");
  expect(http.mock.calls.filter(([, init]) => init?.method === "POST")).toHaveLength(1);
  expect(screen.queryByText("state-delayed")).toBeNull();
});

it.each([Response.json({ completion: "full" }), problem("session-already-completed")])(
  "can finish or return to an already completed response",
  async (last) => {
    const http = open([state(true), problem("upload-incomplete"), last]);
    const finish = await screen.findByTestId("finish");
    fireEvent.click(finish);
    fireEvent.click(await screen.findByRole("button", { name: "Yes, end it" }));
    await screen.findByText("Some audio is still uploading.");
    expect(push).not.toHaveBeenCalled();
    fireEvent.click(finish);
    fireEvent.click(await screen.findByRole("button", { name: "Yes, end it" }));
    await waitFor(() => expect(push).toHaveBeenCalledWith("/r/iv_private/done"));
    expect(http.mock.calls.map(([path]) => String(path).split("/").pop())).toEqual(["state", "end", "end"]);
  },
);

it("offers typing when dictation is absent or fails to start", async () => {
  open([state()]);
  const dictate = await screen.findByRole("button", { name: /Dictate/ });
  fireEvent.click(dictate);
  expect(screen.getByText(/browser has no speech recognition/)).toBeVisible();
  vi.stubGlobal(
    "SpeechRecognition",
    class {
      start() {
        throw new Error("blocked");
      }
    },
  );
  fireEvent.click(dictate);
  expect(screen.getByText(/Speech recognition stopped/)).toBeVisible();
  expect(answer()).toBeEnabled();
});

function syntheticRecognition() {
  let active!: Recognition;
  vi.stubGlobal(
    "SpeechRecognition",
    class {
      start() {
        active = this as unknown as Recognition;
      }
      stop() {
        active.onend?.();
      }
      abort() {}
    },
  );
  return {
    current: () => active,
    dictate: (transcript: string) =>
      act(() =>
        active.onresult?.({
          resultIndex: 0,
          results: [Object.assign([{ transcript, confidence: 1 }], { isFinal: true })],
        }),
      ),
  };
}

it("accepts only the active dictation, preserves edits and identifies its language and source", async () => {
  const speech = syntheticRecognition();
  const http = open([state(false, false, "fa"), Response.json({ upload_id: null }), state(true)]);
  const box = await screen.findByRole("textbox");
  expect(screen.getByText(/شرح تجربه/)).toBeVisible();
  fireEvent.change(box, { target: { value: "I" } });
  fireEvent.click(button(/Dictate/));
  expect(speech.current().lang).toBe("fa-IR");
  speech.dictate("helped a customer");
  expect(box).toHaveValue("I helped a customer");
  expect(button("Save answer")).toBeDisabled();
  fireEvent.click(button("Stop"));
  speech.dictate("late replacement");
  expect(box).toHaveValue("I helped a customer");
  expect(screen.getByText("Made by your browser")).toBeVisible();
  fireEvent.click(button("Save answer"));
  await screen.findByText("Answered");
  expect(JSON.parse(String(http.mock.calls[1]?.[1]?.body)).source).toBe("browser_asr");
});

it("keeps overlength dictation for editing and blocks posting until corrected", async () => {
  const speech = syntheticRecognition();
  const http = open([state()]);
  fireEvent.click(await screen.findByRole("button", { name: /Dictate/ }));
  expect(speech.current().lang).toBe("en-US");
  speech.dictate("a".repeat(6001));
  fireEvent.click(button("Stop"));
  expect(screen.getByText(/Shorten the answer/)).toBeVisible();
  expect(button("Save answer")).toBeDisabled();
  fireEvent.change(answer(), { target: { value: "Shorter answer" } });
  expect(button("Save answer")).toBeEnabled();
  fireEvent.click(button(/Dictate/));
  act(() => speech.current().onerror?.({ error: "not-allowed" }));
  expect(screen.getByText(/Microphone permission/)).toBeVisible();
  expect(answer()).toHaveValue("Shorter answer");
  expect(http).toHaveBeenCalledTimes(1);
});

async function attach() {
  vi.spyOn(AnswerRecorder.prototype, "begin").mockResolvedValue(true);
  vi.spyOn(AnswerRecorder.prototype, "finish").mockResolvedValue({ blob: new Blob(["123"]), durationMs: 1000 });
  fireEvent.click(await screen.findByRole("button", { name: /Record audio/ }));
  fireEvent.click(await screen.findByRole("button", { name: "Stop recording" }));
  await waitFor(() => expect(button(/Record audio/)).toBeEnabled());
}

it("resumes a failed upload only after checking consent again, with no repeated answer", async () => {
  const marker = (n: string) => new Response(null, { headers: { "upload-offset": n } });
  const http = open(
    [
      state(false, true),
      Response.json({ upload_id: "up_one" }),
      state(true, true),
      marker("0"),
      problem("closed", 403),
      state(true, true),
      marker("2"),
      marker("3"),
    ],
    true,
  );
  await attach();
  expect(button("Save answer")).toBeDisabled();
  fireEvent.change(answer(), { target: { value: "I explained the next steps." } });
  fireEvent.click(button("Save answer"));
  await screen.findByText(/audio upload stopped/);
  fireEvent.click(button("Try again"));
  await screen.findByText("Audio uploaded");
  expect(http.mock.calls.filter(([, init]) => init?.method === "POST")).toHaveLength(1);
  expect(http.mock.calls.at(-1)?.[1]?.body).toHaveProperty("size", 1);
});

it("discards an attachment on withdrawal before starting the transfer", async () => {
  const http = open([state(false, true), Response.json({ upload_id: "up_one" }), state(true, false)], true);
  await attach();
  fireEvent.change(answer(), { target: { value: "My written response." } });
  fireEvent.click(button("Save answer"));
  await screen.findByText(/Recording is off/);
  expect(screen.getByText("Answered")).toBeVisible();
  expect(http).toHaveBeenCalledTimes(3);
  expect(http.mock.calls.some(([, init]) => init?.method === "PATCH")).toBe(false);
});
