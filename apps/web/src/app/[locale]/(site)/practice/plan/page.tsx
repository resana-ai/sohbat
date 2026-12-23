import { ProductFigure } from "@/components/product-figure";
import { Alert } from "@resana/ui/alert";
import { Badge } from "@resana/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@resana/ui/card";
import { Empty } from "@/components/empty";
import { Field } from "@resana/ui/field";
import { Input } from "@resana/ui/input";
import { NativeSelect } from "@resana/ui/select";
import { PageHeader } from "@resana/ui/page-header";
import { Table, TBody, TD, TH, THead, TR } from "@resana/ui/table";
import { getLocale, getNow, getTranslations, setRequestLocale } from "next-intl/server";
import { ActionButton, ActionForm, SubmitButton } from "@/components/action-form";
import { TimeField } from "@/components/date-time-field";
import { DateField } from "@/components/date-field";
import { api } from "@/lib/api/client";
import { unwrap } from "@/lib/api/server";
import { formatter } from "@/lib/format";
import type { Page, Plan, TemplateSummary } from "@/lib/types";
import { nextPracticeDate, pick } from "@/lib/time";
import { createPlan, deletePlan, patchPlan } from "../actions";

type Props = { params: Promise<{ locale: string }> };

export default async function PlanPage({ params }: Props) {
  const { locale } = await params;
  setRequestLocale(locale);
  const t = await getTranslations("plan");
  const f = formatter(await getLocale());
  const client = await api();
  const plans = unwrap(await client.GET<Page<Plan>>("/v1/practice/plans")).items;
  const templates = unwrap(await client.GET<Page<TemplateSummary>>("/v1/practice/templates")).items;
  const active = plans.find((p) => p.status !== "closed") ?? null;
  const tomorrow = nextPracticeDate(await getNow());
  return (
    <>
      <div className="workspace-intro section-intro">
        <PageHeader title={t("title")} description={t("description")} />
        <ProductFigure panel links={["/practice", "/practice/progress"]} />
      </div>
      <div className="grid gap-6 lg:grid-cols-[22rem_1fr]">
        <Card>
          <CardHeader>
            <CardTitle>{t("create")}</CardTitle>
          </CardHeader>
          <CardContent>
            <ActionForm action={createPlan} className="flex flex-col gap-4">
              <Field label={t("interviewDate")} required>
                <DateField name="interview_date" min={tomorrow} />
              </Field>
              <Field label={t("template")} optional>
                <NativeSelect name="template_id" defaultValue="">
                  <option value="">—</option>
                  {templates.map((x) => (
                    <option key={x.id} value={x.id}>
                      {pick(locale, x.title_fa, x.title_en)}
                    </option>
                  ))}
                </NativeSelect>
              </Field>
              <Field label={t("dailyMinutes")}>
                <Input name="daily_minutes" type="number" min={10} max={60} defaultValue={15} ltr />
              </Field>
              <fieldset className="flex flex-col gap-2">
                <legend className="mb-1 text-sm font-medium">{t("freeDays")}</legend>
                <div className="flex flex-wrap gap-3">
                  {[0, 1, 2, 3, 4, 5, 6].map((d) => (
                    <label key={d} className="flex items-center gap-1.5 text-sm">
                      <input type="checkbox" name="free_weekdays" value={d} defaultChecked={d !== 6} />{" "}
                      {t(`weekdays.${d}`)}
                    </label>
                  ))}
                </div>
              </fieldset>
              <Field label={t("channel")}>
                <NativeSelect name="channel" defaultValue="email">
                  {(["email", "telegram", "bale", "sms", "push"] as const).map((c) => (
                    <option key={c} value={c}>
                      {t(c)}
                    </option>
                  ))}
                </NativeSelect>
              </Field>
              <Field label={t("reminderTime")}>
                <TimeField name="reminder_time" defaultValue="18:00" />
              </Field>
              <p className="text-xs text-muted">{t("quietNote")}</p>
              <SubmitButton>{t("create")}</SubmitButton>
            </ActionForm>
          </CardContent>
        </Card>
        <div className="flex flex-col gap-4">
          {active ? (
            <>
              <Card>
                <CardHeader>
                  <CardTitle className="flex items-center justify-between gap-3">
                    <span>
                      {t("interviewDate")}: {f.date(active.interview_date)}
                    </span>
                    <Badge tone={active.status === "active" ? "product" : "warning"}>
                      {t(active.status as "active")}
                    </Badge>
                  </CardTitle>
                </CardHeader>
                <CardContent className="flex flex-col gap-4">
                  <p className="text-sm">
                    {t("focus")}: {active.focus_competencies.join("، ")}
                  </p>
                  <div className="flex flex-wrap items-end gap-3">
                    <ActionForm action={patchPlan} className="flex flex-wrap items-end gap-3">
                      <input type="hidden" name="plan_id" value={active.id} />
                      <input type="hidden" name="version" value={active.version} />
                      <Field label={t("move")}>
                        <DateField name="interview_date" min={tomorrow} />
                      </Field>
                      <SubmitButton variant="outline">{t("move")}</SubmitButton>
                    </ActionForm>
                    <ActionForm action={patchPlan} className="flex items-end gap-3">
                      <input type="hidden" name="plan_id" value={active.id} />
                      <input type="hidden" name="version" value={active.version} />
                      <input type="hidden" name="status" value={active.status === "active" ? "paused" : "active"} />
                      <SubmitButton variant="ghost">
                        {active.status === "active" ? t("paused") : t("active")}
                      </SubmitButton>
                    </ActionForm>
                    <ActionButton
                      variant="ghost"
                      action={deletePlan}
                      fields={{ plan_id: active.id }}
                      confirm={{ title: t("delete"), label: t("delete"), tone: "danger" }}
                    >
                      {t("delete")}
                    </ActionButton>
                  </div>
                </CardContent>
              </Card>
              <Table aria-label={t("days")}>
                <THead>
                  <TR>
                    <TH>{t("days")}</TH>
                    <TH>{t("focus")}</TH>
                    <TH>{t("dailyMinutes")}</TH>
                  </TR>
                </THead>
                <TBody>
                  {active.days.map((d) => (
                    <TR key={d.date}>
                      <TD mobileLabel={t("days")} className="tabular">
                        {f.date(d.date)}
                      </TD>
                      <TD mobileLabel={t("focus")}>
                        {d.kind === "review" ? <Badge tone="info">{t("review")}</Badge> : null} {d.focus.join("، ")}
                      </TD>
                      <TD mobileLabel={t("dailyMinutes")} className="tabular">
                        {f.digits(d.minutes)}
                      </TD>
                    </TR>
                  ))}
                </TBody>
              </Table>
            </>
          ) : (
            <Empty title={t("none")} />
          )}
          {plans.some((p) => p.status === "closed") ? <Alert tone="info">{t("closed")}</Alert> : null}
        </div>
      </div>
    </>
  );
}
