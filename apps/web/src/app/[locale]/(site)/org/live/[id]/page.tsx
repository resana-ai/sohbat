import { Alert } from "@resana/ui/alert";
import { Badge } from "@resana/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@resana/ui/card";
import { CopyButton } from "@resana/ui/copy-button";
import { crumbLink } from "@/components/app-link";
import { PageHeader } from "@resana/ui/page-header";
import { SectionTitle } from "@resana/ui/section-title";
import { getLocale, getTranslations, setRequestLocale } from "next-intl/server";
import { ActionButton } from "@/components/action-form";
import { Status } from "@/components/status";
import { api } from "@/lib/api/client";
import { unwrap } from "@/lib/api/server";
import { formatter } from "@/lib/format";
import { interviewerConsent, sendConsentLinks, startLive, stopLive } from "../actions";
import { LiveConsole } from "./live-console";
import { type Scorecard, ScorecardEditor } from "./scorecard-editor";

type Props = { params: Promise<{ locale: string; id: string }> };

interface Live {
  kit?: { title: string; version: number; retired: boolean };
  id: string;
  title: string;
  status: string;
  source: string;
  room_url: string;
  language: string;
  candidate_name: string;
  scheduled_at: string | null;
  external_ref: string | null;
  needs_time: boolean;
  consents: { id: string; role: string; status: string }[];
}

export default async function LiveDetail({ params }: Props) {
  const { locale, id } = await params;
  setRequestLocale(locale);
  const t = await getTranslations("live");
  const labels = await getTranslations("kitSelection");
  const f = formatter(await getLocale());
  const client = await api();
  const live = unwrap(await client.GET<Live>(`/v1/live-sessions/${id}`));
  const card = unwrap(await client.GET<Scorecard>(`/v1/live-sessions/${id}/scorecard`));
  const declined = live.consents.some((c) => c.status === "declined");
  const consented = live.consents.length > 0 && live.consents.every((c) => c.status === "granted");
  return (
    <>
      <PageHeader
        title={live.title || t("title")}
        renderLink={crumbLink}
        breadcrumbs={[{ label: t("title"), href: "/org/live" }, { label: live.title || id }]}
        meta={
          <>
            <Status value={live.status} />
            {live.kit && (
              <Badge>
                {live.kit.title} · {labels("version")} {f.digits(live.kit.version)}
                {live.kit.retired ? " · " + labels("retired") : ""}
              </Badge>
            )}
            <Badge>{t(`sources.${live.source as "room"}`)}</Badge>
            {live.scheduled_at ? (
              <span className="tabular text-xs text-muted">{f.dateTime(live.scheduled_at)}</span>
            ) : null}
            {live.external_ref ? (
              <span dir="ltr" className="num-latin text-xs text-muted">
                {live.external_ref}
              </span>
            ) : null}
          </>
        }
        actions={
          live.status === "live" ? (
            <ActionButton
              action={stopLive}
              fields={{ live_id: id }}
              confirm={{ title: t("stop"), description: t("stopBody"), label: t("stop") }}
            >
              {t("stop")}
            </ActionButton>
          ) : live.status === "scheduled" && !declined ? (
            <ActionButton action={startLive} fields={{ live_id: id }} disabled={!consented} success={t("started")}>
              {t("start")}
            </ActionButton>
          ) : null
        }
      />
      {live.needs_time ? (
        <Alert tone="info" className="mb-4">
          {t("needsTime")}
        </Alert>
      ) : null}
      <div className="grid gap-6 xl:grid-cols-[22rem_1fr]">
        <div className="flex flex-col gap-4">
          <Card>
            <CardHeader>
              <CardTitle>{t("consent")}</CardTitle>
            </CardHeader>
            <CardContent className="flex flex-col gap-3">
              <p className="text-sm text-muted">{t("consentHelp")}</p>
              <ul className="flex flex-col gap-2">
                {live.consents.map((c) => (
                  <li key={c.id} className="flex items-center justify-between text-sm">
                    <span>{t(`roles.${c.role as "candidate"}`)}</span>
                    {c.status === "granted" || c.status === "declined" ? (
                      <Badge tone={c.status === "granted" ? "success" : "neutral"}>
                        {t(c.status === "granted" ? "permissionGranted" : "permissionDeclined")}
                      </Badge>
                    ) : (
                      <Status value="pending" />
                    )}
                  </li>
                ))}
              </ul>
              {!declined && !consented && live.status === "scheduled" ? (
                <div className="flex flex-wrap gap-2">
                  <ActionButton size="sm" variant="outline" action={interviewerConsent} fields={{ live_id: id }}>
                    {t("iConsent")}
                  </ActionButton>
                  {live.source === "in_person" ? (
                    <ActionButton
                      size="sm"
                      variant="outline"
                      action={sendConsentLinks}
                      fields={{ live_id: id }}
                      success={t("linkSent")}
                    >
                      {t("sendLink")}
                    </ActionButton>
                  ) : null}
                </div>
              ) : null}
              {live.source !== "in_person" ? (
                <div className="flex items-center gap-2">
                  <code dir="ltr" className="num-latin truncate rounded bg-surface-2 px-2 py-1 text-xs">
                    {live.room_url}
                  </code>
                  <CopyButton text={live.room_url} />
                </div>
              ) : null}
            </CardContent>
          </Card>
          {consented ? <Alert tone="info">{t("assistNotice")}</Alert> : null}
        </div>
        <LiveConsole key={id} liveId={id} status={live.status} consented={consented} language={live.language} />
      </div>
      {card.status !== "pending" || live.status === "ended" ? (
        <section className="mt-8" aria-labelledby="sc">
          <SectionTitle id="sc" className="mb-3 text-lg font-bold">
            {t("scorecard")}
          </SectionTitle>
          <ScorecardEditor liveId={id} card={card} locale={locale} />
        </section>
      ) : null}
    </>
  );
}
