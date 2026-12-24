import { Badge, type BadgeTone } from "@resana/ui/badge";
import { useTranslations } from "next-intl";

const TONES: Record<string, BadgeTone> = {
  draft: "neutral",
  publishing: "warning",
  published: "product",
  archived: "neutral",
  open: "product",
  closed: "neutral",
  created: "neutral",
  sent: "info",
  opened: "info",
  in_progress: "info",
  interrupted: "warning",
  completed: "product",
  partial: "warning",
  evaluated: "product",
  expired: "neutral",
  revoked: "neutral",
  withdrawn: "neutral",
  paused_alt: "warning",
  waiting: "neutral",
  live: "product",
  reconnecting: "warning",
  voided: "neutral",
  pending: "warning",
  ready: "product",
  reviewed: "product",
  superseded: "neutral",
  not_started: "neutral",
  scheduled: "info",
  ended: "product",
  cancelled: "neutral",
  active: "product",
  paused: "warning",
  advance: "product",
  hold: "warning",
  decline: "neutral",
  offered: "info",
  rules: "warning",
  model: "product",
  link: "info",
};

/** A status badge with the word of the user's language (``status.<value>``). */
export function Status({ value }: { value: string }) {
  const t = useTranslations("status");
  return (
    <Badge tone={TONES[value] ?? "neutral"} dot>
      {t.has(value) ? t(value) : value}
    </Badge>
  );
}
