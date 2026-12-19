"use client";

/** One answer, after recording consent. Discarding while permission is pending
 * must release the late stream instead of starting a recording on the next page. */
export class AnswerRecorder {
  private recorder: MediaRecorder | null = null;
  private stream: MediaStream | null = null;
  private chunks: Blob[] = [];
  private startedAt = 0;
  private opening = false;
  private generation = 0;
  private closing: Promise<{ blob: Blob; durationMs: number } | null> | null = null;

  get active(): boolean {
    return this.recorder?.state === "recording";
  }

  async begin(): Promise<boolean> {
    if (this.active) return true;
    if (this.opening || this.closing || typeof MediaRecorder === "undefined" || !navigator.mediaDevices?.getUserMedia)
      return false;
    const operation = ++this.generation;
    this.opening = true;
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true, video: false });
      if (operation !== this.generation) {
        stream.getTracks().forEach((track) => track.stop());
        return false;
      }
      this.stream = stream;
      this.chunks = [];
      const type = MediaRecorder.isTypeSupported("audio/webm;codecs=opus") ? "audio/webm;codecs=opus" : "";
      const recorder = new MediaRecorder(stream, type ? { mimeType: type } : undefined);
      this.recorder = recorder;
      recorder.ondataavailable = (event) => {
        if (operation === this.generation && event.data.size > 0) this.chunks.push(event.data);
      };
      this.startedAt = Date.now();
      recorder.start(1000);
      return true;
    } catch {
      if (operation === this.generation) this.release();
      return false;
    } finally {
      if (operation === this.generation) this.opening = false;
    }
  }

  /** Repeated presses share the same stop event. An already-ended track has no future stop event. */
  async finish(): Promise<{ blob: Blob; durationMs: number } | null> {
    if (this.closing) return this.closing;
    const recorder = this.recorder;
    if (!recorder) {
      this.discard();
      return null;
    }
    const operation = this.generation;
    const durationMs = Date.now() - this.startedAt;
    const done = new Promise<void>((resolve) => {
      if (recorder.state === "inactive") return resolve();
      recorder.onstop = () => resolve();
      recorder.stop();
    });
    this.closing = done
      .then(() => {
        if (operation !== this.generation) return null;
        const blob = new Blob(this.chunks, { type: recorder.mimeType || "audio/webm" });
        return blob.size > 0 ? { blob, durationMs } : null;
      })
      .finally(() => {
        if (operation === this.generation) this.release();
      });
    return this.closing;
  }

  discard(): void {
    try {
      if (this.recorder && this.recorder.state !== "inactive") this.recorder.stop();
    } finally {
      this.release();
    }
  }

  private release(): void {
    this.generation++;
    this.opening = false;
    this.closing = null;
    this.stream?.getTracks().forEach((track) => track.stop());
    this.stream = null;
    this.recorder = null;
    this.chunks = [];
  }
}
