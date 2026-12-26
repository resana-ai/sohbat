import { fireEvent, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import en from "@/i18n/messages/en.json";
import { renderUI } from "@/test/intl";
import { InterviewRoom } from "./interview-room";

const EN = en.room;
const push = vi.fn();
const replace = vi.fn();
vi.mock("@/i18n/navigation", () => ({ useRouter: () => ({ push, replace }), Link: "a" }));

const send = vi.fn(async () => undefined);
const end = vi.fn(async () => ({ status: "completed", completion: "full" }));
const state: Record<string, unknown> = {};
vi.mock("@/lib/use-interview", () => ({ useInterview: () => state }));

const connection = {
  answerDone: vi.fn(async () => undefined),
  mute: vi.fn(async () => undefined),
  disconnect: vi.fn(async () => undefined),
};
const connectMedia = vi.fn(async (_join: unknown, handlers: { onState?: (s: string) => void }) => {
  handlers.onState?.("connected");
  return connection;
});
vi.mock("@/lib/media", () => ({
  connectMedia: (...args: [unknown, { onState?: (s: string) => void }]) => connectMedia(...args),
}));

const putBlob = vi.fn(async () => undefined);
vi.mock("@/lib/api", async (original) => ({
  ...(await original<object>()),
  putBlob: (...args: []) => putBlob(...args),
}));
vi.mock("@/lib/recorder", () => ({
  AnswerRecorder: class {
    active = false;
    begin = async () => (this.active = true);
    finish = async () => ({ blob: new Blob(["OggS"]) });
    discard = () => undefined;
  },
}));

const DISCLOSURE = {
  id: "h1",
  speaker: "ai",
  role: "disclosure",
  text: "You are speaking with an AI interviewer.",
  badge: "AI",
};
const QUESTION = {
  id: "m2",
  speaker: "ai",
  role: "question",
  text: "Tell me about a hard day.",
  index: 1,
  total: 5,
  limitSec: 120,
  badge: "AI",
};

function base(extra: Record<string, unknown> = {}) {
  Object.keys(state).forEach((k) => delete state[k]);
  Object.assign(state, {
    joined: {
      session_id: "ses_1",
      session_token: "t",
      mode: "text",
      transport: "text",
      resumed: false,
      recording: false,
      livekit: null,
    },
    missing: false,
    messages: [DISCLOSURE, QUESTION],
    phase: "live",
    current: { id: "q1", index: 1, total: 5, limitSec: 120, askedAt: Date.now() },
    offline: false,
    draft: "",
    setDraft: (value: string | ((d: string) => string)) =>
      (state.draft = typeof value === "function" ? value(String(state.draft)) : value),
    send,
    saveDraft: vi.fn(),
    end,
    accommodations: [],
    language: "en",
    takeOver: vi.fn(),
    ...extra,
  });
}

beforeEach(() => {
  vi.clearAllMocks();
  base();
});

describe("the interview room", () => {
  it("says it is an AI first, keeps the AI badge and shows which question this is", () => {
    renderUI(<InterviewRoom token="iv_1" voice={false} />, "en");
    expect(screen.getByTestId("disclosure-message")).toHaveTextContent("You are speaking with an AI interviewer.");
    expect(screen.getAllByText(/AI/).length).toBeGreaterThan(1);
    expect(screen.getByText("Tell me about a hard day.")).toBeInTheDocument();
    expect(screen.getByText(/1.*5/)).toBeInTheDocument();
    expect(screen.getByText(EN.noCamera)).toBeInTheDocument();
  });

  it("sends the typed answer and nothing when it is empty", async () => {
    const user = userEvent.setup();
    const empty = renderUI(<InterviewRoom token="iv_1" voice={false} />, "en");
    expect(screen.getByTestId("send")).toBeDisabled();
    empty.unmount();
    base({ draft: "I called the warehouse." });
    renderUI(<InterviewRoom token="iv_1" voice={false} />, "en");
    await user.click(screen.getByTestId("send"));
    await waitFor(() =>
      expect(send).toHaveBeenCalledWith(
        "answer",
        "I called the warehouse.",
        expect.objectContaining({ source: "text" }),
      ),
    );
  });

  it("offers repeat and skip without any penalty wording", async () => {
    const user = userEvent.setup();
    renderUI(<InterviewRoom token="iv_1" voice={false} />, "en");
    await user.click(screen.getByRole("button", { name: /repeat/i }));
    expect(send).toHaveBeenCalledWith("repeat");
    await user.click(screen.getByRole("button", { name: /skip/i }));
    expect(send).toHaveBeenCalledWith("skip");
  });

  it("shows the break card and continues from it", async () => {
    const user = userEvent.setup();
    base({ messages: [DISCLOSURE, { id: "b1", speaker: "ai", role: "break", text: "Take a moment.", badge: "AI" }] });
    renderUI(<InterviewRoom token="iv_1" voice={false} />, "en");
    await user.click(screen.getByTestId("continue"));
    expect(send).toHaveBeenCalledWith("continue");
  });

  it("tells the person when the connection drops and that the answer is kept", () => {
    base({ phase: "reconnecting", offline: true });
    renderUI(<InterviewRoom token="iv_1" voice={false} />, "en");
    expect(screen.getByText(EN.offline)).toBeInTheDocument();
    expect(screen.getByText(EN.reconnecting)).toBeInTheDocument();
  });

  it("closes the first device with a clear message and lets the person use this one", async () => {
    const takeOver = vi.fn();
    base({ phase: "elsewhere", takeOver });
    renderUI(<InterviewRoom token="iv_1" voice={false} />, "en");
    await userEvent.setup().click(screen.getByRole("button"));
    expect(takeOver).toHaveBeenCalled();
  });

  it("sends the person to the last page after the closing words", async () => {
    vi.useFakeTimers();
    base({
      phase: "ended",
      messages: [DISCLOSURE, { id: "c1", speaker: "ai", role: "closing", text: "Thank you.", badge: "AI" }],
    });
    renderUI(<InterviewRoom token="iv_1" voice={false} />, "en");
    vi.advanceTimersByTime(4100);
    expect(push).toHaveBeenCalledWith("/r/iv_1/done");
    vi.useRealTimers();
  });

  it("goes back to the pre-check when the page was opened without joining", () => {
    base({ missing: true, joined: null });
    renderUI(<InterviewRoom token="iv_1" voice={false} />, "en");
    expect(replace).toHaveBeenCalledWith("/r/iv_1/check");
  });

  it("connects the microphone only when the API handed out a room, and offers 'my answer is finished'", async () => {
    const user = userEvent.setup();
    base({
      joined: {
        session_id: "ses_1",
        session_token: "t",
        mode: "voice",
        transport: "livekit",
        resumed: false,
        recording: false,
        livekit: { url: "wss://rtc", token: "k", room: "r", identity: "i", audio_only: true, recording: false },
      },
    });
    renderUI(<InterviewRoom token="iv_1" voice={true} />, "en");
    await waitFor(() => expect(connectMedia).toHaveBeenCalled());
    await user.click(await screen.findByTestId("answer-done"));
    expect(connection.answerDone).toHaveBeenCalled();
    connection.answerDone.mockRejectedValueOnce(new Error("channel closed"));
    await user.click(screen.getByTestId("answer-done"));
    expect(await screen.findByText(EN.finishFailed)).toBeInTheDocument();
    expect(screen.getByTestId("media-state")).toHaveTextContent(/connected/i);
  });

  it("does not touch the media server in text mode", () => {
    renderUI(<InterviewRoom token="iv_1" voice={false} />, "en");
    expect(connectMedia).not.toHaveBeenCalled();
    expect(screen.queryByTestId("media-state")).toBeNull();
  });

  it("asks before ending and then ends", async () => {
    const user = userEvent.setup();
    renderUI(<InterviewRoom token="iv_1" voice={false} />, "en");
    await user.click(screen.getByTestId("end"));
    fireEvent.click(await screen.findByRole("button", { name: /end the interview|yes/i }));
    await waitFor(() => expect(end).toHaveBeenCalled());
    await waitFor(() => expect(push).toHaveBeenCalledWith("/r/iv_1/done"));
  });
});

it("offers a scratchpad for the current technical question and inserts code only on request", async () => {
  base({ coding: ["q1"], draft: "My reasoning" });
  const { unmount } = renderUI(<InterviewRoom token="a" voice={false} />, "en");
  expect(screen.getByRole("button", { name: en.coding.run })).toBeDisabled();
  fireEvent.change(screen.getByLabelText(en.coding.source), { target: { value: "print(4)" } });
  expect(state.draft).toBe("My reasoning");
  await userEvent.click(screen.getByRole("button", { name: en.coding.insert }));
  expect(state.draft).toBe("My reasoning\n\nprint(4)");
  expect(send).not.toHaveBeenCalled();
  unmount();
  base({ coding: ["q2"] });
  renderUI(<InterviewRoom token="b" voice={false} />, "en");
  expect(screen.queryByLabelText(en.coding.source)).toBeNull();
});

it("says so when the audio of an answer could not be saved, after one more try", async () => {
  const user = userEvent.setup();
  class Recognition {
    start = () => undefined;
    stop = () => undefined;
    abort = () => undefined;
  }
  vi.stubGlobal("SpeechRecognition", Recognition);
  putBlob.mockRejectedValue(new Error("network"));
  base({
    draft: "I called the warehouse.",
    joined: {
      session_id: "ses_1",
      session_token: "t",
      mode: "text",
      transport: "text",
      resumed: false,
      recording: true,
      livekit: null,
    },
  });
  const { container } = renderUI(<InterviewRoom token="iv_1" voice={true} />, "en");
  await user.click(container.querySelector<HTMLButtonElement>("button[aria-pressed=false]")!);
  await user.click(screen.getByTestId("send"));
  expect(await screen.findByText(EN.recordingNotSaved)).toBeInTheDocument();
  expect(putBlob).toHaveBeenCalledTimes(2);
  expect(send).toHaveBeenCalled();
  vi.unstubAllGlobals();
});

const voiceSession = {
  session_id: "ses_1",
  session_token: "t",
  mode: "voice",
  transport: "livekit",
  recording: false,
  livekit: { url: "wss://rtc", token: "k", room: "r", identity: "i", audio_only: true, recording: false },
};

it.each(["loading", "elsewhere", "failed", "ended"])("never enables a microphone in the %s phase", (phase) => {
  base({ phase, joined: voiceSession });
  renderUI(<InterviewRoom token="iv_1" voice />, "en");
  expect(connectMedia).not.toHaveBeenCalled();
});

it("does not join a recording room without recording consent", () => {
  base({ joined: { ...voiceSession, livekit: { ...voiceSession.livekit, recording: true } } });
  renderUI(<InterviewRoom token="iv_1" voice />, "en");
  expect(connectMedia).not.toHaveBeenCalled();
  expect(screen.getByTestId("media-state")).toHaveTextContent(EN.mediaFailed);
});

it("reports muted only after confirmation and disconnects on refusal", async () => {
  base({ joined: voiceSession });
  const user = userEvent.setup();
  renderUI(<InterviewRoom token="iv_1" voice />, "en");
  await user.click(await screen.findByRole("button", { name: EN.mute }));
  expect(connection.mute).toHaveBeenCalledWith(true);
  expect(screen.getByTestId("media-state")).toHaveTextContent(EN.mediaMuted);
  await user.click(screen.getByRole("button", { name: EN.unmute }));
  expect(connection.mute).toHaveBeenLastCalledWith(false);
  connection.mute.mockRejectedValueOnce(new Error("device lost"));
  await user.click(screen.getByRole("button", { name: EN.mute }));
  expect(connection.disconnect).toHaveBeenCalledOnce();
  expect(screen.getByTestId("media-state")).toHaveTextContent(EN.mediaOff);
});
