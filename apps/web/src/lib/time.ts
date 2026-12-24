/** 83_000 ms → "1:23" (the moment a quote starts in the recording). */
export function clock(ms: number): string {
  const total = Math.max(0, Math.floor(ms / 1000));
  return `${Math.floor(total / 60)}:${String(total % 60).padStart(2, "0")}`;
}

/** The text of an API object in the reader's language, falling back to the other one. */
export function pick(locale: string, fa?: string | null, en?: string | null): string {
  return (locale === "en" ? en || fa : fa || en) ?? "";
}

/** Interview dates are calendar dates in Tehran, even if the server runs in UTC. */
export function nextPracticeDate(now: Date): string {
  const formatter = new Intl.DateTimeFormat("en-US", {
    timeZone: "Asia/Tehran",
    calendar: "gregory",
    year: "numeric",
    month: "numeric",
    day: "numeric",
  });
  const parts = formatter.formatToParts(now);
  const part = (field: "year" | "month" | "day") => Number(parts.find(({ type }) => type === field)?.value);
  const next = new Date(Date.UTC(part("year"), part("month") - 1, part("day") + 1));
  return next.toISOString().slice(0, 10);
}
