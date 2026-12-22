import { ProductFigure } from "@/components/product-figure";
import { Badge } from "@resana/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@resana/ui/card";
import { Empty } from "@/components/empty";
import { Pager, param } from "@/components/pager";
import { PageHeader } from "@resana/ui/page-header";
import { getLocale, getNow, getTranslations, setRequestLocale } from "next-intl/server";
import { ActionButton } from "@/components/action-form";
import { Status } from "@/components/status";
import { api } from "@/lib/api/client";
import { canRequestReview, historyPage } from "@/lib/history";
import { formatter } from "@/lib/format";
import { pick } from "@/lib/time";
import type { Page } from "@/lib/types";
import { requestDeletion, requestReview } from "../actions";

type Props = { params: Promise<{ locale: string }>; searchParams: Promise<{ cursor?: string | string[] }> };

interface Mine {
  invitation_id: string;
  session_id: string | null;
  company: string;
  title: string;
  status: string;
  ended_at: string | null;
  competencies: { name_fa: string; name_en: string }[];
}

export default async function MyInterviews({ params, searchParams }: Props) {
  const { locale } = await params;
  setRequestLocale(locale);
  const t = await getTranslations("me");
  const f = formatter(await getLocale());
  const cursor = param(await searchParams, "cursor");
  const data = historyPage(
    await (await api()).GET<Page<Mine>>("/v1/me/interviews", { params: { query: { cursor } } }),
    cursor,
  );
  const now = (await getNow()).getTime();
  return (
    <>
      <div className="workspace-intro section-intro">
        <PageHeader title={t("title")} description={t("description")} />
        <ProductFigure panel links={["/practice/plan", "/practice"]} />
      </div>
      {data.items.length === 0 ? (
        <Empty title={t(cursor ? "emptyPage" : "empty")} />
      ) : (
        <ul className="flex flex-col gap-4">
          {data.items.map((m) => (
            <li key={m.invitation_id}>
              <Card>
                <CardHeader>
                  <CardTitle className="flex flex-wrap items-center justify-between gap-3">
                    <span>
                      {m.company ? `${m.company} · ` : ""}
                      {m.title}
                    </span>
                    <Status value={m.status} />
                  </CardTitle>
                </CardHeader>
                <CardContent className="flex flex-col gap-3">
                  <p className="text-sm font-medium">{t("measured")}</p>
                  <div className="flex flex-wrap gap-2">
                    {m.competencies.map((c) => (
                      <Badge key={c.name_fa} tone="info">
                        {pick(locale, c.name_fa, c.name_en)}
                      </Badge>
                    ))}
                  </div>
                  <p className="text-sm text-muted">{t("decision")}</p>
                  {m.session_id ? (
                    <div className="flex flex-wrap gap-2">
                      {canRequestReview(m.ended_at, now) ? (
                        <ActionButton
                          variant="outline"
                          size="sm"
                          action={requestReview}
                          fields={{ session_id: m.session_id }}
                          success={t("requested")}
                        >
                          {t("requestReview")}
                        </ActionButton>
                      ) : m.ended_at ? (
                        <p className="text-sm text-muted">{t("reviewClosed")}</p>
                      ) : null}
                      <ActionButton
                        variant="ghost"
                        size="sm"
                        action={requestDeletion}
                        fields={{ session_id: m.session_id }}
                        success={t("requested")}
                        confirm={{
                          title: t("requestDelete"),
                          description: t("deleteBody"),
                          label: t("requestDelete"),
                          tone: "danger",
                        }}
                      >
                        {t("requestDelete")}
                      </ActionButton>
                    </div>
                  ) : null}
                  {m.ended_at ? <p className="tabular text-xs text-muted">{f.dateTime(m.ended_at)}</p> : null}
                </CardContent>
              </Card>
            </li>
          ))}
        </ul>
      )}
      <Pager path="/me/interviews" params={{ cursor }} next={data.next_cursor} />
    </>
  );
}
