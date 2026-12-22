import { Refine } from "@/components/refine";
import { ProductFigure } from "@/components/product-figure";
import { CopilotReview } from "@/components/copilot-review";
import { copilotContext } from "@/lib/copilot";
import { Button } from "@resana/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@resana/ui/card";
import { Field } from "@resana/ui/field";
import { Input, Textarea } from "@resana/ui/input";
import { PageHeader } from "@resana/ui/page-header";
import { filtered, listQuery, ListFilters } from "@/components/list-filters-server";
import { Table, TBody, TD, TH, THead, TR } from "@resana/ui/table";
import { getLocale, getTranslations, setRequestLocale } from "next-intl/server";
import { ActionForm, SubmitButton } from "@/components/action-form";
import { AppLink } from "@/components/app-link";
import { Empty } from "@/components/empty";
import { Pager } from "@/components/pager";
import { Status } from "@/components/status";
import { api } from "@/lib/api/client";
import { unwrap } from "@/lib/api/server";
import { formatter } from "@/lib/format";
import { KitSelector } from "@/components/kit-selector";
import { publishedKits } from "@/lib/published-kits";
import { getMe, LEVEL } from "@/lib/session";
import type { Page } from "@/lib/types";
import { createInterview } from "./actions";

type Props = { params: Promise<{ locale: string }>; searchParams: Promise<Record<string, string | undefined>> };

interface Round {
  id: string;
  title: string;
  language: string;
  duration_min: number;
  status: string;
  created_at: string;
}

export default async function InterviewsPage({ params, searchParams }: Props) {
  const { locale } = await params;
  setRequestLocale(locale);
  const sp = await searchParams;
  const t = await getTranslations("interviews");
  const fa = locale !== "en";
  const status = await getTranslations("status");
  const f = formatter(await getLocale());
  const client = await api();
  const me = await getMe();
  const canCreate = (me?.level ?? 0) >= LEVEL.recruiter;
  const rounds = unwrap(
    await client.GET<Page<Round> & { total: number }>("/v1/interviews", { params: { query: listQuery(sp) } }),
  );
  const kits = canCreate ? await publishedKits(client) : null;
  return (
    <>
      <div className="workspace-intro section-intro">
        <PageHeader title={t("title")} description={t("description")} />
        <ProductFigure panel links={["/org/kits", "/org/live"]} />
      </div>
      <CopilotReview
        locale={locale}
        context={me && me.level >= LEVEL.interviewer ? copilotContext(me.org_id, me.orgs) : null}
      />
      <div className={canCreate ? "grid gap-6 lg:grid-cols-[1fr_26rem]" : ""}>
        <div className="min-w-0">
          {rounds.items.length === 0 && !filtered(sp) ? (
            <Empty title={t("empty")} />
          ) : (
            <ListFilters
              fa={fa}
              title={fa ? "جست‌وجوی مصاحبه‌ها" : "Find interview rounds"}
              search={fa ? "عنوان مصاحبه" : "Interview title"}
              selects={[
                {
                  name: "status",
                  label: t("status"),
                  options: (["open", "closed"] as const).map((value) => ({ value, label: status(value) })),
                },
                {
                  name: "language",
                  label: fa ? "زبان" : "Language",
                  options: [
                    { value: "fa", label: fa ? "فارسی" : "Persian" },
                    { value: "en", label: fa ? "انگلیسی" : "English" },
                  ],
                },
              ]}
              maximum={{ name: "max_minutes", label: fa ? "حداکثر دقیقه" : "Max minutes" }}
              sorts={[
                { value: "-created", label: fa ? "تازه‌ترها" : "Newest first" },
                { value: "created", label: fa ? "قدیمی‌ترها" : "Oldest first" },
                { value: "title", label: fa ? "عنوان" : "Title" },
                { value: "duration", label: fa ? "کوتاه‌ترها" : "Shortest first" },
                { value: "-duration", label: fa ? "طولانی‌ترها" : "Longest first" },
              ]}
              total={rounds.total}
            >
              <Table aria-label={t("title")}>
                <THead>
                  <TR>
                    <TH>{t("name")}</TH>
                    <TH>{t("status")}</TH>
                    <TH>{t("duration")}</TH>
                    <TH>{t("created")}</TH>
                  </TR>
                </THead>
                <TBody>
                  {rounds.items.map((r) => (
                    <TR key={r.id}>
                      <TD mobileLabel={t("name")}>
                        <Button asChild variant="link">
                          <AppLink href={`/org/interviews/${r.id}`}>{r.title}</AppLink>
                        </Button>
                      </TD>
                      <TD mobileLabel={t("status")}>
                        <Status value={r.status} />
                      </TD>
                      <TD mobileLabel={t("duration")} className="tabular">
                        {f.digits(r.duration_min)}
                      </TD>
                      <TD mobileLabel={t("created")} className="tabular">
                        {f.date(r.created_at)}
                      </TD>
                    </TR>
                  ))}
                </TBody>
              </Table>
              <Pager path="/org/interviews" params={sp} next={rounds.next_cursor} />
            </ListFilters>
          )}
        </div>
        {canCreate ? (
          <Card>
            <CardHeader>
              <CardTitle>{t("new")}</CardTitle>
            </CardHeader>
            <CardContent>
              {!kits ? (
                <p className="text-sm text-muted">{t("needKit")}</p>
              ) : (
                <ActionForm action={createInterview} className="flex flex-col gap-4">
                  <KitSelector initial={kits} />
                  <Field label={t("name")} optional>
                    <Input name="title" maxLength={200} />
                  </Field>
                  <Field label={t("company")} optional>
                    <Input name="company_name" maxLength={200} />
                  </Field>
                  <Field label={t("deadline")}>
                    <Input name="deadline_days" type="number" min={1} max={14} defaultValue={5} ltr />
                  </Field>
                  <Field label={t("altContact")} hint={t("altContactHint")} required>
                    <Input name="alt_path_contact" required maxLength={200} ltr />
                  </Field>
                  <Field label={t("about")} hint={t("aboutHint")} optional>
                    <Textarea name="about_text" rows={3} maxLength={2000} />
                  </Field>
                  <Refine
                    target="about_text"
                    surface="interview-about"
                    field="Introduction of a company to a candidate"
                  />
                  <Field label={t("notice")} hint={t("noticeHint")} optional>
                    <Textarea name="notice_text" rows={2} maxLength={1500} />
                  </Field>
                  <label className="flex items-center gap-2 text-sm">
                    <input type="checkbox" name="public_link" defaultChecked /> {t("publicLink")}
                  </label>
                  <fieldset className="flex flex-wrap gap-3">
                    <legend className="mb-1 text-sm font-medium">{t("modes")}</legend>
                    {(["voice", "audio_low", "text", "async"] as const).map((m) => (
                      <label key={m} className="flex items-center gap-1.5 text-sm">
                        <input type="checkbox" name="allowed_modes" value={m} defaultChecked disabled={m === "text"} />{" "}
                        {t(`mode.${m}`)}
                      </label>
                    ))}
                    <input type="hidden" name="allowed_modes" value="text" />
                  </fieldset>
                  <SubmitButton>{t("new")}</SubmitButton>
                </ActionForm>
              )}
            </CardContent>
          </Card>
        ) : null}
      </div>
    </>
  );
}
