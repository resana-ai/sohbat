import { setRequestLocale } from "next-intl/server";
import { Check } from "./check";

export default async function CheckPage({ params }: { params: Promise<{ locale: string; token: string }> }) {
  const { locale, token } = await params;
  setRequestLocale(locale);
  return <Check token={token} />;
}
