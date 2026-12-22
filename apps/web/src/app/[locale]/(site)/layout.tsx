import { io } from "next/cache";
import { LoadingScreen } from "@resana/ui/loading";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { type ReactNode, Suspense } from "react";
import { Brand } from "@/components/brand";
import { Shell } from "@/components/shell";
import { copilotContext } from "@/lib/copilot";
import { getMe, hasSession, LEVEL } from "@/lib/session";

async function Frame({ children }: { children: ReactNode }) {
  // Platform requests allocate per-request IDs and depend on the active Core session.
  await io();
  const signedIn = await hasSession();
  const me = signedIn ? await getMe() : null;
  return (
    <Shell
      brand={<Brand />}
      userName={me?.name ?? ""}
      level={me?.level ?? 0}
      signedIn={Boolean(me)}
      copilot={me && me.level >= LEVEL.interviewer ? copilotContext(me.org_id, me.orgs) : null}
    >
      {children}
    </Shell>
  );
}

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
    <Suspense fallback={<LoadingScreen label={t("loading")} />}>
      <Frame>{children}</Frame>
    </Suspense>
  );
}
