import { setRequestLocale } from "next-intl/server";
import { ConsentPage } from "./consent";

export default async function Page({ params }: { params: Promise<{ locale: string; consentToken: string }> }) {
  const { locale, consentToken } = await params;
  setRequestLocale(locale);
  return <ConsentPage consentToken={consentToken} />;
}
