import { ProductFigure } from "@/components/product-figure";
import { Badge } from "@resana/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@resana/ui/card";
import { Field } from "@resana/ui/field";
import { Input, Textarea } from "@resana/ui/input";
import { PageHeader } from "@resana/ui/page-header";
import { NativeSelect } from "@resana/ui/select";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { ActionButton, ActionForm, SubmitButton } from "@/components/action-form";
import { Empty } from "@/components/empty";
import { Pager, param } from "@/components/pager";
import { api } from "@/lib/api/client";
import { historyPage } from "@/lib/history";
import type { Page } from "@/lib/types";
import { addBankItem, deleteBankItem } from "../kits/actions";

type Props = { params: Promise<{ locale: string }>; searchParams: Promise<{ cursor?: string | string[] }> };

interface Item {
  id: string;
  competency_name: string;
  text_fa: string;
  text_en: string;
  type: string;
  probes: { text_fa: string; text_en?: string }[];
  lint_status: "clear" | "warning" | "blocked";
  lint_findings: { category: string; severity: string; suggestion_fa: string; suggestion_en: string }[];
}

export default async function BankPage({ params, searchParams }: Props) {
  const { locale } = await params;
  setRequestLocale(locale);
  const t = await getTranslations("kits");
  const cursor = param(await searchParams, "cursor");
  const { items, next_cursor } = historyPage(
    await (await api()).GET<Page<Item>>("/v1/question-bank", { params: { query: { cursor } } }),
    cursor,
  );
  return (
    <>
      <div className="workspace-intro section-intro">
        <PageHeader title={t("bank")} description={t("bankDescription")} />
        <ProductFigure panel links={["/org/kits", "/org/interviews"]} />
      </div>
      <div className="grid gap-6 lg:grid-cols-[1fr_24rem]">
        <div>
          {items.length === 0 ? (
            <Empty title={t("bankEmpty")} />
          ) : (
            <ul className="flex flex-col gap-3">
              {items.map((q) => (
                <li key={q.id}>
                  <Card>
                    <CardContent className="flex flex-col gap-2 pt-6">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <Badge tone="info">{q.competency_name}</Badge>
                        <Badge
                          tone={
                            q.lint_status === "blocked" ? "danger" : q.lint_status === "warning" ? "warning" : "product"
                          }
                        >
                          {t(`lintStatus.${q.lint_status}`)}
                        </Badge>
                      </div>
                      <p className="font-medium">{locale === "en" ? q.text_en || q.text_fa : q.text_fa}</p>
                      {q.probes.length > 0 && (
                        <ol className="list-decimal ps-5 text-sm">
                          {q.probes.map((probe, index) => (
                            <li key={index} dir="auto">
                              {locale === "en" ? probe.text_en || probe.text_fa : probe.text_fa}
                            </li>
                          ))}
                        </ol>
                      )}
                      {q.lint_findings.map((x, index) => (
                        <p key={`${x.category}-${index}`} className="text-xs text-danger-fg">
                          {t(`category.${x.category}`)}: {locale === "fa" ? x.suggestion_fa : x.suggestion_en}
                        </p>
                      ))}
                      <div>
                        <ActionButton variant="ghost" size="sm" action={deleteBankItem} fields={{ item_id: q.id }}>
                          {t("remove")}
                        </ActionButton>
                      </div>
                    </CardContent>
                  </Card>
                </li>
              ))}
            </ul>
          )}
          <Pager path="/org/question-bank" params={{ cursor }} next={next_cursor} />
        </div>
        <Card>
          <CardHeader>
            <CardTitle>{t("addToBank")}</CardTitle>
          </CardHeader>
          <CardContent>
            <ActionForm action={addBankItem} reset className="flex flex-col gap-4">
              <Field label={t("competency")} required>
                <Input name="competency_name" required minLength={2} maxLength={120} />
              </Field>
              <Field label={t("textFa")} required>
                <Textarea name="text_fa" rows={3} required minLength={3} maxLength={800} />
              </Field>
              <Field label={t("textEn")} optional>
                <Textarea name="text_en" rows={3} maxLength={800} />
              </Field>
              <Field label={t("type")}>
                <NativeSelect name="type" defaultValue="behavioral">
                  <option value="behavioral">{t("behavioral")}</option>
                  <option value="technical">{t("technical")}</option>
                  <option value="situational">{t("situational")}</option>
                </NativeSelect>
              </Field>
              <Field label={t("probes")} hint={t("probesBankHint")} optional>
                <Textarea name="probes" rows={3} />
              </Field>
              <SubmitButton>{t("addToBank")}</SubmitButton>
            </ActionForm>
          </CardContent>
        </Card>
      </div>
    </>
  );
}
