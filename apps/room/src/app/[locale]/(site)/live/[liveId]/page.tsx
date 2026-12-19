import { setRequestLocale } from "next-intl/server";
import { LiveConsent } from "./live-consent";

export default async function Page({ params }: { params: Promise<{ locale: string; liveId: string }> }) {
  const { locale, liveId } = await params;
  setRequestLocale(locale);
  return <LiveConsent liveId={liveId} />;
}
