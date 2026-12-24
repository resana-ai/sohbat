export interface Line {
  speaker: string;
  kind: string;
  text: string;
  start_ms: number;
  end_ms?: number | null;
}

const two = (n: number) => String(n).padStart(2, "0");
/** 01:02:03.450, as WebVTT writes a time. */
export function stamp(ms: number): string {
  const s = Math.floor(ms / 1000);
  return `${two(Math.floor(s / 3600))}:${two(Math.floor((s % 3600) / 60))}:${two(s % 60)}.${String(Math.floor(ms % 1000)).padStart(3, "0")}`;
}

const spoken = (lines: Line[]) => lines.filter((l) => l.kind !== "system" && l.text.trim());

const oneLine = (text: string) => text.replace(/\s*[\r\n\u2028\u2029]+\s*/g, " ").trim();

/** Plain text: a time, who spoke, what was said. One line each, so an answer cannot look like somebody else's line. */
export function asText(lines: Line[], name: (speaker: string) => string): string {
  return (
    spoken(lines)
      .map((l) => `[${stamp(l.start_ms).slice(0, 8)}] ${name(l.speaker)}: ${oneLine(l.text)}`)
      .join("\n") + "\n"
  );
}

/** WebVTT, which players and note-taking tools read next to a recording. A cue always lasts and never holds markup. */
export function asVtt(lines: Line[], name: (speaker: string) => string): string {
  const clean = (text: string) => oneLine(text).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
  const cues = spoken(lines).map((l, i, all) => {
    const next = all[i + 1]?.start_ms;
    const end = l.end_ms && l.end_ms > l.start_ms ? l.end_ms : next && next > l.start_ms ? next : l.start_ms + 2000;
    return `${i + 1}\n${stamp(l.start_ms)} --> ${stamp(end)}\n<v ${clean(name(l.speaker))}>${clean(l.text)}`;
  });
  return `WEBVTT\n\n${cues.join("\n\n")}\n`;
}
