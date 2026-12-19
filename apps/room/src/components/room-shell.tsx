"use client";

import { Badge } from "@resana/ui/badge";
import { LocaleSwitcher } from "@resana/ui/locale-switcher";
import { ProductMark } from "@resana/ui/product-mark";
import { ThemeToggle } from "@resana/ui/theme";
import { Sparkles } from "lucide-react";
import { useTranslations } from "next-intl";
import { type ReactNode, Suspense } from "react";
import { usePathname } from "@/i18n/navigation";
import { BRAND_ID } from "@/lib/constants";

/**
 * The frame of every room page. The AI badge is always in the header (spec §10.1): nobody is ever
 * in this room without being told, on every screen, that the interviewer is an AI.
 */
export function RoomShell({ children }: { children: ReactNode }) {
  const t = useTranslations("shell");
  const meta = useTranslations("meta");
  return (
    <div className="flex min-h-dvh flex-col">
      <a
        href="#main"
        className="sr-only z-50 rounded-control bg-surface px-3 py-2 text-sm font-semibold focus:not-sr-only focus:fixed focus:start-3 focus:top-3"
      >
        {t("skip")}
      </a>
      <header className="sticky top-0 z-20 border-b border-line bg-bg/90 backdrop-blur">
        <div className="room-bar mx-auto flex min-h-14 max-w-3xl items-center gap-1.5 px-3 py-1 sm:gap-3 sm:px-4">
          <span className="flex shrink-0 items-center gap-1.5 sm:gap-2">
            <ProductMark product={BRAND_ID} size={28} />
            <span className="text-sm font-bold min-[360px]:text-base">{meta("name")}</span>
          </span>
          <Badge tone="ai" className="sm:ms-1" data-testid="ai-badge">
            <Sparkles aria-hidden />
            {t("ai")}
          </Badge>
          <span className="room-controls ms-auto flex shrink-0 items-center gap-1">
            <Suspense
              fallback={
                <LocaleSwitcher
                  options={[
                    { locale: "fa", href: "/" },
                    { locale: "en", href: "/en" },
                  ]}
                />
              }
            >
              <Languages />
            </Suspense>
            <ThemeToggle />
          </span>
        </div>
      </header>
      <main id="main" className="mx-auto w-full max-w-3xl flex-1 px-4 py-6 sm:py-8">
        {children}
      </main>
      <footer className="border-t border-line">
        <div className="mx-auto flex max-w-3xl flex-col gap-1 px-4 py-4 text-xs text-muted sm:flex-row sm:items-center sm:justify-between">
          <p>{t("stopAnytime")}</p>
          <p>{t("poweredBy")}</p>
        </div>
      </footer>
    </div>
  );
}

/** The same page in the other language; reading the path needs the request, so it streams in. */
function Languages() {
  const pathname = usePathname();
  const here = pathname === "/" ? "" : pathname;
  return (
    <LocaleSwitcher
      options={[
        { locale: "fa", href: here || "/" },
        { locale: "en", href: `/en${here}` },
      ]}
    />
  );
}
