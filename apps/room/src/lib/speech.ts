"use client";

// The speech of the room is the browser's own (no speech provider is called from here; Core has no
// speech endpoint yet, see docs/integration-requests.md). Everything below is feature-detected and
// optional: the room works fully with typing.

interface RecognitionResultItem {
  transcript: string;
  confidence: number;
}
interface RecognitionEventLike {
  resultIndex: number;
  results: ArrayLike<ArrayLike<RecognitionResultItem> & { isFinal: boolean }>;
}
export interface Recognition {
  lang: string;
  continuous: boolean;
  interimResults: boolean;
  maxAlternatives: number;
  onresult: ((event: RecognitionEventLike) => void) | null;
  onerror: ((event: { error: string }) => void) | null;
  onend: (() => void) | null;
  start(): void;
  stop(): void;
  abort(): void;
}
type RecognitionCtor = new () => Recognition;

export function recognitionCtor(): RecognitionCtor | null {
  if (typeof window === "undefined") return null;
  const w = window as unknown as { SpeechRecognition?: RecognitionCtor; webkitSpeechRecognition?: RecognitionCtor };
  return w.SpeechRecognition ?? w.webkitSpeechRecognition ?? null;
}

export const speechRecognitionAvailable = () => recognitionCtor() !== null;
export const speechSynthesisAvailable = () => typeof window !== "undefined" && "speechSynthesis" in window;

export const speechLang = (language: string) => (language === "en" ? "en-US" : "fa-IR");

/** Read a text aloud with the browser's voice; slower when the candidate asked for it. */
export function speak(text: string, language: string, slow: boolean): void {
  if (!speechSynthesisAvailable() || !text.trim()) return;
  const synth = window.speechSynthesis;
  synth.cancel();
  const utterance = new SpeechSynthesisUtterance(text);
  utterance.lang = speechLang(language);
  utterance.rate = slow ? 0.75 : 1;
  synth.speak(utterance);
}

export function stopSpeaking(): void {
  if (speechSynthesisAvailable()) window.speechSynthesis.cancel();
}

/** Accumulates what a recognition session heard: final pieces and the interim tail. */
export function collect(event: RecognitionEventLike): { final: string; interim: string; confidence: number | null } {
  let final = "";
  let interim = "";
  let sum = 0;
  let count = 0;
  for (let i = event.resultIndex; i < event.results.length; i += 1) {
    const result = event.results[i];
    const best = result?.[0];
    if (!best) continue;
    if (result.isFinal) {
      final += best.transcript;
      if (best.confidence > 0) {
        sum += best.confidence;
        count += 1;
      }
    } else interim += best.transcript;
  }
  return { final, interim, confidence: count ? sum / count : null };
}
