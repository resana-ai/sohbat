import { afterEach, expect, it, vi } from "vitest";
import { AnswerRecorder } from "./recorder";

function setup() {
  const stop = vi.fn();
  const stream = { getTracks: () => [{ stop }] };
  const access = vi.fn(async () => stream);
  vi.stubGlobal("navigator", { mediaDevices: { getUserMedia: access } });
  const start = vi.fn();
  const end = vi.fn();
  class Recorder {
    static isTypeSupported = () => true;
    state = "inactive";
    mimeType = "audio/webm";
    ondataavailable?: (event: { data: Blob }) => void;
    onstop?: () => void;
    start() {
      this.state = "recording";
      start();
    }
    stop() {
      this.state = "inactive";
      end();
      queueMicrotask(() => {
        this.ondataavailable?.({ data: new Blob(["abc"]) });
        this.onstop?.();
      });
    }
  }
  vi.stubGlobal("MediaRecorder", Recorder);
  return { access, stream, start, end, stop, recorder: new AnswerRecorder() };
}

afterEach(() => vi.unstubAllGlobals());

it("releases a late microphone grant after leaving the page", async () => {
  const { access, stream, start, stop, recorder } = setup();
  let grant!: (value: typeof stream) => void;
  access.mockImplementationOnce(
    () =>
      new Promise((resolve) => {
        grant = resolve;
      }),
  );
  const opening = recorder.begin();
  expect(await recorder.begin()).toBe(false);
  recorder.discard();
  grant(stream);
  expect(await opening).toBe(false);
  expect(access).toHaveBeenCalledExactlyOnceWith({ audio: true, video: false });
  expect(start).not.toHaveBeenCalled();
  expect(stop).toHaveBeenCalledOnce();
  expect(await recorder.finish()).toBeNull();
});

it("uses one stop event for concurrent sends and keeps the final chunk", async () => {
  const { recorder, start, end, stop } = setup();
  expect(await recorder.begin()).toBe(true);
  expect(await recorder.begin()).toBe(true);
  const [first, second] = await Promise.all([recorder.finish(), recorder.finish()]);
  expect(first?.blob.size).toBe(3);
  expect(second).toBe(first);
  expect(start).toHaveBeenCalledOnce();
  expect(end).toHaveBeenCalledOnce();
  expect(stop).toHaveBeenCalledOnce();
  expect(await recorder.finish()).toBeNull();
});

it("drops pending clips on consent withdrawal", async () => {
  const { recorder, stop } = setup();
  await recorder.begin();
  const pending = recorder.finish();
  recorder.discard();
  expect(await pending).toBeNull();
  expect(stop).toHaveBeenCalledOnce();
});

it("releases the track on a recorder failure and allows a fresh attempt", async () => {
  const { recorder, start, stop } = setup();
  start.mockImplementationOnce(() => {
    throw new Error("cannot start");
  });
  expect(await recorder.begin()).toBe(false);
  expect(stop).toHaveBeenCalledOnce();
  expect(await recorder.begin()).toBe(true);
  recorder.discard();
  expect(stop).toHaveBeenCalledTimes(2);
});
