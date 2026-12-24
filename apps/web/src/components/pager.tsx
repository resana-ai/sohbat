import { Button } from "@resana/ui/button";
import { ChevronLeft } from "lucide-react";
import { getTranslations } from "next-intl/server";
import { AppLink } from "./app-link";

/** Cursor pagination as plain links: `?cursor=` is added to the current filters. */
export async function Pager({
  path,
  params,
  next,
  anchor,
}: {
  path: string;
  params: Record<string, string | string[] | undefined>;
  next?: string | null;
  anchor?: string;
}) {
  const t = await getTranslations("common");
  const query = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (key === "cursor" || value === undefined) continue;
    for (const v of Array.isArray(value) ? value : [value]) query.append(key, v);
  }
  const first = query.toString();
  const hasCursor = typeof params.cursor === "string" && params.cursor !== "";
  if (!next && !hasCursor) return null;
  const withCursor = new URLSearchParams(query);
  if (next) withCursor.set("cursor", next);
  const fragment = anchor ? `#${encodeURIComponent(anchor)}` : "";
  return (
    <nav aria-label={t("nextPage")} className="flex items-center justify-between gap-3 py-4">
      {hasCursor ? (
        <Button asChild variant="ghost" size="sm">
          <AppLink href={`${path}${first ? `?${first}` : ""}${fragment}`}>{t("firstPage")}</AppLink>
        </Button>
      ) : (
        <span />
      )}
      {next ? (
        <Button asChild variant="outline" size="sm">
          <AppLink href={`${path}?${withCursor.toString()}${fragment}`}>
            {t("nextPage")}
            <ChevronLeft aria-hidden className="ltr:rotate-180" />
          </AppLink>
        </Button>
      ) : null}
    </nav>
  );
}

/** First value of a search param. */
export function param(params: Record<string, string | string[] | undefined>, key: string): string | undefined {
  const value = params[key];
  const first = Array.isArray(value) ? value[0] : value;
  return first === "" ? undefined : first;
}
