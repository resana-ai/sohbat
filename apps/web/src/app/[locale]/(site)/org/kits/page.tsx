import { ProductFigure } from "@/components/product-figure";
import { Button } from "@resana/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@resana/ui/card";
import { PageHeader } from "@resana/ui/page-header";
import { filtered, listQuery, ListFilters } from "@/components/list-filters-server";
import { Table, TBody, TD, TH, THead, TR } from "@resana/ui/table";
import { getLocale, getTranslations, setRequestLocale } from "next-intl/server";
import { AppLink } from "@/components/app-link";
import { Empty } from "@/components/empty";
import { Pager } from "@/components/pager";
import { Status } from "@/components/status";
import { api } from "@/lib/api/client";
import { unwrap } from "@/lib/api/server";
import { formatter } from "@/lib/format";
import type { KitView } from "@/lib/kit";
import type { Page } from "@/lib/types";
import { NewKitForm } from "./new-kit-form";

type Props = { params: Promise<{ locale: string }>; searchParams: Promise<Record<string, string | undefined>> };

export default async function KitsPage({ params, searchParams }: Props) {
  const { locale } = await params;
  setRequestLocale(locale);
  const sp = await searchParams;
  const t = await getTranslations("kits");
  const fa = locale !== "en";
  const status = await getTranslations("status");
  const f = formatter(await getLocale());
  const client = await api();
  const kits = unwrap(
    await client.GET<Page<KitView> & { total: number }>("/v1/kits", { params: { query: listQuery(sp) } }),
  );
  const templates = unwrap(
    await client.GET<Page<{ id: string; title_fa: string; title_en: string }>>("/v1/kit-templates"),
  ).items;
  return (
    <>
      <div className="workspace-intro section-intro">
        <PageHeader title={t("title")} description={t("description")} />
        <ProductFigure panel links={["/org/question-bank", "/org/interviews"]} />
      </div>
      <div className="grid gap-6 lg:grid-cols-[1fr_24rem]">
        <div className="min-w-0">
          {kits.items.length === 0 && !filtered(sp) ? (
            <Empty title={t("empty")} />
          ) : (
            <ListFilters
              fa={fa}
              title={fa ? "انتخاب بستهٔ مصاحبه" : "Find an interview kit"}
              search={fa ? "عنوان بسته یا نقش" : "Kit title or role"}
              selects={[
                {
                  name: "status",
                  label: t("status"),
                  options: (["draft", "publishing", "published", "archived"] as const).map((value) => ({
                    value,
                    label: status(value),
                  })),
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
              total={kits.total}
            >
              <Table aria-label={t("title")}>
                <THead>
                  <TR>
                    <TH>{t("name")}</TH>
                    <TH>{t("status")}</TH>
                    <TH>{t("duration")}</TH>
                    <TH>{t("updated")}</TH>
                  </TR>
                </THead>
                <TBody>
                  {kits.items.map((k) => (
                    <TR key={k.id}>
                      <TD mobileLabel={t("name")}>
                        <Button
                          asChild
                          variant="link"
                          className="max-sm:h-auto max-sm:min-h-11 max-sm:min-w-11 max-sm:px-0 max-sm:text-start"
                        >
                          <AppLink href={`/org/kits/${k.id}`}>{k.title}</AppLink>
                        </Button>
                      </TD>
                      <TD mobileLabel={t("status")}>
                        <Status value={k.status} />
                      </TD>
                      <TD mobileLabel={t("duration")} className="tabular">
                        {f.digits(k.duration_min)}
                      </TD>
                      <TD mobileLabel={t("updated")} className="tabular">
                        {f.date((k as unknown as { updated_at: string }).updated_at)}
                      </TD>
                    </TR>
                  ))}
                </TBody>
              </Table>
              <Pager path="/org/kits" params={sp} next={kits.next_cursor} />
            </ListFilters>
          )}
        </div>
        <Card>
          <CardHeader>
            <CardTitle>{t("new")}</CardTitle>
          </CardHeader>
          <CardContent>
            <NewKitForm templates={templates} />
          </CardContent>
        </Card>
      </div>
    </>
  );
}
