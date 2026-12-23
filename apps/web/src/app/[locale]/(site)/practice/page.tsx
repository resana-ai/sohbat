import { io } from "next/cache";
import { Timer, NotebookPen, ChartSpline, BookOpenText } from "lucide-react";
import { Link as BoardLink } from "@/i18n/navigation";
import { Suspense } from "react";
import { LoadingScreen } from "@resana/ui/loading";
import { ProductFigure } from "@/components/product-figure";
import { Badge } from "@resana/ui/badge";
import { Button } from "@resana/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@resana/ui/card";
import { Empty } from "@/components/empty";
import { Pager, param } from "@/components/pager";
import { Field } from "@resana/ui/field";
import { Textarea } from "@resana/ui/input";
import { NativeSelect } from "@resana/ui/select";
import { PageHeader } from "@resana/ui/page-header";
import { SectionTitle } from "@resana/ui/section-title";
import { getLocale, getTranslations, setRequestLocale } from "next-intl/server";
import { ActionForm, SubmitButton } from "@/components/action-form";
import { SignInHere } from "@/components/sign-in-here";
import { AppLink } from "@/components/app-link";
import { Status } from "@/components/status";
import { api } from "@/lib/api/client";
import { unwrap } from "@/lib/api/server";
import { formatter } from "@/lib/format";
import { historyPage } from "@/lib/history";
import { CopilotReview } from "@/components/copilot-review";
import { copilotContext, copilotUrl } from "@/lib/copilot";
import { getMe, LEVEL, hasSession } from "@/lib/session";
import { pick } from "@/lib/time";
import type { Page, PracticeSession, TemplateSummary } from "@/lib/types";
import { importJobAd } from "./actions";
import { InterviewRehearsal } from "@/components/workbench";

type Props = {
  params: Promise<{ locale: string }>;
  searchParams: Promise<Record<string, string | string[] | undefined>>;
};

export async function generateMetadata({ params }: Props) {
  const { locale } = await params;
  return { title: (await getTranslations({ locale, namespace: "practice" }))("title") };
}

export default async function PracticePage({ params, searchParams }: Props) {
  const { locale } = await params;
  setRequestLocale(locale);
  const t = await getTranslations("common");
  return (
    <Suspense fallback={<LoadingScreen label={t("loading")} />}>
      <PracticeContent locale={locale} searchParams={searchParams} />
    </Suspense>
  );
}

async function PracticeContent({ locale, searchParams }: { locale: string; searchParams: Props["searchParams"] }) {
  // Platform requests allocate per-request IDs and depend on the active Core session.
  await io();
  const sp = await searchParams;
  const role = param(sp, "role");
  const type = param(sp, "type");
  const cursor = param(sp, "cursor");
  const t = await getTranslations("practice");
  const f = formatter(await getLocale());
  const client = await api();
  const templates = unwrap(
    await client.GET<Page<TemplateSummary>>("/v1/practice/templates", { params: { query: { role, type } } }),
  );
  const all =
    role || type ? unwrap(await client.GET<Page<TemplateSummary>>("/v1/practice/templates")).items : templates.items;
  const signedIn = await hasSession();
  const me = signedIn && copilotUrl() ? await getMe() : null;
  const history = signedIn
    ? historyPage(
        await client.GET<Page<PracticeSession>>("/v1/practice/sessions", { params: { query: { limit: 6, cursor } } }),
        cursor,
      )
    : null;
  return (
    <>
      <div className="workspace-intro">
        <PageHeader title={t("title")} description={t("description")} />
        <ProductFigure panel />
      </div>
      <CopilotReview
        locale={locale}
        context={me && me.level >= LEVEL.interviewer ? copilotContext(me.org_id, me.orgs) : null}
      />
      <nav className="board-actions" aria-label={locale === "fa" ? "دسترسی سریع" : "Quick actions"}>
        <BoardLink href="/practice#rehearsal">
          <Timer aria-hidden />
          {locale === "fa" ? "تمرین دو دقیقه‌ای" : "Timed rehearsal"}
        </BoardLink>
        <BoardLink href="/practice/plan">
          <NotebookPen aria-hidden />
          {locale === "fa" ? "برنامهٔ من" : "My plan"}
        </BoardLink>
        <BoardLink href="/practice/progress">
          <ChartSpline aria-hidden />
          {locale === "fa" ? "پیشرفت" : "Progress"}
        </BoardLink>
        <BoardLink href="/docs">
          <BookOpenText aria-hidden />
          {locale === "fa" ? "راهنما" : "Guide"}
        </BoardLink>
      </nav>
      <div id="rehearsal">
        <InterviewRehearsal roles={templates.items} fa={locale === "fa"} />
      </div>
      <form className="mb-6 flex flex-wrap items-end gap-3" aria-label={t("role")}>
        <label className="grid gap-2 text-sm font-medium">
          {t("role")}
          <NativeSelect name="role" defaultValue={role ?? ""}>
            <option value="">{t("allRoles")}</option>
            {all.map((x) => (
              <option key={x.role} value={x.role}>
                {pick(locale, x.title_fa, x.title_en)}
              </option>
            ))}
          </NativeSelect>
        </label>
        <label className="grid gap-2 text-sm font-medium">
          {t("type")}
          <NativeSelect name="type" defaultValue={type ?? ""}>
            <option value="">{t("allTypes")}</option>
            {(["behavioral", "technical", "mixed"] as const).map((k) => (
              <option key={k} value={k}>
                {t(k)}
              </option>
            ))}
          </NativeSelect>
        </label>
        <Button type="submit" variant="outline">
          {t("title")}
        </Button>
      </form>
      <ul className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
        {templates.items.map((tpl) => (
          <li key={tpl.id}>
            <Card interactive className="h-full">
              <CardHeader>
                <CardTitle>{pick(locale, tpl.title_fa, tpl.title_en)}</CardTitle>
                <CardDescription>{pick(locale, tpl.summary_fa, tpl.summary_en)}</CardDescription>
              </CardHeader>
              <CardContent className="flex flex-wrap items-center gap-2">
                <Badge tone="info">{t(tpl.type)}</Badge>
                <Badge>
                  {f.digits(tpl.default_duration_min)} {locale === "fa" ? "دقیقه" : "min"}
                </Badge>
                <Button asChild size="sm" className="ms-auto">
                  <AppLink href={`/practice/${tpl.id}`}>{t("details")}</AppLink>
                </Button>
              </CardContent>
            </Card>
          </li>
        ))}
      </ul>
      <section className="mt-10" aria-labelledby="jobad">
        <Card>
          <CardHeader>
            <CardTitle id="jobad">{t("jobAd")}</CardTitle>
            <CardDescription>{t("jobAdBody")}</CardDescription>
          </CardHeader>
          <CardContent>
            {signedIn ? (
              <ActionForm action={importJobAd} className="flex flex-col gap-4">
                <Field label={t("jobText")} required>
                  <Textarea name="text" rows={6} required minLength={40} />
                </Field>
                <div className="flex flex-wrap items-end gap-3">
                  <Field label={t("language")}>
                    <NativeSelect name="language" defaultValue={locale}>
                      <option value="fa">فارسی</option>
                      <option value="en">English</option>
                    </NativeSelect>
                  </Field>
                  <Field label={t("duration")}>
                    <NativeSelect name="duration_min" defaultValue="15">
                      {[10, 15, 20].map((d) => (
                        <option key={d} value={d}>
                          {f.digits(d)}
                        </option>
                      ))}
                    </NativeSelect>
                  </Field>
                  <SubmitButton>{t("buildQuestions")}</SubmitButton>
                </div>
              </ActionForm>
            ) : (
              <Button asChild>
                <SignInHere returnTo={`${locale === "en" ? "/en" : ""}/practice`}>
                  {locale === "fa" ? "ورود با رسانا" : "Sign in with Resana"}
                </SignInHere>
              </Button>
            )}
          </CardContent>
        </Card>
      </section>
      <section className="mt-10" aria-labelledby="history">
        <SectionTitle id="history" className="mb-3 text-lg font-bold">
          {t("history")}
        </SectionTitle>
        {history && history.items.length ? (
          <ul className="flex flex-col gap-2">
            {history.items.map((s) => (
              <li key={s.id}>
                <AppLink
                  href={`/practice/sessions/${s.id}`}
                  className="flex items-center justify-between gap-3 rounded-lg border border-border p-3 hover:bg-surface-2"
                >
                  <span className="tabular text-sm">{f.dateTime(s.created_at)}</span>
                  <span className="flex items-center gap-2">
                    <Status value={s.feedback_ready ? "ready" : s.status} />
                  </span>
                </AppLink>
              </li>
            ))}
          </ul>
        ) : (
          <Empty title={t(history && cursor ? "emptyPage" : "noHistory")} />
        )}
        {history ? (
          <Pager path="/practice" params={{ role, type, cursor }} next={history.next_cursor} anchor="history" />
        ) : null}
      </section>
    </>
  );
}
