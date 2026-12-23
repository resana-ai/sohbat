"use client";

import { Button } from "@resana/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@resana/ui/card";
import { Field } from "@resana/ui/field";
import { Input, Textarea } from "@resana/ui/input";
import { NativeSelect } from "@resana/ui/select";
import { toast } from "@resana/ui/toast";
import { Save } from "lucide-react";
import { unstable_rethrow } from "next/navigation";
import { useLocale, useTranslations } from "next-intl";
import { useState, useTransition } from "react";
import { submitReview } from "../actions";

interface Comp {
  competency_id: string;
  name_fa: string;
  name_en: string;
  score: number | "insufficient_evidence";
}

/** The person's review: accept or change each score (with a reason) and record the decision. */
export function ReviewPanel({
  sessionId,
  competencies,
  current,
}: {
  sessionId: string;
  competencies: Comp[];
  current: { decision: string; final_scores: Record<string, number | string> } | null;
}) {
  const t = useTranslations("report");
  const errors = useTranslations("errors");
  const locale = useLocale();
  const [scores, setScores] = useState<Record<string, string>>(
    Object.fromEntries(
      competencies.map((c) => [c.competency_id, String(current?.final_scores?.[c.competency_id] ?? c.score)]),
    ),
  );
  const [reasons, setReasons] = useState<Record<string, string>>({});
  const [decision, setDecision] = useState(current?.decision ?? "hold");
  const [notes, setNotes] = useState("");
  const [pending, start] = useTransition();
  const changed = (c: Comp) =>
    String(scores[c.competency_id]) !== String(current?.final_scores?.[c.competency_id] ?? c.score);
  const label = (c: Comp) => (locale === "en" ? c.name_en || c.name_fa : c.name_fa) || c.competency_id;
  const corrections = competencies.filter(changed);
  const incomplete = corrections.some((c) => !reasons[c.competency_id]?.trim());
  return (
    <Card>
      <CardHeader>
        <CardTitle>{t("review")}</CardTitle>
      </CardHeader>
      <CardContent className="flex flex-col gap-4">
        <p className="text-sm text-muted">{t("reviewHelp")}</p>
        {competencies.map((c) => (
          <div key={c.competency_id} className="grid items-end gap-3 md:grid-cols-[1fr_9rem_1fr]">
            <span className="min-w-0 wrap-anywhere text-sm font-medium">{label(c)}</span>
            <Field label={t("finalScore")}>
              <NativeSelect
                aria-label={t("finalScore") + " · " + label(c)}
                disabled={pending}
                value={scores[c.competency_id]}
                onChange={(e) => setScores({ ...scores, [c.competency_id]: e.target.value })}
              >
                <option value="insufficient_evidence">{t("insufficient")}</option>
                {[1, 2, 3, 4].map((n) => (
                  <option key={n} value={n}>
                    {n}
                  </option>
                ))}
              </NativeSelect>
            </Field>
            {changed(c) ? (
              <Field label={t("reason")} required>
                <Input
                  aria-label={t("reason") + " · " + label(c)}
                  disabled={pending}
                  required
                  value={reasons[c.competency_id] ?? ""}
                  onChange={(e) => setReasons({ ...reasons, [c.competency_id]: e.target.value })}
                />
              </Field>
            ) : (
              <span />
            )}
          </div>
        ))}
        <fieldset className="flex flex-wrap gap-4" disabled={pending}>
          <legend className="mb-1 text-sm font-medium">{t("decision")}</legend>
          {(["advance", "hold", "decline"] as const).map((d) => (
            <label key={d} className="flex items-center gap-2 text-sm">
              <input type="radio" name="decision" value={d} checked={decision === d} onChange={() => setDecision(d)} />{" "}
              {t(`decisions.${d}`)}
            </label>
          ))}
        </fieldset>
        {decision === "decline" ? <p className="text-xs text-muted">{t("declineNote")}</p> : null}
        <Field label={t("notes")} optional>
          <Textarea
            rows={3}
            disabled={pending}
            maxLength={4000}
            value={notes}
            onChange={(e) => setNotes(e.target.value)}
          />
        </Field>
        <div>
          <Button
            disabled={incomplete}
            loading={pending}
            onClick={() =>
              start(async () => {
                const body: Record<string, number | "insufficient_evidence"> = {};
                const why: Record<string, string> = {};
                for (const { competency_id: id } of corrections) {
                  const score = scores[id];
                  body[id] = score === "insufficient_evidence" ? score : Number(score);
                  why[id] = reasons[id]!.trim();
                }
                try {
                  const result = await submitReview(sessionId, {
                    decision,
                    scores: body,
                    reasons: why,
                    notes: notes || undefined,
                  });
                  if (result.ok) toast({ title: t("saved"), tone: "success" });
                  else
                    toast({ title: result.error.title, description: result.error.detail ?? undefined, tone: "danger" });
                } catch (cause) {
                  unstable_rethrow(cause);
                  toast({ title: errors("genericTitle"), tone: "danger" });
                }
              })
            }
          >
            <Save aria-hidden />
            {t("saveReview")}
          </Button>
        </div>
      </CardContent>
    </Card>
  );
}
