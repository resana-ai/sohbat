import { ProductFigure } from "@/components/product-figure";
import { Button } from "@resana/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@resana/ui/card";
import { Field } from "@resana/ui/field";
import { Input } from "@resana/ui/input";
import { PageHeader } from "@resana/ui/page-header";
import { NativeSelect } from "@resana/ui/select";
import { Table, TBody, TD, TH, THead, TR } from "@resana/ui/table";
import { getLocale, getTranslations, setRequestLocale } from "next-intl/server";
import { ActionForm, SubmitButton } from "@/components/action-form";
import { DateTimeField } from "@/components/date-time-field";
import { AppLink } from "@/components/app-link";
import { Empty } from "@/components/empty";
import { Pager } from "@/components/pager";
import { Status } from "@/components/status";
import { api } from "@/lib/api/client";
import { unwrap } from "@/lib/api/server";
import { formatter } from "@/lib/format";
import { KitSelector } from "@/components/kit-selector";
import { publishedKits } from "@/lib/published-kits";
import type { Page } from "@/lib/types";
import { createLive } from "./actions";

type Props = { params: Promise<{ locale: string }>; searchParams: Promise<{ cursor?: string }> };

interface Live {
  id: string;
  title: string;
  status: string;
  source: string;
  scheduled_at: string | null;
  candidate_name: string;
  external_ref: string | null;
}

export default async function LivePage({ params, searchParams }: Props) {
  const { locale } = await params;
  setRequestLocale(locale);
  const sp = await searchParams;
  const t = await getTranslations("live");
  const f = formatter(await getLocale());
  const client = await api();
  const lives = unwrap(await client.GET<Page<Live>>("/v1/live-sessions", { params: { query: { cursor: sp.cursor } } }));
  const kits = await publishedKits(client);
  return (
    <>
      <div className="workspace-intro section-intro">
        <PageHeader title={t("title")} description={t("description")} />
        <ProductFigure panel links={["/org/interviews", "/org/kits"]} />
      </div>
      <div className="grid gap-6 lg:grid-cols-[1fr_24rem]">
        <div>
          {lives.items.length === 0 ? (
            <Empty title={t("empty")} />
          ) : (
            <>
              <Table aria-label={t("title")}>
                <THead>
                  <TR>
                    <TH>{t("name")}</TH>
                    <TH>{t("candidate")}</TH>
                    <TH>{t("scheduled")}</TH>
                    <TH>{t("status")}</TH>
                  </TR>
                </THead>
                <TBody>
                  {lives.items.map((l) => (
                    <TR key={l.id}>
                      <TD mobileLabel={t("name")}>
                        <Button asChild variant="link">
                          <AppLink href={`/org/live/${l.id}`}>{l.title || l.id}</AppLink>
                        </Button>
                      </TD>
                      <TD mobileLabel={t("candidate")}>{l.candidate_name || "—"}</TD>
                      <TD mobileLabel={t("scheduled")} className="tabular">
                        {f.dateTime(l.scheduled_at)}
                      </TD>
                      <TD mobileLabel={t("status")}>
                        <Status value={l.status} />
                      </TD>
                    </TR>
                  ))}
                </TBody>
              </Table>
              <Pager path="/org/live" params={sp} next={lives.next_cursor} />
            </>
          )}
        </div>
        <Card>
          <CardHeader>
            <CardTitle>{t("new")}</CardTitle>
          </CardHeader>
          <CardContent>
            {!kits ? (
              <p className="text-sm text-muted">{t("needKit")}</p>
            ) : (
              <ActionForm action={createLive} className="flex flex-col gap-4">
                <KitSelector initial={kits} />
                <Field label={t("name")} optional>
                  <Input name="title" />
                </Field>
                <Field label={t("candidate")} optional>
                  <Input name="candidate_name" />
                </Field>
                <Field label={t("phone")} hint={t("phoneHint")} optional>
                  <Input name="candidate_phone" ltr inputMode="tel" />
                </Field>
                <Field label={t("source")}>
                  <NativeSelect name="source" defaultValue="room">
                    <option value="room">{t("sources.room")}</option>
                    <option value="in_person">{t("sources.in_person")}</option>
                    <option value="upload">{t("sources.upload")}</option>
                  </NativeSelect>
                </Field>
                <Field label={t("scheduled")} optional>
                  <DateTimeField name="scheduled_at" />
                </Field>
                <Field label={t("language")}>
                  <NativeSelect name="language" defaultValue={locale}>
                    <option value="fa">فارسی</option>
                    <option value="en">English</option>
                  </NativeSelect>
                </Field>
                <SubmitButton>{t("new")}</SubmitButton>
              </ActionForm>
            )}
          </CardContent>
        </Card>
      </div>
    </>
  );
}
