import { Alert } from "@resana/ui/alert";
import { Card, CardContent, CardHeader, CardTitle } from "@resana/ui/card";
import { PageHeader } from "@resana/ui/page-header";
import { SectionTitle } from "@resana/ui/section-title";
import { getLocale, getTranslations, setRequestLocale } from "next-intl/server";
import { ActionButton } from "@/components/action-form";
import { Empty } from "@/components/empty";
import { AppLink } from "@/components/app-link";
import { Status } from "@/components/status";
import { api } from "@/lib/api/client";
import { unwrap } from "@/lib/api/server";
import { formatter } from "@/lib/format";
import type { Page } from "@/lib/types";
import { resolveRequest } from "./actions";

type Props = { params: Promise<{ locale: string }> };

interface Alt {
  id: string;
  interview_id: string;
  status: string;
  created_at: string;
  preferred_contact: string;
  note: string;
  candidate_name: string;
  external_ref: string | null;
}
interface Hrr {
  id: string;
  session_id: string;
  status: string;
  due_at: string | null;
}

export default async function RequestsPage({ params }: Props) {
  const { locale } = await params;
  setRequestLocale(locale);
  const t = await getTranslations("requests");
  const f = formatter(await getLocale());
  const client = await api();
  const alts = unwrap(await client.GET<Page<Alt>>("/v1/alternative-requests")).items;
  const reviews = unwrap(await client.GET<Page<Hrr>>("/v1/human-review-requests")).items;
  return (
    <>
      <PageHeader title={t("title")} description={t("description")} />
      <section aria-labelledby="alt" className="mb-8">
        <SectionTitle id="alt" className="mb-3 text-lg font-bold">
          {t("alternative")}
        </SectionTitle>
        <Alert tone="info" className="mb-3">
          {t("pausedNote")}
        </Alert>
        {alts.length === 0 ? (
          <Empty title={t("noAlternative")} />
        ) : (
          <ul className="flex flex-col gap-3">
            {alts.map((a) => (
              <li key={a.id}>
                <Card>
                  <CardHeader>
                    <CardTitle className="flex items-center justify-between gap-3">
                      <span>{a.candidate_name}</span>
                      <Status value={a.status} />
                    </CardTitle>
                  </CardHeader>
                  <CardContent className="flex flex-col gap-2 text-sm">
                    <span className="tabular text-xs text-muted">{f.dateTime(a.created_at)}</span>
                    {a.preferred_contact ? (
                      <span dir="ltr" className="num-latin">
                        {a.preferred_contact}
                      </span>
                    ) : null}
                    {a.note ? <p>{a.note}</p> : null}
                    {a.status === "open" ? (
                      <div className="flex flex-wrap gap-2">
                        <ActionButton
                          size="sm"
                          variant="outline"
                          action={resolveRequest}
                          fields={{ request_id: a.id, resolution: "closed" }}
                        >
                          {t("humanOffered")}
                        </ActionButton>
                        <ActionButton
                          size="sm"
                          variant="ghost"
                          action={resolveRequest}
                          fields={{ request_id: a.id, resolution: "ai_path_kept" }}
                        >
                          {t("keepAi")}
                        </ActionButton>
                      </div>
                    ) : null}
                  </CardContent>
                </Card>
              </li>
            ))}
          </ul>
        )}
      </section>
      <section aria-labelledby="hrr">
        <SectionTitle id="hrr" className="mb-3 text-lg font-bold">
          {t("humanReview")}
        </SectionTitle>
        {reviews.length === 0 ? (
          <Empty title={t("noReviews")} />
        ) : (
          <ul className="flex flex-col gap-2">
            {reviews.map((r) => (
              <li
                key={r.id}
                className="flex items-center justify-between gap-3 rounded-lg border border-border p-3 text-sm"
              >
                <AppLink className="underline" href={`/org/sessions/${r.session_id}`}>
                  {r.session_id}
                </AppLink>
                <span className="flex items-center gap-3">
                  <span className="tabular text-xs text-muted">
                    {t("due")}: {f.date(r.due_at)}
                  </span>
                  <Status value={r.status === "done" ? "ready" : "pending"} />
                </span>
              </li>
            ))}
          </ul>
        )}
      </section>
    </>
  );
}
