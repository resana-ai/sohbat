"use client";

import { Save, Send } from "lucide-react";
import { Alert } from "@resana/ui/alert";
import { Badge } from "@resana/ui/badge";
import { Button } from "@resana/ui/button";
import { Card, CardContent } from "@resana/ui/card";
import { Field } from "@resana/ui/field";
import { Textarea } from "@resana/ui/input";
import { NativeSelect } from "@resana/ui/select";
import { toast } from "@resana/ui/toast";
import { useTranslations } from "next-intl";
import { useState, useTransition } from "react";
import { formatter } from "@/lib/format";
import { clock } from "@/lib/time";
import { saveScorecard } from "../actions";

export interface Scorecard {
  status: string;
  items: {
    competency_id: string;
    name_fa: string;
    name_en: string;
    score: number | string;
    rationale: string;
    evidence: { quote: string; start_ms: number; end_ms?: number; verified?: boolean }[];
  }[];
  summary: string | null;
  notice: string | null;
  decision: string | null;
}

type EditorProps = { liveId: string; card: Scorecard; locale: string };

/** Keep unsaved edits during a refresh, but start from the stored card when its stage changes. */
export function ScorecardEditor(props: EditorProps) {
  return <ScorecardForm key={props.liveId + "/" + props.card.status} {...props} />;
}

function ScorecardForm({ liveId, card, locale }: EditorProps) {
  const t = useTranslations("live");
  const format = formatter(locale);
  const [items, setItems] = useState(card.items);
  const [summary, setSummary] = useState(card.summary ?? "");
  const [decision, setDecision] = useState(card.decision ?? "hold");
  const [pending, start] = useTransition();
  if (card.status === "pending") return <Alert tone="info">{t("scorecardPending")}</Alert>;
  const submitted = card.status === "submitted";
  const locked = submitted || pending;
  const run = (submit: boolean) =>
    start(async () => {
      const result = await saveScorecard(
        liveId,
        items.map((i) => ({ ...i, edited: true })),
        summary,
        submit,
        submit ? decision : undefined,
      );
      if (result.ok) toast({ title: submit ? t("scorecardSubmitted") : t("scorecardSaved"), tone: "success" });
      else toast({ title: result.error.title, description: result.error.detail ?? undefined, tone: "danger" });
    });
  return (
    <div className="flex flex-col gap-4">
      {card.notice === "rules" ? <Alert tone="warning">{t("scorecardRules")}</Alert> : null}
      {submitted ? null : <Alert tone="info">{t("scorecardDraftOnly")}</Alert>}
      {items.map((item, index) => (
        <Card key={item.competency_id}>
          <CardContent className="flex flex-col gap-3 pt-6">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <strong className="min-w-0 wrap-anywhere">
                {locale === "en" ? item.name_en || item.name_fa : item.name_fa}
              </strong>
              <NativeSelect
                aria-label={
                  t("score") +
                  " · " +
                  ((locale === "en" ? item.name_en || item.name_fa : item.name_fa) || item.competency_id)
                }
                className="w-48"
                disabled={locked}
                value={String(item.score)}
                onChange={(e) =>
                  setItems(
                    items.map((x, i) =>
                      i === index
                        ? {
                            ...x,
                            score: e.target.value === "insufficient_evidence" ? e.target.value : Number(e.target.value),
                          }
                        : x,
                    ),
                  )
                }
              >
                <option value="insufficient_evidence">{t("insufficient")}</option>
                {[1, 2, 3, 4].map((n) => (
                  <option key={n} value={n}>
                    {n}
                  </option>
                ))}
              </NativeSelect>
            </div>
            {item.rationale ? <p className="text-sm">{item.rationale}</p> : null}
            <ul className="flex flex-col gap-1">
              {item.evidence.map((e, position) => (
                <li key={position} className="rounded-md bg-surface-2 p-3 text-sm">
                  <blockquote dir="auto" className="break-words leading-7">
                    {e.quote}
                  </blockquote>
                  <div className="mt-1 flex flex-wrap items-center gap-2 text-xs text-muted">
                    <bdi dir="ltr" className="tabular">
                      {format.digits(clock(e.start_ms))}
                      {e.end_ms != null ? " – " + format.digits(clock(e.end_ms)) : null}
                    </bdi>
                    {e.verified === true ? <Badge>{t("verified")}</Badge> : null}
                  </div>
                </li>
              ))}
            </ul>
          </CardContent>
        </Card>
      ))}
      <Field label={t("summary")}>
        <Textarea
          rows={5}
          maxLength={6000}
          value={summary}
          onChange={(e) => setSummary(e.target.value)}
          disabled={locked}
        />
      </Field>
      {submitted ? (
        <div className="flex flex-wrap items-center gap-3">
          <Badge tone="product">{t("submitted")}</Badge>
          {card.decision === "advance" || card.decision === "hold" || card.decision === "decline" ? (
            <span className="text-sm">{t(`decisions.${card.decision}`)}</span>
          ) : null}
        </div>
      ) : (
        <div className="flex flex-wrap items-end gap-3">
          <Field label={t("decision")}>
            <NativeSelect
              disabled={pending}
              value={decision}
              onChange={(e) => setDecision(e.target.value)}
              className="w-48"
            >
              {(["advance", "hold", "decline"] as const).map((d) => (
                <option key={d} value={d}>
                  {t(`decisions.${d}`)}
                </option>
              ))}
            </NativeSelect>
          </Field>
          <Button variant="outline" onClick={() => run(false)} loading={pending}>
            <Save aria-hidden /> {t("saveDraft")}
          </Button>
          <Button onClick={() => run(true)} loading={pending}>
            <Send aria-hidden /> {t("submit")}
          </Button>
        </div>
      )}
    </div>
  );
}
