import { setRequestLocale } from "next-intl/server";
import { connection } from "next/server";
import { panelUrl } from "@/lib/panel-url";
import { Done } from "./done";

export default async function Page({ params }: { params: Promise<{ locale: string; token: string }> }) {
  const { locale, token } = await params;
  setRequestLocale(locale);
  await connection();
  return <Done token={token} panel={panelUrl(locale)} />;
}
