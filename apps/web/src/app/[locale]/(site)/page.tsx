import GuideArt from "@/components/guide-art";
import { ProductGuide } from "@/components/product-guide";
import { SignInNotice } from "@/components/sign-in-notice";
import { ProductFigure } from "@/components/product-figure";
import { Button } from "@resana/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@resana/ui/card";
import { Building2, ShieldCheck } from "lucide-react";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { AppLink } from "@/components/app-link";
import { hasSession } from "@/lib/session";

type Props = { params: Promise<{ locale: string }> };

export default async function HomePage({ params }: Props) {
  const { locale } = await params;
  setRequestLocale(locale);
  const t = await getTranslations("home");
  const signedIn = await hasSession();
  return (
    <>
      <SignInNotice fa={locale === "fa"} />
      <section className="product-hero">
        <div className="product-copy">
          <h1>{t("title")}</h1>
          <p>{t("lead")}</p>
          <div className="flex flex-wrap gap-3">
            <Button asChild size="lg">
              <AppLink href="/practice">{t("seekerCta")}</AppLink>
            </Button>
            {signedIn ? (
              <Button asChild size="lg" variant="outline">
                <AppLink href="/org/interviews">{t("employerCta")}</AppLink>
              </Button>
            ) : (
              <form action="/api/auth/login" method="get">
                <input
                  type="hidden"
                  name="returnTo"
                  value={locale === "en" ? "/en/org/interviews" : "/org/interviews"}
                />
                <Button type="submit" size="lg" variant="outline">
                  <Building2 aria-hidden /> {t("employerCta")}
                </Button>
              </form>
            )}
          </div>
        </div>
        <ProductFigure />
      </section>
      <ProductGuide fa={locale === "fa"} />
      <div className="grid gap-4 md:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>{t("seeker")}</CardTitle>
            <CardDescription>{t("seekerBody")}</CardDescription>
          </CardHeader>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle>{t("employer")}</CardTitle>
            <CardDescription>{t("employerBody")}</CardDescription>
          </CardHeader>
        </Card>
      </div>
      <section aria-labelledby="never" className="mt-8">
        <Card>
          <CardHeader>
            <CardTitle id="never" className="flex items-center gap-2">
              <ShieldCheck aria-hidden className="size-5" /> {t("honest")}
            </CardTitle>
          </CardHeader>
          <CardContent>
            <ul className="grid gap-2 text-sm md:grid-cols-2">
              {(["never1", "never2", "never3", "never4"] as const).map((key) => (
                <li key={key} className="flex gap-2">
                  <span aria-hidden>✕</span>
                  <span>{t(key)}</span>
                </li>
              ))}
            </ul>
          </CardContent>
        </Card>
      </section>
      <GuideArt locale={locale === "fa" ? "fa" : "en"} />
    </>
  );
}
