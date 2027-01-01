import { Card, CardContent, CardHeader, CardTitle } from "@resana/ui/card";
import { Field } from "@resana/ui/field";
import { Input, Textarea } from "@resana/ui/input";
import { crumbLink } from "@/components/app-link";
import { PageHeader } from "@resana/ui/page-header";
import { SectionTitle } from "@resana/ui/section-title";
import { NativeSelect } from "@resana/ui/select";
import { Table, TBody, TD, TH, THead, TR } from "@resana/ui/table";
import { getLocale, getTranslations, setRequestLocale } from "next-intl/server";
import { ActionButton, SubmitButton } from "@/components/action-form";
import { Pager } from "@/components/pager";
import { Status } from "@/components/status";
import { api } from "@/lib/api/client";
import { unwrap } from "@/lib/api/server";
import { formatter } from "@/lib/format";
import { getMe, LEVEL } from "@/lib/session";
import type { Page } from "@/lib/types";
import { extend, inviteCsv, inviteOne, remind, revoke } from "../../actions";
import { InvitationForm } from "./invitation-form";

type Props = { params: Promise<{ locale: string; id: string }>; searchParams: Promise<{ cursor?: string }> };

interface Invitation {
  id: string;
  status: string;
  channel: string;
  candidate_name: string;
  external_ref: string | null;
  expires_at: string;
  reminders_sent: number;
}

const CHANNELS = ["link", "sms", "email", "telegram", "bale"] as const;

export default async function InvitePage({ params, searchParams }: Props) {
  const { locale, id } = await params;
  setRequestLocale(locale);
  const sp = await searchParams;
  const t = await getTranslations("interviews");
  const f = formatter(await getLocale());
  const client = await api();
  const round = unwrap(await client.GET<{ title: string; status: string }>(`/v1/interviews/${id}`));
  const me = await getMe();
  const writable = (me?.level ?? 0) >= LEVEL.recruiter && me?.scopes.includes("sohbat.interviews:write");
  const canInvite = writable && round.status === "open";
  const list = unwrap(
    await client.GET<Page<Invitation>>(`/v1/interviews/${id}/invitations`, {
      params: { query: { cursor: sp.cursor } },
    }),
  );
  return (
    <>
      <PageHeader
        title={t("invite")}
        renderLink={crumbLink}
        breadcrumbs={[
          { label: t("title"), href: "/org/interviews" },
          { label: round.title, href: `/org/interviews/${id}` },
          { label: t("invite") },
        ]}
        description={t("inviteDescription")}
      />
      {canInvite ? (
        <div key={`${me?.user_id}:${me?.org_id}:${id}`} className="grid gap-6 lg:grid-cols-2">
          <Card>
            <CardHeader>
              <CardTitle>{t("inviteOne")}</CardTitle>
            </CardHeader>
            <CardContent>
              <InvitationForm action={inviteOne}>
                <input type="hidden" name="interview_id" value={id} />
                <Field label={t("candidate")} required>
                  <Input name="name" required />
                </Field>
                <div className="grid grid-cols-2 gap-3">
                  <Field label={t("phone")} optional>
                    <Input name="phone" ltr inputMode="tel" />
                  </Field>
                  <Field label={t("email")} optional>
                    <Input name="email" type="email" ltr />
                  </Field>
                </div>
                <Field label={t("externalRef")} hint={t("externalRefHint")} optional>
                  <Input name="external_ref" ltr />
                </Field>
                <Field label={t("channel")}>
                  <NativeSelect name="channel" defaultValue="link">
                    {CHANNELS.map((c) => (
                      <option key={c} value={c}>
                        {t(`channels.${c}`)}
                      </option>
                    ))}
                  </NativeSelect>
                </Field>
                <p className="text-xs text-muted">{t("aiNoticeInInvite")}</p>
                <SubmitButton>{t("send")}</SubmitButton>
              </InvitationForm>
            </CardContent>
          </Card>
          <Card>
            <CardHeader>
              <CardTitle>{t("inviteCsv")}</CardTitle>
            </CardHeader>
            <CardContent>
              <InvitationForm action={inviteCsv} bulk>
                <input type="hidden" name="interview_id" value={id} />
                <Field label="CSV" hint={t("csvHint")} required>
                  <Textarea
                    name="csv"
                    rows={7}
                    required
                    dir="ltr"
                    placeholder={"name,phone,email,external_ref\nJordan,,jordan@example.test,app_1"}
                  />
                </Field>
                <Field label={t("channel")}>
                  <NativeSelect name="channel" defaultValue="link">
                    {CHANNELS.map((c) => (
                      <option key={c} value={c}>
                        {t(`channels.${c}`)}
                      </option>
                    ))}
                  </NativeSelect>
                </Field>
                <SubmitButton>{t("send")}</SubmitButton>
              </InvitationForm>
            </CardContent>
          </Card>
        </div>
      ) : (
        <p className="text-muted">{t(round.status === "open" ? "readOnly" : "roundClosed")}</p>
      )}
      <section className="mt-8" aria-labelledby="inv">
        <SectionTitle id="inv" className="mb-3 text-lg font-bold">
          {t("invitations")}
        </SectionTitle>
        <Table aria-label={t("invitations")}>
          <THead>
            <TR>
              <TH>{t("candidate")}</TH>
              <TH>{t("status")}</TH>
              <TH>{t("channel")}</TH>
              <TH>{t("expires")}</TH>
              <TH>{t("actions")}</TH>
            </TR>
          </THead>
          <TBody>
            {list.items.map((inv) => (
              <TR key={inv.id}>
                <TD mobileLabel={t("candidate")}>
                  {inv.candidate_name}
                  {inv.external_ref ? (
                    <span dir="ltr" className="num-latin ms-2 text-xs text-muted">
                      {inv.external_ref}
                    </span>
                  ) : null}
                </TD>
                <TD mobileLabel={t("status")}>
                  <Status value={inv.status} />
                </TD>
                <TD mobileLabel={t("channel")}>{t(`channels.${inv.channel as "link"}`)}</TD>
                <TD mobileLabel={t("expires")} className="tabular">
                  {f.dateTime(inv.expires_at)}
                </TD>
                <TD mobileLabel={t("actions")} className="flex flex-wrap gap-1">
                  {canInvite &&
                  inv.channel !== "link" &&
                  inv.reminders_sent < 2 &&
                  ["sent", "opened", "interrupted"].includes(inv.status) ? (
                    <ActionButton size="sm" variant="ghost" action={remind} fields={{ invitation_id: inv.id }}>
                      {t("remind")}
                    </ActionButton>
                  ) : null}
                  {canInvite && !["completed", "revoked", "withdrawn"].includes(inv.status) ? (
                    <ActionButton
                      size="sm"
                      variant="ghost"
                      action={extend}
                      fields={{ invitation_id: inv.id, days: "2" }}
                    >
                      {t("extend")}
                    </ActionButton>
                  ) : null}
                  {canInvite &&
                  !["in_progress", "completed", "revoked", "expired", "withdrawn"].includes(inv.status) ? (
                    <ActionButton
                      size="sm"
                      variant="ghost"
                      action={revoke}
                      fields={{ invitation_id: inv.id }}
                      confirm={{ title: t("revoke"), label: t("revoke"), tone: "danger" }}
                    >
                      {t("revoke")}
                    </ActionButton>
                  ) : null}
                </TD>
              </TR>
            ))}
          </TBody>
        </Table>
        <Pager path={`/org/interviews/${id}/invite`} params={sp} next={list.next_cursor} />
      </section>
    </>
  );
}
