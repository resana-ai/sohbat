import { Alert } from "@resana/ui/alert";
import { Badge } from "@resana/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@resana/ui/card";
import { Field } from "@resana/ui/field";
import { Input } from "@resana/ui/input";
import { NativeSelect } from "@resana/ui/select";
import { crumbLink } from "@/components/app-link";
import { PageHeader } from "@resana/ui/page-header";
import { SectionTitle } from "@resana/ui/section-title";
import { getLocale, getTranslations, setRequestLocale } from "next-intl/server";
import { ActionButton, ActionForm, SubmitButton } from "@/components/action-form";
import { ScorePips } from "@/components/score-pips";
import { Status } from "@/components/status";
import { api } from "@/lib/api/client";
import { unwrap } from "@/lib/api/server";
import { formatter } from "@/lib/format";
import { clock, pick } from "@/lib/time";
import type { Feedback, PracticeSession } from "@/lib/types";
import { deleteSession, keepAudio, rateFeedback, retryQuestion } from "../../actions";
import { RetryButton } from "./retry-button";

type Props = { params: Promise<{ locale: string; id: string }> };

export default async function FeedbackPage({ params }: Props) {
  const { locale, id } = await params;
  setRequestLocale(locale);
  const t = await getTranslations("feedback");
  const f = formatter(await getLocale());
  const client = await api();
  const session = unwrap(await client.GET<PracticeSession>(`/v1/practice/sessions/${id}`));
  const fb = unwrap(await client.GET<Feedback>(`/v1/practice/sessions/${id}/feedback`));
  return (
    <>
      <PageHeader
        title={t("title")}
        meta={<Status value={fb.status === "ready" ? "ready" : session.status} />}
        description={t("audioNote")}
        renderLink={crumbLink}
        breadcrumbs={[{ label: "Sohbat", href: "/practice" }, { label: t("title") }]}
        actions={
          <ActionButton
            variant="outline"
            action={deleteSession}
            fields={{ session_id: id }}
            confirm={{
              title: t("deleteSession"),
              description: t("deleteConfirm"),
              label: t("deleteSession"),
              tone: "danger",
            }}
          >
            {t("deleteSession")}
          </ActionButton>
        }
      />
      {fb.status !== "ready" ? (
        <Alert tone="info">{t("pending")}</Alert>
      ) : (
        <div className="flex flex-col gap-6">
          {fb.notice === "rules" ? <Alert tone="warning">{t("rulesNotice")}</Alert> : null}
          {fb.items.map((item, i) => (
            <Card key={item.question_id}>
              <CardHeader>
                <CardTitle className="flex flex-wrap items-center justify-between gap-3">
                  <span>
                    {f.digits(i + 1)}. {pick(locale, item.question_fa, item.question_en)}
                  </span>
                  <span className="flex items-center gap-2 text-sm font-normal">
                    <Badge tone="info">{pick(locale, item.competency.name_fa, item.competency.name_en)}</Badge>
                    <ScorePips score={item.score} label={t("score")} />
                    <span className="tabular text-muted">
                      {item.score ? f.digits(item.score) : "—"} {t("of4")}
                    </span>
                  </span>
                </CardTitle>
              </CardHeader>
              <CardContent className="flex flex-col gap-4">
                <div aria-label={t("star")} className="flex flex-wrap gap-2">
                  {(["situation", "task", "action", "result"] as const).map((k) => (
                    <Badge key={k} tone={item.star[k] ? "product" : "neutral"}>
                      {item.star[k] ? "✓" : "○"} {t(k)}
                    </Badge>
                  ))}
                </div>
                {item.quotes.length ? (
                  <section aria-label={t("quotes")}>
                    <SectionTitle as="h3" className="mb-1 text-sm font-semibold">
                      {t("quotes")}
                    </SectionTitle>
                    <ul className="flex flex-col gap-1">
                      {item.quotes.map((q) => (
                        <li key={q.quote} className="rounded-md bg-surface-2 p-2 text-sm">
                          <span className="tabular me-2 text-xs text-muted">{f.digits(clock(q.start_ms))}</span>«
                          {q.quote}»
                        </li>
                      ))}
                    </ul>
                  </section>
                ) : null}
                <div className="grid gap-4 md:grid-cols-2">
                  <section>
                    <SectionTitle as="h3" className="mb-1 text-sm font-semibold">
                      {t("strengths")}
                    </SectionTitle>
                    <ul className="list-disc ps-5 text-sm">
                      {item.strengths.map((s) => (
                        <li key={s}>{s}</li>
                      ))}
                    </ul>
                  </section>
                  <section>
                    <SectionTitle as="h3" className="mb-1 text-sm font-semibold">
                      {t("improve")}
                    </SectionTitle>
                    <ul className="list-disc ps-5 text-sm">
                      {item.improvements.map((s) => (
                        <li key={s}>{s}</li>
                      ))}
                    </ul>
                  </section>
                </div>
                {item.ask_for_detail ? (
                  <Alert tone="warning" title={t("askDetail")}>
                    {t("askDetailBody")}
                  </Alert>
                ) : item.better_answer ? (
                  <section>
                    <SectionTitle as="h3" className="mb-1 text-sm font-semibold">
                      {t("better")}
                    </SectionTitle>
                    <p className="rounded-md border border-product/40 bg-product/5 p-3 text-sm leading-7">
                      {item.better_answer}
                    </p>
                  </section>
                ) : null}
                {item.previous ? (
                  <p className="text-sm text-muted">
                    {t("previous")}: {item.previous.score ? f.digits(item.previous.score) : "—"} →{" "}
                    {item.score ? f.digits(item.score) : "—"}
                  </p>
                ) : null}
                <p className="text-xs text-muted">
                  {t("metrics")}: {f.digits(item.metrics.words ?? 0)} {t("words")}
                  {item.metrics.filler_words ? ` · ${f.digits(item.metrics.filler_words)} ${t("fillers")}` : ""}
                  {item.metrics.words_per_minute ? ` · ${f.digits(item.metrics.words_per_minute)} ${t("pace")}` : ""}
                </p>
                <RetryButton
                  sessionId={id}
                  questionId={item.question_id}
                  action={retryQuestion}
                  label={t("retry")}
                  hint={t("retryHint")}
                />
              </CardContent>
            </Card>
          ))}
          <Card>
            <CardHeader>
              <CardTitle>{t("rate")}</CardTitle>
            </CardHeader>
            <CardContent>
              <ActionForm action={rateFeedback} success={t("thanks")} className="flex flex-wrap items-end gap-3">
                <input type="hidden" name="session_id" value={id} />
                <Field label={t("rate")}>
                  <NativeSelect name="rating" defaultValue="5">
                    {[5, 4, 3, 2, 1].map((n) => (
                      <option key={n} value={n}>
                        {f.digits(n)}
                      </option>
                    ))}
                  </NativeSelect>
                </Field>
                <Field label={t("rateReason")} className="min-w-64 flex-1" optional>
                  <Input name="reason" maxLength={400} />
                </Field>
                <SubmitButton>{t("rate")}</SubmitButton>
              </ActionForm>
              <div className="mt-4">
                <ActionButton variant="ghost" action={keepAudio} fields={{ session_id: id }}>
                  {t("keepAudio")}
                </ActionButton>
              </div>
            </CardContent>
          </Card>
        </div>
      )}
    </>
  );
}
