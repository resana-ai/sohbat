import { act, cleanup, renderHook, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { saveSession } from "./api";
import { useInterview } from "./use-interview";

const JOINED = {
  session_id: "ses_1",
  session_token: "t1",
  mode: "text",
  transport: "text",
  resumed: false,
  recording: false,
};
const STATE = {
  status: "live",
  cursor: "7-0",
  conductor_alive: true,
  language: "fa",
  accommodations: ["extra_time"],
  draft: { text: "half an answer" },
  question: { id: "q2", order: 2, total: 5, time_limit_sec: 120 },
  messages: [
    { seq: 1, speaker: "ai", kind: "system", text: "an AI interviews you", question_id: null },
    { seq: 2, speaker: "ai", kind: "question", text: "first question", question_id: "q1" },
    { seq: 3, speaker: "candidate", kind: "answer", text: "first answer", question_id: "q1" },
    { seq: 4, speaker: "ai", kind: "question", text: "second question", question_id: "q2" },
  ],
};
const ELSEWHERE = {
  type: "about:blank",
  title: "open on another device",
  status: 409,
  code: "session_active_elsewhere",
};

type Answer = { status?: number; body?: unknown } | "offline" | "wait";
let asked: string[];
let state: Answer;
let events: Answer[];

beforeEach(() => {
  asked = [];
  state = { body: STATE };
  events = [];
  vi.stubGlobal("fetch", (url: string, init?: RequestInit) => {
    asked.push(`${init?.method ?? "GET"} ${url}`);
    const answer = url.includes("/events") ? (events.shift() ?? "wait") : url.endsWith("/state") ? state : { body: {} };
    if (answer === "offline") return Promise.reject(new TypeError("Failed to fetch"));
    if (answer === "wait") return new Promise<Response>(() => undefined);
    return Promise.resolve(new Response(JSON.stringify(answer.body), { status: answer.status ?? 200 }));
  });
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  sessionStorage.clear();
});
const polls = () => asked.filter((a) => a.includes("/events"));

it("picks the interview up after a reload: history, question, half-written answer and place in the events, without joining again", async () => {
  saveSession("iv_1", JOINED);
  for (const visit of ["first", "reload"]) {
    asked = [];
    const { result, unmount } = renderHook(() => useInterview("iv_1"));
    expect(result.current.missing, visit).toBe(false);
    await waitFor(() => expect(result.current.phase).toBe("live"));
    expect(result.current.messages.map((m) => m.text)).toEqual([
      "an AI interviews you",
      "first question",
      "first answer",
      "second question",
    ]);
    expect(result.current.current).toMatchObject({ id: "q2", index: 2, total: 5 });
    expect(result.current.draft).toBe("half an answer");
    expect(result.current.accommodations).toEqual(["extra_time"]);
    await waitFor(() => expect(polls()).toEqual(["GET /api/v1/sessions/ses_1/events?after=7-0&wait=15"]));
    expect(asked.some((a) => a.includes("/join"))).toBe(false);
    unmount();
  }
});

it("preserves a draft during repeat and clears only after sending the answer", async () => {
  saveSession("iv_1", JOINED);
  const { result } = renderHook(() => useInterview("iv_1"));
  await waitFor(() => expect(result.current.phase).toBe("live"));
  await act(async () => result.current.send("repeat"));
  expect(result.current.draft).toBe("half an answer");
  await act(async () => result.current.send("answer", result.current.draft));
  expect(result.current.draft).toBe("");
});

it("never restores an old question's autosave as the current answer", async () => {
  saveSession("iv_1", JOINED);
  state = { body: { ...STATE, draft: { text: "previous", question_id: "q1" } } };
  const { result } = renderHook(() => useInterview("iv_1"));
  await waitFor(() => expect(result.current.phase).toBe("live"));
  expect(result.current.draft).toBe("");
});

it("clears a saved draft once and avoids blank writes when there was nothing to erase", async () => {
  saveSession("iv_1", JOINED);
  const { result } = renderHook(() => useInterview("iv_1"));
  await waitFor(() => expect(result.current.phase).toBe("live"));
  await result.current.saveDraft("");
  await result.current.saveDraft("");
  expect(asked.filter((url) => url.endsWith("/draft"))).toHaveLength(1);
});

it("finishes a pending autosave before submitting and never restores the sent answer", async () => {
  saveSession("iv_1", JOINED);
  const { result } = renderHook(() => useInterview("iv_1"));
  await waitFor(() => expect(result.current.phase).toBe("live"));
  const request = fetch;
  let done!: (response: Response) => void;
  vi.stubGlobal("fetch", (url: string, init?: RequestInit) =>
    url.endsWith("/draft")
      ? new Promise<Response>((resolve) => {
          done = resolve;
        })
      : request(url, init),
  );
  const save = result.current.saveDraft("edited");
  await waitFor(() => expect(done).toBeDefined());
  const submit = result.current.send("answer", "edited");
  expect(asked.some((url) => url.endsWith("/text-turns"))).toBe(false);
  await act(async () => {
    done(new Response(null, { status: 204 }));
    await save;
    await submit;
  });
  expect(asked.filter((url) => url.endsWith("/text-turns"))).toHaveLength(1);
  expect(result.current.draft).toBe("");
});

it("says the session is missing only after this tab's storage was read", async () => {
  const { result } = renderHook(() => useInterview("iv_none"));
  expect(result.current.missing).toBe(false);
  await waitFor(() => expect(result.current.missing).toBe(true));
  expect(asked).toEqual([]);
});

it("keeps its place when the connection drops and comes back", async () => {
  saveSession("iv_1", JOINED);
  events = [
    "offline",
    { body: { cursor: "8-0", events: [{ id: "8-0", type: "say", role: "probe", text: "tell me more" }] } },
  ];
  const { result } = renderHook(() => useInterview("iv_1"));
  await waitFor(() => expect(result.current.offline).toBe(true));
  expect(result.current.messages).toHaveLength(4);
  await waitFor(() => expect(result.current.messages.at(-1)?.text).toBe("tell me more"), { timeout: 3000 });
  expect(result.current.offline).toBe(false);
  await waitFor(() => expect(polls().map((p) => /after=([^&]+)/.exec(p)?.[1])).toEqual(["7-0", "7-0", "8-0"]));
});

it("stops asking when the interview was opened somewhere else, during it and on a reload", async () => {
  saveSession("iv_1", JOINED);
  events = [{ status: 409, body: ELSEWHERE }];
  const first = renderHook(() => useInterview("iv_1"));
  await waitFor(() => expect(first.result.current.phase).toBe("elsewhere"));
  await act(async () => void (await new Promise((r) => setTimeout(r, 50))));
  expect(polls()).toHaveLength(1);
  first.unmount();
  state = { status: 409, body: ELSEWHERE };
  const again = renderHook(() => useInterview("iv_1"));
  await waitFor(() => expect(again.result.current.phase).toBe("elsewhere"));
  expect(polls()).toHaveLength(1);
});
