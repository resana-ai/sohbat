import "server-only";

/** The room and the signed-in panel have different origins. Never derive the latter
 * from an incoming URL. A runtime setting supersedes a previous image's build URL. */
export function panelUrl(locale: string): string | null {
  const development = (process.env.ENVIRONMENT ?? process.env.NODE_ENV) === "development";
  const configured = process.env.WEB_URL ?? process.env.SOHBAT_WEB_URL ?? process.env.NEXT_PUBLIC_APP_URL;
  const value = configured ?? (development ? "http://localhost:3800" : "");
  if (!/^https?:\/\/[^\s/?#@\\]+\/?$/i.test(value)) return null;
  let url: URL;
  try {
    url = new URL(value);
  } catch {
    return null;
  }
  const host = url.hostname.replace(/\.$/, "");
  const local = /(?:^|\.)localhost$|^127\.|^0\.0\.0\.0$|^\[::(?:1|ffff:7f[\da-f]{2}:[\da-f]{1,4})?\]$/i.test(host);
  if (!development && (url.protocol !== "https:" || local)) return null;
  return url.origin + (locale === "en" ? "/en" : "");
}
