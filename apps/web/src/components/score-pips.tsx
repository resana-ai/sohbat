/** A 1–4 score as four pips (and the number for screen readers); null is "not enough evidence". */
export function ScorePips({ score, label }: { score: number | null | "insufficient_evidence"; label: string }) {
  const value = typeof score === "number" ? score : 0;
  return (
    <span className="inline-flex items-center gap-1" role="img" aria-label={`${label}: ${value || "—"}`}>
      {[1, 2, 3, 4].map((n) => (
        <span key={n} aria-hidden className={`h-2.5 w-5 rounded-full ${n <= value ? "bg-product" : "bg-surface-2"}`} />
      ))}
    </span>
  );
}
