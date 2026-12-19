import { getTranslations } from "next-intl/server";
import { panelUrl } from "@/lib/panel-url";

/** Resolve the same deployment setting when the browser cannot render streamed links.
 * No incoming URL, query string or interview identifier is copied to the panel. */
export async function GET(_request: Request, { params }: { params: Promise<{ locale: string }> }) {
  const { locale } = await params;
  const headers = { "Cache-Control": "private, no-store", "Referrer-Policy": "no-referrer" };
  const location = panelUrl(locale);
  if (location) return new Response(null, { status: 303, headers: { ...headers, Location: location } });
  const t = await getTranslations({ locale, namespace: "home" });
  return new Response(t("panelUnavailable"), { status: 503, headers });
}
