import { Mic } from "lucide-react";
import { Button } from "@resana/ui/button";
import { Card, CardContent } from "@resana/ui/card";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { connection } from "next/server";
import { Suspense } from "react";
import { Preparation } from "@/components/preparation";
import { panelUrl } from "@/lib/panel-url";

async function PanelLink({ locale }: { locale: string }) {
  await connection();
  const panel = panelUrl(locale);
  const t = await getTranslations({ locale, namespace: "home" });
  if (!panel) return <p className="text-sm text-muted">{t("panelUnavailable")}</p>;
  return (
    <Button asChild variant="outline" className="self-start">
      <a href={panel} rel="noreferrer" referrerPolicy="no-referrer">
        <Mic aria-hidden /> {t("practiceCta")}
      </a>
    </Button>
  );
}

export default async function Home({ params }: { params: Promise<{ locale: string }> }) {
  const { locale } = await params;
  setRequestLocale(locale);
  const t = await getTranslations("home");
  return (
    <div className="mx-auto flex max-w-2xl flex-col gap-6 pt-6">
      <div>
        <h1 className="text-2xl font-bold">{t("title")}</h1>
        <p className="mt-2 text-muted">{t("body")}</p>
      </div>
      <Preparation />
      <Card>
        <CardContent className="flex flex-col gap-3 p-5">
          <h2 className="text-base font-bold">{t("practiceTitle")}</h2>
          <p className="text-sm text-muted">{t("practiceBody")}</p>
          <Suspense
            fallback={
              <noscript>
                <a
                  className="inline-flex min-h-11 items-center gap-2 underline"
                  href={locale === "en" ? "/en/panel" : "/panel"}
                  rel="noreferrer"
                  referrerPolicy="no-referrer"
                >
                  <Mic aria-hidden /> {t("practiceCta")}
                </a>
              </noscript>
            }
          >
            <PanelLink locale={locale} />
          </Suspense>
        </CardContent>
      </Card>
    </div>
  );
}
