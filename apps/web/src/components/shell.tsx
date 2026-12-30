"use client";

import { CopilotTasks } from "./copilot-tasks";

import { FeatureMenu } from "@/components/feature-menu";
import { currentLoginPage } from "@/components/sign-in-here";
import type { copilotContext } from "@/lib/copilot";
import { assistantHeader } from "@/lib/assistant-header";
import { AppShell, type NavSection } from "@resana/ui/app-shell";
import { Avatar } from "@resana/ui/avatar";
import { initials } from "@resana/ui/format";
import { Button } from "@resana/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@resana/ui/dropdown-menu";
import { LocaleSwitcher } from "@resana/ui/locale-switcher";
import { ThemeToggle } from "@resana/ui/theme";
import {
  BarChart3,
  BookOpenCheck,
  CalendarClock,
  ClipboardList,
  FileQuestion,
  Gauge,
  Home,
  LineChart,
  LogIn,
  LogOut,
  Mic,
  Scale,
  Settings,
  UserRound,
  Users,
} from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import type { ComponentProps, ReactNode } from "react";
import { CommandField, CommandPalette } from "@/components/command-palette";
import { Link, usePathname, useRouter } from "@/i18n/navigation";

function ShellLink({ href, ...props }: Omit<ComponentProps<typeof Link>, "href"> & { href: string }) {
  return <Link href={href as ComponentProps<typeof Link>["href"]} {...props} />;
}

/** Practice for everyone; the hiring section appears from the interviewer role up. */
export function Shell({
  brand,
  userName,
  level,
  signedIn,
  copilot = null,
  children,
}: {
  brand: ReactNode;
  userName: string;
  /** Role level in the organisation: 2 interviewer, 3 hiring manager, 4 recruiter, 5 admin. */
  level: number;
  signedIn: boolean;
  copilot?: ReturnType<typeof copilotContext>;
  children: ReactNode;
}) {
  const t = useTranslations("shell");
  const locale = useLocale();
  const pathname = usePathname();
  const router = useRouter();
  const nav: NavSection[] = [
    {
      items: [
        { href: "/", label: t("home"), icon: <Home /> },
        { href: "/practice", label: t("templates"), icon: <Mic /> },
        ...(signedIn
          ? [
              { href: "/practice/plan", label: t("plan"), icon: <CalendarClock /> },
              { href: "/practice/progress", label: t("progress"), icon: <LineChart /> },
              { href: "/me/interviews", label: t("myInterviews"), icon: <UserRound /> },
              { href: "/me/settings", label: t("settings"), icon: <Settings /> },
            ]
          : []),
      ],
    },
  ];
  if (level >= 2) {
    const org = [
      ...(level >= 4
        ? [
            { href: "/org/kits", label: t("kits"), icon: <ClipboardList /> },
            { href: "/org/question-bank", label: t("bank"), icon: <FileQuestion /> },
            { href: "/org/interviews", label: t("interviews"), icon: <Users /> },
          ]
        : level >= 3
          ? [{ href: "/org/interviews", label: t("interviews"), icon: <Users /> }]
          : []),
      { href: "/org/live", label: t("live"), icon: <BookOpenCheck /> },
      ...(level >= 4 ? [{ href: "/org/requests", label: t("requests"), icon: <Scale /> }] : []),
      ...(level >= 5
        ? [
            { href: "/org/usage", label: t("usage"), icon: <Gauge /> },
            { href: "/org/fairness", label: t("fairness"), icon: <BarChart3 /> },
            { href: "/org/settings", label: t("orgSettings"), icon: <Settings /> },
          ]
        : []),
    ];
    nav.push({ title: t("orgSection"), items: org });
  }
  const pages = nav.flatMap((section) => section.items.map((item) => ({ href: item.href, label: item.label })));
  return (
    <>
      <AppShell
        brand={brand}
        nav={nav}
        pathname={pathname}
        linkComponent={ShellLink}
        navLabel={t("navigation")}
        topbarStart={<CommandField locale={locale} copilot={Boolean(copilot)} product="sohbat" pathname={pathname} />}
        copilot={assistantHeader(copilot, locale)}
        banner={<CopilotTasks locale={locale} context={copilot} />}
        topbarEnd={
          <>
            <CommandField locale={locale} copilot={Boolean(copilot)} compact />
            <FeatureMenu />
            <LocaleSwitcher
              options={[
                { locale: "fa", href: pathname === "/" ? "/" : pathname },
                { locale: "en", href: `/en${pathname === "/" ? "" : pathname}` },
              ]}
            />
            <ThemeToggle />
            {signedIn ? (
              <DropdownMenu>
                <DropdownMenuTrigger asChild>
                  <Button variant="ghost" size="icon" aria-label={`${t("account")} · ${initials(userName)}`}>
                    <Avatar name={userName} size="sm" />
                  </Button>
                </DropdownMenuTrigger>
                <DropdownMenuContent>
                  <DropdownMenuLabel>{userName}</DropdownMenuLabel>
                  <DropdownMenuSeparator />
                  <form action="/api/auth/logout" method="post">
                    <DropdownMenuItem asChild>
                      <button type="submit" className="w-full">
                        <LogOut /> {t("signOut")}
                      </button>
                    </DropdownMenuItem>
                  </form>
                </DropdownMenuContent>
              </DropdownMenu>
            ) : (
              <form
                action="/api/auth/login"
                method="get"
                onSubmit={(event) => {
                  const input = event.currentTarget.elements.namedItem("returnTo");
                  if (input instanceof HTMLInputElement) input.value = currentLoginPage();
                }}
              >
                <input
                  type="hidden"
                  name="returnTo"
                  value={`${locale === "en" ? "/en" : ""}${pathname === "/" && locale === "en" ? "" : pathname}`}
                />
                <Button size="sm" type="submit">
                  <LogIn aria-hidden /> {t("signIn")}
                </Button>
              </form>
            )}
          </>
        }
      >
        {children}
      </AppShell>
      <CommandPalette
        url={copilot?.url ?? null}
        org={copilot?.org ?? null}
        product="sohbat"
        pathname={pathname}
        locale={locale}
        links={pages}
        onNavigate={(href) => router.push(href as Parameters<typeof router.push>[0])}
      />
    </>
  );
}
