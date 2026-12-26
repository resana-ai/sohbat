import { afterEach, describe, expect, it, vi } from "vitest";
import { ApiProblem, call, deviceId, loadSession, saveSession } from "./api";
import { clock } from "./clock";
import { formatter } from "./format";
import {
  collect,
  speak,
  speechLang,
  speechRecognitionAvailable,
  speechSynthesisAvailable,
  stopSpeaking,
} from "./speech";

afterEach(() => {
  vi.unstubAllGlobals();
  localStorage.clear();
  sessionStorage.clear();
});

describe("clock", () => {
  it("shows minutes and seconds and never goes below zero", () => {
    expect(clock(125)).toBe("2:05");
    expect(clock(-4)).toBe("0:00");
    expect(clock(59.6)).toBe("1:00");
  });
});

describe("formatting", () => {
  it("writes Persian digits in Persian and Latin ones in English", () => {
    expect(formatter("fa").digits(1405)).toBe("۱۴۰۵");
    expect(formatter("en").digits(1405)).toBe("1405");
    expect(formatter("fa").list(["الف", null, "ب"])).toBe("الف، ب");
    expect(formatter("en").list(["a", "b"])).toBe("a, b");
  });
});

describe("the device id", () => {
  it("is kept for the browser so a second device is noticed", () => {
    const first = deviceId();
    expect(first).toMatch(/^d[0-9a-f]{16}$/);
    expect(deviceId()).toBe(first);
  });
});

describe("the session of a link", () => {
  it("is kept for this tab only", () => {
    const joined = {
      session_id: "ses_1",
      session_token: "t",
      mode: "text",
      transport: "text",
      resumed: false,
      recording: false,
    };
    saveSession("iv_x", joined);
    expect(loadSession("iv_x")).toEqual(joined);
    expect(loadSession("iv_other")).toBeNull();
    expect(localStorage.length).toBe(0);
  });
});

describe("api calls", () => {
  it("sends JSON with an idempotency key on POST and the bearer token", async () => {
    const fetchMock = vi.fn(async () => new Response(JSON.stringify({ ok: 1 }), { status: 200 }));
    vi.stubGlobal("fetch", fetchMock);
    const out = await call<{ ok: number }>("/x", { method: "POST", json: { a: 1 }, bearer: "tok" });
    expect(out).toEqual({ ok: 1 });
    const [url, init] = fetchMock.mock.calls[0] as unknown as [string, RequestInit];
    expect(url).toBe("/api/v1/x");
    const headers = new Headers(init.headers);
    expect(headers.get("authorization")).toBe("Bearer tok");
    expect(headers.get("idempotency-key")).toBeTruthy();
    expect(headers.get("content-type")).toBe("application/json");
    expect(init.body).toBe(JSON.stringify({ a: 1 }));
  });

  it("raises the RFC 9457 problem the API answered with", async () => {
    const problem = {
      type: "https://sohbat.resana.ai/problems/invitation-expired",
      title: "expired",
      status: 410,
      code: "invitation_expired",
    };
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => new Response(JSON.stringify(problem), { status: 410 })),
    );
    await expect(call("/room/iv_1")).rejects.toMatchObject({ problem: { code: "invitation_expired", status: 410 } });
    await expect(call("/room/iv_1")).rejects.toBeInstanceOf(ApiProblem);
  });

  it("returns nothing for a 204", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => new Response(null, { status: 204 })),
    );
    expect(await call("/room/iv_1/withdraw", { method: "POST" })).toBeUndefined();
  });
});

describe("the browser's own speech", () => {
  it("is feature-detected and optional", () => {
    expect(speechRecognitionAvailable()).toBe(false);
    expect(speechSynthesisAvailable()).toBe(false);
    expect(() => speak("hello", "en", false)).not.toThrow();
    expect(() => stopSpeaking()).not.toThrow();
  });

  it("reads aloud in the interview's language and more slowly when asked", () => {
    const synth = { cancel: vi.fn(), speak: vi.fn() };
    vi.stubGlobal("speechSynthesis", synth);
    class Utterance {
      lang = "";
      rate = 1;
      constructor(public text: string) {}
    }
    vi.stubGlobal("SpeechSynthesisUtterance", Utterance);
    Object.defineProperty(window, "speechSynthesis", { value: synth, configurable: true });
    speak("سلام", "fa", true);
    const spoken = synth.speak.mock.calls[0]?.[0] as Utterance;
    expect(spoken.lang).toBe("fa-IR");
    expect(spoken.rate).toBe(0.75);
    expect(synth.cancel).toHaveBeenCalled();
    speak("   ", "en", false);
    expect(synth.speak).toHaveBeenCalledTimes(1);
    expect(speechLang("en")).toBe("en-US");
    delete (window as unknown as Record<string, unknown>).speechSynthesis;
  });

  it("collects the final words and the interim tail of a recognition", () => {
    const result = (transcript: string, confidence: number, isFinal: boolean) =>
      Object.assign([{ transcript, confidence }], { isFinal });
    const got = collect({ resultIndex: 0, results: [result("hello there", 0.9, true), result("how a", 0, false)] });
    expect(got).toEqual({ final: "hello there", interim: "how a", confidence: 0.9 });
    expect(collect({ resultIndex: 0, results: [] })).toEqual({ final: "", interim: "", confidence: null });
  });
});
