import { LoadingScreen } from "@resana/ui/loading";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { type ReactNode, Suspense } from "react";
import { RoomShell } from "@/components/room-shell";

export default async function SiteLayout({
  children,
  params,
}: {
  children: ReactNode;
  params: Promise<{ locale: string }>;
}) {
  const { locale } = await params;
  setRequestLocale(locale);
  const t = await getTranslations("common");
  return (
    <RoomShell>
      <Suspense fallback={<LoadingScreen label={t("loading")} />}>{children}</Suspense>
    </RoomShell>
  );
}
