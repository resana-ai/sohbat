"use client";

import { Alert } from "@resana/ui/alert";
import { Button } from "@resana/ui/button";
import { Card, CardContent } from "@resana/ui/card";
import { InlineLoading } from "@resana/ui/loading";
import { Bot, Check, X } from "lucide-react";
import { useTranslations } from "next-intl";
import { useCallback, useEffect, useState } from "react";
import { asProblem, ProblemView } from "@/components/problem-view";
import { call, type Problem } from "@/lib/api";

interface LiveView {
  title: string;
  company: string;
  language: string;
  status: string;
  notice: string;
  consent: string;
  what_is_recorded: { transcript: boolean; audio_kept: boolean; face: boolean; tone_or_emotion: boolean };
}

/** A live interview booked through Vaght: the candidate's own agreement to the AI note-taker. */
export function LiveConsent({ liveId }: { liveId: string }) {
  return <LiveChoice key={liveId} liveId={liveId} />;
}

function LiveChoice({ liveId }: { liveId: string }) {
  const t = useTranslations("live");
  const [view, setView] = useState<LiveView | null>(null);
  const [problem, setProblem] = useState<Problem | null>(null);
  const [busy, setBusy] = useState(false);

  const open = useCallback(async () => {
    setProblem(null);
    setView(null);
    try {
      setView(await call<LiveView>(`/live-rooms/${liveId}`));
    } catch (e) {
      setProblem(asProblem(e));
    }
  }, [liveId]);
  useEffect(() => {
    void Promise.resolve().then(open);
  }, [open]);

  async function answer(granted: boolean) {
    setBusy(true);
    try {
      await call(`/live-rooms/${liveId}/consent`, { method: "POST", json: { granted } });
      await open();
    } catch (e) {
      setProblem(asProblem(e));
    } finally {
      setBusy(false);
    }
  }

  if (problem) return <ProblemView problem={problem} onRetry={() => void open()} />;
  if (!view) return <InlineLoading label={t("title")} />;
  const known = ["pending", "granted", "declined", "withdrawn"].includes(view.consent) ? view.consent : "pending";
  return (
    <div className="mx-auto flex max-w-2xl flex-col gap-6">
      <header className="flex flex-col gap-2">
        <h1 className="text-2xl font-bold">{view.title}</h1>
        {view.company ? <p className="text-muted">{view.company}</p> : null}
        <p>{t("intro")}</p>
      </header>
      <Card tone="flow">
        <CardContent className="flex flex-col gap-3 p-5">
          <h2 className="flex items-center gap-2 text-lg font-bold">
            <Bot aria-hidden className="size-5 text-ai-fg" /> {t("noticeTitle")}
          </h2>
          <p className="whitespace-pre-line leading-8">{view.notice}</p>
          <h3 className="mt-2 text-sm font-bold">{t("recorded")}</h3>
          <ul className="list-disc ps-5 text-sm">
            {view.what_is_recorded.transcript ? <li>{t("r_transcript")}</li> : null}
            {!view.what_is_recorded.audio_kept ? <li>{t("r_audio")}</li> : null}
            {!view.what_is_recorded.face ? <li>{t("r_face")}</li> : null}
            {!view.what_is_recorded.tone_or_emotion ? <li>{t("r_tone")}</li> : null}
            <li>{t("r_decision")}</li>
          </ul>
        </CardContent>
      </Card>
      {known === "granted" ? <Alert tone="success">{t("agreed")}</Alert> : null}
      {known === "declined" ? <Alert tone="info">{t("declined")}</Alert> : null}
      <p className="text-sm text-muted">{t("status", { status: t(`s_${known}` as never) })}</p>
      <div className="flex flex-wrap gap-3">
        <Button loading={busy} onClick={() => void answer(true)} disabled={known === "granted"} data-testid="agree">
          <Check aria-hidden /> {t("agree")}
        </Button>
        <Button variant="outline" loading={busy} onClick={() => void answer(false)} disabled={known === "declined"}>
          <X aria-hidden /> {t("decline")}
        </Button>
      </div>
    </div>
  );
}
