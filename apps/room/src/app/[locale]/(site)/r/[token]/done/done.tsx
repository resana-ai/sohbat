"use client";

import { Alert } from "@resana/ui/alert";
import { Button } from "@resana/ui/button";
import { Card, CardContent } from "@resana/ui/card";
import { InlineLoading } from "@resana/ui/loading";
import { ArrowLeft, CheckCircle2, ListChecks, Mic } from "lucide-react";
import { useTranslations } from "next-intl";
import { useEffect, useState } from "react";
import { asProblem, ProblemView } from "@/components/problem-view";
import { useRouter } from "@/i18n/navigation";
import { call, loadSession, type Problem } from "@/lib/api";
import { FINISHED, type RoomView } from "@/lib/room-types";

type Props = { token: string; panel: string | null };

export function Done(props: Props) {
  return <Receipt key={props.token} {...props} />;
}

/** Opening a URL never proves submission. Only the invitation can confirm it. */
function Receipt({ token, panel }: Props) {
  const t = useTranslations("done");
  const invite = useTranslations("invite");
  const router = useRouter();
  const [view, setView] = useState<RoomView | null>(null);
  const [partial, setPartial] = useState(false);
  const [error, setError] = useState<Problem | null>(null);
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    let active = true;
    (async () => {
      let room: RoomView;
      try {
        room = await call<RoomView>(`/room/${token}`);
      } catch (e) {
        if (active) setError(asProblem(e));
        return;
      }
      if (!active) return;
      setView(room);
      // A completed invitation may contain a partial session. A stale tab cannot
      // supply evidence about a different attempt.
      if (room.status !== "completed" || room.requires_claim) return;
      const joined = loadSession(token);
      if (joined && joined.session_id === room.session_id) {
        try {
          const state = await call<{ session_id: string; status: string }>(`/sessions/${joined.session_id}/state`, {
            bearer: joined.session_token,
          });
          if (active && state.session_id === room.session_id && state.status === "partial") setPartial(true);
        } catch {
          /* the page is useful without the exact status */
        }
      }
    })();
    return () => {
      active = false;
    };
  }, [token, attempt]);

  if (error)
    return (
      <ProblemView
        problem={error}
        onRetry={() => {
          setError(null);
          setAttempt((n) => n + 1);
        }}
      />
    );
  if (!view) return <InlineLoading label={invite("loading")} />;
  if (view.status === "withdrawn") return <Alert tone="info">{invite("problem_invitation-revoked")}</Alert>;
  if (!FINISHED.includes(view.status) || view.requires_claim || view.kind === "public_link") {
    return (
      <div className="mx-auto flex max-w-xl flex-col gap-4 pt-6">
        <Alert tone="info">{t("unfinished")}</Alert>
        <Button className="self-start" onClick={() => router.replace(`/r/${token}`)}>
          <ArrowLeft aria-hidden className="rtl:rotate-180" /> {t("return")}
        </Button>
      </div>
    );
  }
  if (!view.session_id) return <Alert tone="info">{t("unavailable")}</Alert>;
  const practice = view.kind === "practice";
  return (
    <div className="mx-auto flex max-w-2xl flex-col gap-6">
      <header className="flex flex-col gap-2">
        <CheckCircle2 aria-hidden className="size-10 text-success-fg" />
        <h1 className="text-2xl font-bold">{t("title")}</h1>
        <p className="text-muted">{t("lead")}</p>
        {partial || view.status === "partial" ? <Alert tone="info">{t("partial")}</Alert> : null}
      </header>

      <Card tone="flow">
        <CardContent className="flex flex-col gap-3 p-5">
          <h2 className="text-lg font-bold">{t("nextTitle")}</h2>
          {practice ? (
            <>
              <p>{t("practiceNext")}</p>
              {panel ? (
                <Button asChild className="self-start">
                  <a href={`${panel}/practice`} rel="noreferrer" referrerPolicy="no-referrer">
                    <Mic aria-hidden /> {t("practiceCta")}
                  </a>
                </Button>
              ) : (
                <p className="text-sm text-muted">{t("practiceFallback")}</p>
              )}
            </>
          ) : (
            <ol className="list-decimal space-y-2 ps-5 leading-7">
              <li>{t("next1")}</li>
              <li>{t("next2")}</li>
              <li>{t("next3")}</li>
            </ol>
          )}
        </CardContent>
      </Card>

      {!practice ? (
        <Card>
          <CardContent className="flex flex-col gap-2 p-5">
            <h2 className="text-base font-bold">{t("rightsTitle")}</h2>
            <ul className="list-disc space-y-1 ps-5 text-sm">
              <li>{t("rights1")}</li>
              <li>{t("rights2")}</li>
            </ul>
            <h3 className="mt-2 text-sm font-bold">{t("reviewTitle")}</h3>
            <p className="text-sm text-muted">{t("reviewBody")}</p>
            {panel && !view.preview ? (
              <Button asChild variant="outline" className="self-start">
                <a href={`${panel}/me/interviews`} rel="noreferrer" referrerPolicy="no-referrer">
                  <ListChecks aria-hidden /> {t("interviewsCta")}
                </a>
              </Button>
            ) : null}
          </CardContent>
        </Card>
      ) : null}

      <p className="text-sm text-muted">{t("close")}</p>
    </div>
  );
}
