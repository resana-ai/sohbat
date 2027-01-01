import { Scale } from "lucide-react";
import { Alert } from "@resana/ui/alert";
import { Badge } from "@resana/ui/badge";
import { Button } from "@resana/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@resana/ui/card";
import { CopyButton } from "@resana/ui/copy-button";
import { PageHeader } from "@resana/ui/page-header";
import { Stat } from "@resana/ui/stat";
import { Table, TBody, TD, TH, THead, TR } from "@resana/ui/table";
import { getLocale, getTranslations, setRequestLocale } from "next-intl/server";
import { ActionButton } from "@/components/action-form";
import { AppLink, crumbLink } from "@/components/app-link";
import { Empty } from "@/components/empty";
import { Pager } from "@/components/pager";
import { Status } from "@/components/status";
import { api } from "@/lib/api/client";
import { unwrap } from "@/lib/api/server";
import { formatter } from "@/lib/format";
import { getMe, LEVEL } from "@/lib/session";
import type { Page } from "@/lib/types";
import { closeInterview, exportCsv, rotateLink } from "../actions";
import { ExportButton } from "./export-button";

type Props = {
  params: Promise<{ locale: string; id: string }>;
  searchParams: Promise<{ status?: string; cursor?: string }>;
};

interface Round {
  id: string;
  title: string;
  status: string;
  language: string;
  duration_min: number;
  deadline_days: number;
  allowed_modes: string[];
  invitations: Record<string, number>;
  public_link: { url: string | null; used: number; max_sessions: number } | null;
  kit: { hash: string; version: number; title: string; retired?: boolean } | null;
  alt_path_contact: string;
}

interface Row {
  session_id: string | null;
  invitation_id: string;
  external_ref: string | null;
  candidate_name: string;
  invitation_status: string;
  status: string;
  mode: string | null;
  completed_at: string | null;
  report_status: string | null;
  scoring_mode: string | null;
  review_decision: string | null;
}

export default async function RoundPage({ params, searchParams }: Props) {
  const { locale, id } = await params;
  setRequestLocale(locale);
  const sp = await searchParams;
  const t = await getTranslations("interviews");
  const labels = await getTranslations("kitSelection");
  const f = formatter(await getLocale());
  const client = await api();
  const me = await getMe();
  const canWrite = (me?.level ?? 0) >= LEVEL.recruiter;
  const round = unwrap(await client.GET<Round>(`/v1/interviews/${id}`));
  const rows = unwrap(
    await client.GET<Page<Row>>(`/v1/interviews/${id}/sessions`, {
      params: { query: { status: sp.status, cursor: sp.cursor, limit: 50 } },
    }),
  );
  const counts = round.invitations;
  const done = (counts.completed ?? 0) + (counts.in_progress ?? 0) * 0;
  return (
    <>
      <PageHeader
        title={round.title}
        renderLink={crumbLink}
        breadcrumbs={[{ label: t("title"), href: "/org/interviews" }, { label: round.title }]}
        meta={
          <>
            <Status value={round.status} />
            {round.kit ? (
              <Badge>
                {round.kit.title} · {t("kitVersion")} {f.digits(round.kit.version)} · {round.kit.hash.slice(0, 15)}
                {round.kit.retired ? " · " + labels("retired") : ""}
              </Badge>
            ) : null}
          </>
        }
        actions={
          <>
            {canWrite && round.status === "open" ? (
              <Button asChild>
                <AppLink href={`/org/interviews/${id}/invite`}>{t("invite")}</AppLink>
              </Button>
            ) : null}
            <ExportButton action={exportCsv} interviewId={id} label={t("exportCsv")} />
            {canWrite && round.status === "open" ? (
              <ActionButton
                variant="ghost"
                action={closeInterview}
                fields={{ interview_id: id }}
                confirm={{ title: t("close"), description: t("closeBody"), label: t("close"), tone: "danger" }}
              >
                {t("close")}
              </ActionButton>
            ) : null}
          </>
        }
      />
      <div className="mb-6 grid grid-cols-2 gap-4 md:grid-cols-4">
        <Stat label={t("invited")} value={f.number(Object.values(counts).reduce((a, b) => a + b, 0))} />
        <Stat label={t("completed")} value={f.number(done)} />
        <Stat label={t("inProgress")} value={f.number(counts.in_progress ?? 0)} />
        <Stat label={t("alt")} value={f.number(counts.paused_alt ?? 0)} />
      </div>
      {round.public_link ? (
        <Card className="mb-6">
          <CardHeader>
            <CardTitle>{t("publicLinkTitle")}</CardTitle>
          </CardHeader>
          <CardContent className="flex flex-wrap items-center gap-3">
            <code dir="ltr" className="num-latin rounded-md bg-surface-2 px-2 py-1 text-xs">
              {round.public_link.url}
            </code>
            {round.public_link.url ? <CopyButton text={round.public_link.url} /> : null}
            <span className="text-xs text-muted">
              {f.digits(round.public_link.used)}/{f.digits(round.public_link.max_sessions)}
            </span>
            {canWrite ? (
              <ActionButton
                variant="ghost"
                size="sm"
                action={rotateLink}
                fields={{ interview_id: id }}
                confirm={{ title: t("rotate"), description: t("rotateBody"), label: t("rotate") }}
              >
                {t("rotate")}
              </ActionButton>
            ) : null}
          </CardContent>
        </Card>
      ) : null}
      <Alert tone="info" className="mb-4">
        {t("noAutoReject")}
      </Alert>
      {rows.items.length === 0 ? (
        <Empty title={t("noSessions")} />
      ) : (
        <form action="/org/compare" method="get" aria-label={t("results")}>
          <input type="hidden" name="interview" value={id} />
          <div className="mb-3 flex justify-end">
            <Button type="submit" variant="outline" size="sm">
              <Scale aria-hidden /> {t("compare")}
            </Button>
          </div>
          <Table aria-label={t("results")}>
            <THead>
              <TR>
                <TH aria-label={t("compare")} />
                <TH>{t("candidate")}</TH>
                <TH>{t("status")}</TH>
                <TH>{t("mode.title")}</TH>
                <TH>{t("report")}</TH>
                <TH>{t("decision")}</TH>
              </TR>
            </THead>
            <TBody>
              {rows.items.map((r) => (
                <TR key={r.invitation_id}>
                  <TD mobileLabel={t("compare")}>
                    {r.session_id && r.report_status ? (
                      <input type="checkbox" name="ids" value={r.session_id} aria-label={r.candidate_name} />
                    ) : null}
                  </TD>
                  <TD mobileLabel={t("candidate")}>
                    {r.session_id ? (
                      <Button asChild variant="link">
                        <AppLink href={`/org/sessions/${r.session_id}`}>
                          {r.candidate_name || r.external_ref || "—"}
                        </AppLink>
                      </Button>
                    ) : (
                      r.candidate_name || "—"
                    )}
                    {r.external_ref ? (
                      <span dir="ltr" className="num-latin ms-2 text-xs text-muted">
                        {r.external_ref}
                      </span>
                    ) : null}
                  </TD>
                  <TD mobileLabel={t("status")}>
                    <Status value={r.session_id ? r.status : r.invitation_status} />
                  </TD>
                  <TD mobileLabel={t("mode.title")}>{r.mode ? t(`mode.${r.mode as "voice"}`) : "—"}</TD>
                  <TD mobileLabel={t("report")}>
                    {r.report_status ? <Status value={r.report_status} /> : "—"}
                    {r.scoring_mode === "rules" ? (
                      <Badge tone="warning" className="ms-1">
                        {t("rulesBadge")}
                      </Badge>
                    ) : null}
                  </TD>
                  <TD mobileLabel={t("decision")}>{r.review_decision ? <Status value={r.review_decision} /> : "—"}</TD>
                </TR>
              ))}
            </TBody>
          </Table>
          <Pager path={`/org/interviews/${id}`} params={sp} next={rows.next_cursor} />
        </form>
      )}
    </>
  );
}
