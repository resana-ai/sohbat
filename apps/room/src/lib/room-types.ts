/** The shapes the room reads from the product API (`GET /v1/room/{token}` and friends). */
export interface RoomView {
  kind: "invitation" | "public_link" | "practice";
  status: string;
  company: string;
  title: string;
  language: "fa" | "en";
  duration_min: number;
  questions: number;
  competencies: string[];
  disclosure: { fa: string; en: string };
  ai_badge: { fa: string; en: string };
  modes: ("voice" | "audio_low" | "text" | "async")[];
  accommodations: string[];
  alt_path: { available: boolean; contact: string | null };
  deadline: string | null;
  paused: boolean;
  recording: { retention_days: number; default: boolean };
  preview: boolean;
  requires_claim: boolean;
  requires_otp: boolean;
  session_id: string | null;
  consents: { disclosure_confirmed: boolean; recording: boolean };
  tavan: boolean;
}

export type Mode = RoomView["modes"][number];

export const FINISHED = ["completed", "partial", "evaluated"];
