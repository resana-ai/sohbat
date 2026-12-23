"use client";

import { Button } from "@resana/ui/button";
import { toast } from "@resana/ui/toast";
import { Play } from "lucide-react";
import { useState } from "react";

/** Plays the audio from a quote's second through a five-minute signed link (never a download). */
export function ClipPlayer({
  sessionId,
  startMs,
  label,
  unavailable,
}: {
  sessionId: string;
  startMs: number;
  label: string;
  unavailable: string;
}) {
  const [src, setSrc] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  return (
    <span className="inline-flex flex-col gap-1">
      <Button
        size="sm"
        variant="outline"
        loading={busy}
        onClick={async () => {
          setBusy(true);
          setSrc(null);
          try {
            const response = await fetch(`/api/media?session=${encodeURIComponent(sessionId)}&start_ms=${startMs}`, {
              cache: "no-store",
              signal: AbortSignal.timeout(12_000),
            });
            if (!response.ok) throw new Error("Recording unavailable");
            const body: { url?: unknown } = await response.json();
            if (typeof body.url !== "string" || !body.url) throw new Error("Missing playback URL");
            setSrc(body.url);
          } catch {
            toast({ title: unavailable, tone: "warning" });
          } finally {
            setBusy(false);
          }
        }}
      >
        <Play aria-hidden /> {label}
      </Button>
      {src ? (
        <audio
          src={src}
          controls
          autoPlay
          onError={() => {
            setSrc(null);
            toast({ title: unavailable, tone: "warning" });
          }}
          controlsList="nodownload noplaybackrate"
          className="h-8 w-56 max-w-full"
        />
      ) : null}
    </span>
  );
}
