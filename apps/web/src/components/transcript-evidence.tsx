"use client";

import { TextQuote } from "lucide-react";
import { formatter } from "@/lib/format";

export interface TranscriptEdit {
  segment_id: string;
  corrected_by: string;
  reason: string | null;
  at: string;
}

export function SourceTimestamp({
  segmentId,
  range,
  locale,
}: {
  segmentId?: string | null;
  range: string;
  locale: string;
}) {
  if (!segmentId)
    return (
      <bdi dir="ltr" className="tabular">
        {range}
      </bdi>
    );
  const id = `segment-${segmentId}`;
  return (
    <a
      href={`#${id}`}
      className="inline-flex min-h-11 flex-wrap items-center gap-2 rounded-sm text-fg underline underline-offset-4 focus-visible:outline-2 focus-visible:outline-ring"
      onClick={() => {
        const line = document.getElementById(id);
        const details = line?.closest("details");
        if (details) details.open = true;
        line?.focus({ preventScroll: true });
      }}
    >
      <TextQuote className="size-4" aria-hidden />
      <span>{locale === "fa" ? "متن اصلی" : "Show source"}</span>
      <bdi dir="ltr" className="tabular">
        {range}
      </bdi>
    </a>
  );
}

export function CorrectionHistory({ edits, locale }: { edits: TranscriptEdit[]; locale: string }) {
  if (!edits.length) return null;
  const format = formatter(locale);
  return (
    <ol
      aria-label={locale === "fa" ? "سابقه اصلاحات" : "Edit history"}
      className="mt-2 space-y-2 border-s border-line ps-3 text-xs leading-6 text-muted"
    >
      {edits.map((edit, index) => (
        <li key={index}>
          <span>
            {locale === "fa" ? "اصلاح‌کننده" : "Edited by"}{" "}
            <bdi className="break-all font-semibold text-fg">{edit.corrected_by}</bdi>
          </span>
          {" · "}
          <time dateTime={edit.at}>{format.dateTime(edit.at)}</time>
          {edit.reason ? <p className="break-words">{edit.reason}</p> : null}
        </li>
      ))}
    </ol>
  );
}
