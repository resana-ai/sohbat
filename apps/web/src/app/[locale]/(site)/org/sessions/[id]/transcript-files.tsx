"use client";

import { Button } from "@resana/ui/button";
import { Download } from "lucide-react";
import { asText, asVtt, type Line } from "@/lib/transcript";

/** Saves the transcript that is on the page as a text or subtitle file; nothing is sent anywhere. */
export function TranscriptFiles({
  id,
  lines,
  labels,
}: {
  id: string;
  lines: Line[];
  labels: { text: string; vtt: string; candidate: string; note: string };
}) {
  const name = (speaker: string) => (speaker === "ai" ? "AI" : labels.candidate);
  const save = (body: string, type: string, ending: string) => {
    const url = URL.createObjectURL(new Blob([body], { type: `${type};charset=utf-8` }));
    const link = Object.assign(document.createElement("a"), { href: url, download: `transcript-${id}.${ending}` });
    link.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  };
  return (
    <div className="mt-4 flex flex-wrap items-center gap-2">
      <Button size="sm" variant="outline" onClick={() => save(asText(lines, name), "text/plain", "txt")}>
        <Download />
        {labels.text}
      </Button>
      <Button size="sm" variant="outline" onClick={() => save(asVtt(lines, name), "text/vtt", "vtt")}>
        <Download />
        {labels.vtt}
      </Button>
      <p className="basis-full text-xs text-muted">{labels.note}</p>
    </div>
  );
}
