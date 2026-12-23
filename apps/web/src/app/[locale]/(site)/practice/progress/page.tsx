import { ProductFigure } from "@/components/product-figure";
import { Card, CardContent, CardHeader, CardTitle } from "@resana/ui/card";
import { Sparkline } from "@resana/ui/chart";
import { Empty } from "@/components/empty";
import { PageHeader } from "@resana/ui/page-header";
import { Stat } from "@resana/ui/stat";
import { getLocale, getTranslations, setRequestLocale } from "next-intl/server";
import { api } from "@/lib/api/client";
import { unwrap } from "@/lib/api/server";
import { formatter } from "@/lib/format";
import { pick } from "@/lib/time";
import type { Progress } from "@/lib/types";

type Props = { params: Promise<{ locale: string }> };

export default async function ProgressPage({ params }: Props) {
  const { locale } = await params;
  setRequestLocale(locale);
  const t = await getTranslations("progress");
  const f = formatter(await getLocale());
  const data = unwrap(await (await api()).GET<Progress>("/v1/practice/progress"));
  return (
    <>
      <div className="workspace-intro section-intro">
        <PageHeader title={t("title")} description={t("description")} />
        <ProductFigure panel links={["/practice", "/practice/plan"]} />
      </div>
      {data.competencies.length === 0 ? (
        <Empty title={t("empty")} />
      ) : (
        <div className="flex flex-col gap-6">
          <Stat label={t("sessions")} value={f.number(data.sessions)} />
          <ul className="grid gap-4 md:grid-cols-2">
            {data.competencies.map((c) => (
              <li key={c.key}>
                <Card>
                  <CardHeader>
                    <CardTitle>{pick(locale, c.name_fa, c.name_en)}</CardTitle>
                  </CardHeader>
                  <CardContent className="flex items-center justify-between gap-4">
                    <Sparkline values={c.points.map((p) => p.score)} className="h-12 w-40" />
                    <p className="tabular text-sm">
                      {t("first")}: {c.first ? f.digits(c.first) : "—"} → {t("latest")}:{" "}
                      {c.latest ? f.digits(c.latest) : "—"}
                    </p>
                  </CardContent>
                </Card>
              </li>
            ))}
          </ul>
          <p className="text-xs text-muted">{t("private")}</p>
        </div>
      )}
    </>
  );
}
