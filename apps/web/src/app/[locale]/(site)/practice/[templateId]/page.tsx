import { Alert } from "@resana/ui/alert";
import { Badge } from "@resana/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@resana/ui/card";
import { crumbLink } from "@/components/app-link";
import { PageHeader } from "@resana/ui/page-header";
import { getLocale, getTranslations, setRequestLocale } from "next-intl/server";
import { SignInHere } from "@/components/sign-in-here";
import { api } from "@/lib/api/client";
import { unwrap } from "@/lib/api/server";
import { formatter } from "@/lib/format";
import { hasSession } from "@/lib/session";
import { pick } from "@/lib/time";
import type { TemplateSummary } from "@/lib/types";
import { StartForm } from "./start-form";

type Props = { params: Promise<{ locale: string; templateId: string }> };

interface JobImport {
  id: string;
  language: string;
  duration_min: number;
  notice: string | null;
  competencies: { id: string; name_fa: string; name_en: string }[];
  questions: { id: string; text_fa: string; text_en: string; type: string; competency: string }[];
}

export default async function TemplatePage({ params }: Props) {
  const { locale, templateId } = await params;
  setRequestLocale(locale);
  const t = await getTranslations("practice");
  const f = formatter(await getLocale());
  const client = await api();
  const isImport = templateId.startsWith("jimp_");
  const signedIn = await hasSession();
  const template = isImport ? null : unwrap(await client.GET<TemplateSummary>(`/v1/practice/templates/${templateId}`));
  const job = isImport ? unwrap(await client.GET<JobImport>(`/v1/practice/job-imports/${templateId}`)) : null;
  const title = template ? pick(locale, template.title_fa, template.title_en) : t("previewTitle");
  return (
    <>
      <PageHeader
        title={title}
        description={template ? pick(locale, template.summary_fa, template.summary_en) : t("jobAdBody")}
        renderLink={crumbLink}
        breadcrumbs={[{ label: t("title"), href: "/practice" }, { label: title }]}
      />
      <div className="grid gap-6 lg:grid-cols-[1fr_22rem]">
        <div className="flex flex-col gap-4">
          {job?.notice === "rules" ? <Alert tone="warning">{t("builtByRules")}</Alert> : null}
          <Card>
            <CardHeader>
              <CardTitle>{t("competencies")}</CardTitle>
            </CardHeader>
            <CardContent className="flex flex-wrap gap-2">
              {(template?.competencies ?? job?.competencies ?? []).map((c) => (
                <Badge key={c.id} tone="info">
                  {pick(locale, c.name_fa, c.name_en)}
                </Badge>
              ))}
            </CardContent>
          </Card>
          {job ? (
            <Card>
              <CardHeader>
                <CardTitle>{t("previewTitle")}</CardTitle>
              </CardHeader>
              <CardContent>
                <ol className="flex flex-col gap-3">
                  {job.questions.map((q) => (
                    <li
                      key={q.id}
                      className="flex items-start justify-between gap-3 rounded-lg border border-border p-3"
                    >
                      <div>
                        <p className="font-medium">{pick(locale, q.text_fa, q.text_en)}</p>
                        <p className="mt-1 text-xs text-muted">{q.competency}</p>
                      </div>
                      <label className="flex shrink-0 items-center gap-2 text-sm">
                        <input type="checkbox" name="removed" value={q.id} form="start" />
                        {t("removeQuestion")}
                      </label>
                    </li>
                  ))}
                </ol>
              </CardContent>
            </Card>
          ) : (
            <p className="text-sm text-muted">
              {t("questionsCount")}: {f.digits(template?.questions ?? 0)}
            </p>
          )}
        </div>
        <Card>
          <CardHeader>
            <CardTitle>{t("startSession")}</CardTitle>
          </CardHeader>
          <CardContent>
            {signedIn ? (
              <StartForm
                templateId={job ? undefined : templateId}
                jobImportId={job?.id}
                language={job?.language}
                duration={job?.duration_min ?? template?.default_duration_min ?? 15}
              />
            ) : (
              <SignInHere className="underline" returnTo={`${locale === "en" ? "/en" : ""}/practice/${templateId}`}>
                {t("signIn")}
              </SignInHere>
            )}
          </CardContent>
        </Card>
      </div>
    </>
  );
}
