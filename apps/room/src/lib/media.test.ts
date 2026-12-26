import { describe, expect, it, vi } from "vitest";
import { connectMedia, type LiveKitModule, parseMessage } from "./media";

const JOIN = {
  url: "wss://rtc.example",
  token: "tok",
  room: "sohbat-ses_1",
  identity: "candidate-ses_1",
  audio_only: true,
  recording: false,
};
const encode = (value: unknown) => new TextEncoder().encode(JSON.stringify(value));

function fakeLiveKit() {
  const listeners = new Map<string, (...args: never[]) => void>();
  const published: { data: Uint8Array; options: { reliable: boolean; topic: string } }[] = [];
  const calls: string[] = [];
  const options: Record<string, unknown>[] = [];
  const connectOptions: Record<string, unknown>[] = [];
  const mic = vi.fn(async (on: boolean) => void calls.push(`mic:${on}`));
  class Room {
    constructor(opts?: Record<string, unknown>) {
      options.push(opts ?? {});
    }
    on(event: string, listener: (...args: never[]) => void) {
      listeners.set(event, listener);
      return this;
    }
    async connect(url: string, token: string, config?: Record<string, unknown>) {
      connectOptions.push(config ?? {});
      calls.push(`connect:${url}:${token}`);
    }
    async disconnect() {
      calls.push("disconnect");
    }
    localParticipant = {
      setMicrophoneEnabled: mic,
      publishData: async (data: Uint8Array, opts: { reliable: boolean; topic: string }) =>
        void published.push({ data, options: opts }),
    };
  }
  const kit: LiveKitModule = {
    Room: Room as unknown as LiveKitModule["Room"],
    RoomEvent: {
      DataReceived: "dataReceived",
      Reconnecting: "reconnecting",
      Reconnected: "reconnected",
      Disconnected: "disconnected",
    },
  };
  return { module: kit, listeners, published, calls, options, connectOptions, mic };
}

describe("the media bridge", () => {
  it("connects with the room's token, asks for the microphone only and reports its state", async () => {
    const lk = fakeLiveKit();
    const states: string[] = [];
    await connectMedia(JOIN, { onState: (s) => states.push(s) }, { load: async () => lk.module });
    expect(lk.calls).toEqual(["connect:wss://rtc.example:tok", "mic:true"]);
    expect(states).toEqual(["connecting", "connected"]);
    expect(lk.mic).not.toHaveBeenCalledWith(expect.objectContaining({ video: true }));
  });

  it("never asks for a camera or a screen", async () => {
    const lk = fakeLiveKit();
    const connection = await connectMedia(JOIN, {}, { load: async () => lk.module });
    expect(Object.keys(lk.module.Room.prototype).filter((k) => /camera|screen/i.test(k))).toEqual([]);
    await connection.mute(true);
    expect(lk.calls.at(-1)).toBe("mic:false");
  });

  it("sends 'my answer is finished' on the product's data channel", async () => {
    const lk = fakeLiveKit();
    const connection = await connectMedia(JOIN, {}, { load: async () => lk.module });
    await connection.answerDone();
    expect(lk.published).toHaveLength(1);
    expect(JSON.parse(new TextDecoder().decode(lk.published[0]?.data))).toEqual({ t: "answer_done" });
    expect(lk.published[0]?.options).toEqual({ reliable: true, topic: "sohbat" });
  });

  it("stops the browser's voice when the interviewer says the candidate spoke over it", async () => {
    const lk = fakeLiveKit();
    const bargeIn = vi.fn();
    const notice = vi.fn();
    await connectMedia(JOIN, { onBargeIn: bargeIn, onNotice: notice }, { load: async () => lk.module });
    const data = lk.listeners.get("dataReceived") as unknown as (
      p: Uint8Array,
      a: unknown,
      b: unknown,
      topic?: string,
    ) => void;
    data(encode({ t: "barge_in" }), null, null, "sohbat");
    data(encode({ t: "notice", code: "asr_unavailable" }), null, null, "sohbat");
    data(encode({ t: "barge_in" }), null, null, "someone-else");
    data(new TextEncoder().encode("not json"), null, null, "sohbat");
    expect(bargeIn).toHaveBeenCalledTimes(1);
    expect(notice).toHaveBeenCalledWith("asr_unavailable");
  });

  it("follows the connection through a drop and a return", async () => {
    const lk = fakeLiveKit();
    const states: string[] = [];
    await connectMedia(JOIN, { onState: (s) => states.push(s) }, { load: async () => lk.module });
    (lk.listeners.get("reconnecting") as () => void)();
    (lk.listeners.get("reconnected") as () => void)();
    (lk.listeners.get("disconnected") as () => void)();
    expect(states.slice(-3)).toEqual(["reconnecting", "connected", "disconnected"]);
  });

  it("goes through the relay on TLS when UDP is blocked", async () => {
    const lk = fakeLiveKit();
    await connectMedia(JOIN, {}, { load: async () => lk.module, forceRelay: true });
    expect(lk.connectOptions[0]).toMatchObject({ rtcConfig: { iceTransportPolicy: "relay" } });
    const plain = fakeLiveKit();
    await connectMedia(JOIN, {}, { load: async () => plain.module });
    expect(plain.connectOptions[0]).not.toHaveProperty("rtcConfig");
  });

  it("disconnects when asked", async () => {
    const lk = fakeLiveKit();
    const connection = await connectMedia(JOIN, {}, { load: async () => lk.module });
    await connection.disconnect();
    expect(lk.calls.at(-1)).toBe("disconnect");
  });

  it("reads only well-formed messages", () => {
    expect(parseMessage(encode({ t: "caption" }))).toEqual({ t: "caption" });
    expect(parseMessage(new TextEncoder().encode("{"))).toBeNull();
    expect(parseMessage(encode(5))).toBeNull();
  });
});

it("refuses non-audio rooms before loading LiveKit", async () => {
  const load = vi.fn();
  await expect(connectMedia({ ...JOIN, audio_only: false }, {}, { load })).rejects.toThrow("microphone");
  expect(load).not.toHaveBeenCalled();
});

it("cancels a pending join before asking for permission", async () => {
  const control = new AbortController();
  const lk = fakeLiveKit();
  const pending = connectMedia(JOIN, {}, { signal: control.signal, load: async () => lk.module });
  control.abort();
  await expect(pending).rejects.toThrow();
  expect(lk.calls).toEqual([]);
});

it("disconnects a late microphone grant after leaving", async () => {
  const control = new AbortController();
  const lk = fakeLiveKit();
  lk.mic.mockImplementationOnce(async () => {
    control.abort();
    return undefined;
  });
  const pending = connectMedia(JOIN, {}, { signal: control.signal, load: async () => lk.module });
  await expect(pending).rejects.toThrow();
  expect(lk.calls.at(-1)).toBe("disconnect");
});

it("leaves a joined room after microphone refusal", async () => {
  const lk = fakeLiveKit();
  lk.mic.mockRejectedValueOnce(new Error("refused"));
  await expect(connectMedia(JOIN, {}, { load: async () => lk.module })).rejects.toThrow("refused");
  expect(lk.calls.at(-1)).toBe("disconnect");
});
