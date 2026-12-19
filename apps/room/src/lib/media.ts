"use client";

/**
 * The candidate's voice in a LiveKit room (spec §3 "اتاق مصاحبه و شبکه"), behind the same interview
 * as text: the page keeps working on the API's events and typed answers, and this module adds the
 * microphone. Audio only: the camera is never asked for. The media library is loaded only when the
 * API handed out a room, so the text and asynchronous modes stay small (spec §4: under 250 KB).
 */

export interface MediaJoin {
  url: string;
  token: string;
  room: string;
  identity: string;
  audio_only: boolean;
  recording: boolean;
}

export type MediaState = "connecting" | "connected" | "reconnecting" | "disconnected";

export interface MediaHandlers {
  onState?: (state: MediaState) => void;
  /** The interviewer began to be heard over; stop the browser's voice at once. */
  onBargeIn?: () => void;
  /** Something the room must tell the person, e.g. that speech-to-text is down: carry on in text. */
  onNotice?: (code: string) => void;
}

export interface MediaConnection {
  mute(on: boolean): Promise<void>;
  /** "My answer is finished": the interviewer does not wait for the silence. */
  answerDone(): Promise<void>;
  disconnect(): Promise<void>;
}

interface Room {
  connect(url: string, token: string, options?: { rtcConfig?: RTCConfiguration }): Promise<void>;
  disconnect(): Promise<void> | void;
  on(event: string, listener: (...args: never[]) => void): Room;
  localParticipant: {
    setMicrophoneEnabled(on: boolean): Promise<unknown>;
    publishData(data: Uint8Array, options: { reliable: boolean; topic: string }): Promise<void>;
  };
}
export interface LiveKitModule {
  Room: new (options?: Record<string, unknown>) => Room;
  RoomEvent: Record<string, string>;
}

const TOPIC = "sohbat";
const decoder = new TextDecoder();
const encoder = new TextEncoder();

export function parseMessage(payload: Uint8Array): { t?: string; code?: string } | null {
  try {
    const value: unknown = JSON.parse(decoder.decode(payload));
    return value && typeof value === "object" ? (value as { t?: string; code?: string }) : null;
  } catch {
    return null;
  }
}

export async function connectMedia(
  join: MediaJoin,
  handlers: MediaHandlers = {},
  options: { forceRelay?: boolean; signal?: AbortSignal; load?: () => Promise<LiveKitModule> } = {},
): Promise<MediaConnection> {
  if (join.audio_only !== true) throw new Error("Only microphone rooms are supported");
  options.signal?.throwIfAborted();
  const { Room, RoomEvent } = await (
    options.load ?? (() => import("livekit-client") as unknown as Promise<LiveKitModule>)
  )();
  options.signal?.throwIfAborted();
  handlers.onState?.("connecting");
  const room = new Room({
    adaptiveStream: false,
    dynacast: false,
    audioCaptureDefaults: { echoCancellation: true, noiseSuppression: true, autoGainControl: true },
  });
  room
    .on(
      RoomEvent.DataReceived as string,
      ((payload: Uint8Array, _participant: unknown, _kind: unknown, topic?: string) => {
        if (topic && topic !== TOPIC) return;
        const message = parseMessage(payload);
        if (message?.t === "barge_in") handlers.onBargeIn?.();
        else if (message?.t === "notice" && message.code) handlers.onNotice?.(message.code);
      }) as never,
    )
    .on(RoomEvent.Reconnecting as string, (() => handlers.onState?.("reconnecting")) as never)
    .on(RoomEvent.Reconnected as string, (() => handlers.onState?.("connected")) as never)
    .on(RoomEvent.Disconnected as string, (() => handlers.onState?.("disconnected")) as never);
  // LiveKit accepts RTCConfiguration on connect(), not on the Room constructor.
  try {
    await room.connect(
      join.url,
      join.token,
      options.forceRelay ? { rtcConfig: { iceTransportPolicy: "relay" } } : undefined,
    );
    options.signal?.throwIfAborted();
    await room.localParticipant.setMicrophoneEnabled(true);
    options.signal?.throwIfAborted();
    handlers.onState?.("connected");
  } catch (error) {
    await room.disconnect();
    throw error;
  }
  return {
    mute: async (on) => void (await room.localParticipant.setMicrophoneEnabled(!on)),
    answerDone: () =>
      room.localParticipant.publishData(encoder.encode(JSON.stringify({ t: "answer_done" })), {
        reliable: true,
        topic: TOPIC,
      }),
    disconnect: async () => void (await room.disconnect()),
  };
}
