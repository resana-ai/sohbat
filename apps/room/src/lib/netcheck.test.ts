import { afterEach, describe, expect, it, vi } from "vitest";
import { cameraBlocked, measureNetwork, probeUdp, testMicrophone } from "./netcheck";

afterEach(() => {
  vi.unstubAllGlobals();
  sessionStorage.clear();
});

describe("the network measure", () => {
  it("takes the median of a few timed round trips to the room's own server", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => new Response("ok")),
    );
    const measured = await measureNetwork(3);
    expect(measured.rtt).not.toBeNull();
    expect(fetch).toHaveBeenCalledTimes(3);
  });

  it("ignores a quick server error instead of reporting a healthy round trip", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => new Response("error", { status: 503 })),
    );
    expect(await measureNetwork(1)).toEqual({ rtt: null, downlink: null });
  });

  it("falls back to what the browser knows when every request fails", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => Promise.reject(new Error("offline"))),
    );
    Object.defineProperty(navigator, "connection", { value: { rtt: 450, downlink: 0.06 }, configurable: true });
    expect(await measureNetwork(2)).toEqual({ rtt: 450, downlink: 60 });
    Object.defineProperty(navigator, "connection", { value: undefined, configurable: true });
  });
});

it("checks the room camera policy without requesting devices", () => {
  const getUserMedia = vi.fn();
  const allowsFeature = vi.fn().mockReturnValue(false);
  Object.defineProperty(navigator, "mediaDevices", { value: { getUserMedia }, configurable: true });
  Object.defineProperty(document, "featurePolicy", { value: { allowsFeature }, configurable: true });
  try {
    expect(cameraBlocked()).toBe(true);
    expect(allowsFeature).toHaveBeenCalledWith("camera");
    expect(getUserMedia).not.toHaveBeenCalled();
  } finally {
    Reflect.deleteProperty(document, "featurePolicy");
    Reflect.deleteProperty(navigator, "mediaDevices");
  }
});

describe("the microphone test", () => {
  it("releases a late permission grant after leaving the check", async () => {
    const stop = vi.fn();
    const getUserMedia = vi.fn(async () => ({ getTracks: () => [{ stop }] }));
    Object.defineProperty(navigator, "mediaDevices", { value: { getUserMedia }, configurable: true });
    const controller = new AbortController();
    const pending = testMicrophone(vi.fn(), 10, controller.signal);
    controller.abort();
    expect(await pending).toBe(false);
    expect(getUserMedia).toHaveBeenCalledWith({ audio: true, video: false });
    expect(stop).toHaveBeenCalledOnce();
  });

  it("says no when the browser has no microphone API", async () => {
    Object.defineProperty(navigator, "mediaDevices", { value: undefined, configurable: true });
    expect(await testMicrophone(() => undefined, 10)).toBe(false);
  });

  it("says no when the person refuses", async () => {
    Object.defineProperty(navigator, "mediaDevices", {
      value: { getUserMedia: vi.fn(async () => Promise.reject(new Error("denied"))) },
      configurable: true,
    });
    const levels: number[] = [];
    expect(await testMicrophone((l) => levels.push(l), 10)).toBe(false);
    expect(levels.at(-1)).toBe(0);
  });
});

describe("the UDP probe", () => {
  it("cannot test without a STUN address and does not guess", async () => {
    expect(await probeUdp(undefined)).toBeNull();
  });

  it("reports UDP as working when a reflexive address comes back, and remembers it for the tab", async () => {
    class Peer {
      onicecandidate: ((e: { candidate: { type: string } | null }) => void) | null = null;
      createDataChannel() {}
      async createOffer() {
        return {};
      }
      async setLocalDescription() {
        queueMicrotask(() => this.onicecandidate?.({ candidate: { type: "srflx" } }));
      }
      close() {}
    }
    vi.stubGlobal("RTCPeerConnection", Peer);
    expect(await probeUdp("stun:stun.example:3478", 500)).toBe(true);
    expect(sessionStorage.getItem("sohbat.udp")).toBe("ok");
  });

  it("reports UDP as blocked when nothing comes back in time, so the relay is used", async () => {
    class Peer {
      onicecandidate = null;
      createDataChannel() {}
      async createOffer() {
        return {};
      }
      async setLocalDescription() {}
      close() {}
    }
    vi.stubGlobal("RTCPeerConnection", Peer);
    expect(await probeUdp("stun:stun.example:3478", 50)).toBe(false);
    expect(sessionStorage.getItem("sohbat.udp")).toBe("blocked");
  });
});
