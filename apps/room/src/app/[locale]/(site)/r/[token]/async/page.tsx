import { setRequestLocale } from "next-intl/server";
import { AsyncRoom } from "./async-room";

export default async function Page({ params }: { params: Promise<{ locale: string; token: string }> }) {
  const { locale, token } = await params;
  setRequestLocale(locale);
  return <AsyncRoom token={token} />;
}
