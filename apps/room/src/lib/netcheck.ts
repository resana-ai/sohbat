"use client";

export interface Measured {
  downlink: number | null; // kbps
  rtt: number | null; // ms
}

interface ConnectionLike {
  downlink?: number;
  rtt?: number;
}

/** A few timed round trips to the room's own server plus what the browser knows about the link. */
export async function measureNetwork(samples = 3): Promise<Measured> {
  const connection = (navigator as unknown as { connection?: ConnectionLike }).connection;
  const times: number[] = [];
  for (let i = 0; i < samples; i += 1) {
    const started = performance.now();
    try {
      const response = await fetch(`/api/healthz?t=${Date.now()}-${i}`, {
        cache: "no-store",
        signal: AbortSignal.timeout(2500),
      });
      if (!response.ok) continue;
      times.push(performance.now() - started);
    } catch {
      /* offline: the others decide */
    }
  }
  times.sort((a, b) => a - b);
  const median = times[Math.floor(times.length / 2)] ?? null;
  return {
    rtt: median !== null ? Math.round(median) : (connection?.rtt ?? null),
    downlink: connection?.downlink ? Math.round(connection.downlink * 1000) : null,
  };
}

/** Check the room policy without enumerating hardware or requesting a camera. */
export function cameraBlocked(): boolean | null {
  type Policy = { allowsFeature: (feature: string) => boolean };
  const page = document as Document & { permissionsPolicy?: Policy; featurePolicy?: Policy };
  const policy = page.permissionsPolicy ?? page.featurePolicy;
  return policy ? !policy.allowsFeature("camera") : null;
}

/** Listens to the microphone for a moment and reports levels (0..1); nothing is recorded or sent. */
export async function testMicrophone(
  onLevel: (level: number) => void,
  ms = 3000,
  signal?: AbortSignal,
): Promise<boolean> {
  if (signal?.aborted || !navigator.mediaDevices?.getUserMedia) return false;
  let stream: MediaStream | null = null;
  let context: AudioContext | null = null;
  const stop = () => {
    stream?.getTracks().forEach((track) => track.stop());
    stream = null;
  };
  signal?.addEventListener("abort", stop, { once: true });
  try {
    stream = await navigator.mediaDevices.getUserMedia({ audio: true, video: false });
    if (signal?.aborted) return false;
    context = new AudioContext();
    const analyser = context.createAnalyser();
    analyser.fftSize = 512;
    context.createMediaStreamSource(stream).connect(analyser);
    const data = new Uint8Array(analyser.fftSize);
    const end = performance.now() + ms;
    let peak = 0;
    while (!signal?.aborted && performance.now() < end) {
      analyser.getByteTimeDomainData(data);
      let max = 0;
      for (const v of data) max = Math.max(max, Math.abs(v - 128));
      const level = Math.min(1, max / 64);
      peak = Math.max(peak, level);
      onLevel(level);
      await new Promise((r) => setTimeout(r, 80));
    }
    return !signal?.aborted && peak > 0.02;
  } catch {
    return false;
  } finally {
    signal?.removeEventListener("abort", stop);
    stop();
    await context?.close().catch(() => undefined);
    onLevel(0);
  }
}

/**
 * Can this network carry UDP to the media server? A STUN request is the cheapest honest test: if a
 * server-reflexive address comes back, UDP works; if nothing does within two seconds it is probably
 * blocked and the media goes through the relay on TLS/443. ``null`` when it cannot be tested (no
 * STUN address configured, or no WebRTC in this browser): the pre-check then says so and assumes
 * nothing. The answer is kept for this tab only.
 */
export async function probeUdp(
  stun: string | undefined = process.env.NEXT_PUBLIC_STUN_URL,
  ms = 2000,
): Promise<boolean | null> {
  if (!stun || typeof RTCPeerConnection === "undefined") return null;
  const peer = new RTCPeerConnection({ iceServers: [{ urls: stun }] });
  try {
    const reflexive = new Promise<boolean>((resolve) => {
      const timer = setTimeout(() => resolve(false), ms);
      peer.onicecandidate = (event) => {
        if (event.candidate?.type === "srflx") {
          clearTimeout(timer);
          resolve(true);
        }
      };
    });
    peer.createDataChannel("probe");
    await peer.setLocalDescription(await peer.createOffer());
    const works = await reflexive;
    try {
      sessionStorage.setItem("sohbat.udp", works ? "ok" : "blocked");
    } catch {
      /* private mode */
    }
    return works;
  } catch {
    return null;
  } finally {
    peer.close();
  }
}
