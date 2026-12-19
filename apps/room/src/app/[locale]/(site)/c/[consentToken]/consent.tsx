"use client";

import { Alert } from "@resana/ui/alert";
import { Button } from "@resana/ui/button";
import { Card, CardContent } from "@resana/ui/card";
import { InlineLoading } from "@resana/ui/loading";
import { OtpInput } from "@resana/ui/otp-input";
import { Bot, Check, MessageSquareText, X } from "lucide-react";
import { useTranslations } from "next-intl";
import { useCallback, useEffect, useState } from "react";
import { asProblem, ProblemView } from "@/components/problem-view";
import { call, type Problem } from "@/lib/api";

interface View {
  company: string;
  title: string;
  language: string;
  status: string;
  notice: string;
  what_is_recorded: { transcript: boolean; audio_kept: boolean; face: boolean; tone_or_emotion: boolean };
  requires_otp: boolean;
}

/** In-person interview: the participant agrees (or not) on their own phone, from a link and a code. */
export function ConsentPage({ consentToken }: { consentToken: string }) {
  return <ConsentChoice key={consentToken} consentToken={consentToken} />;
}

function ConsentChoice({ consentToken }: { consentToken: string }) {
  const t = useTranslations("live");
  const c = useTranslations("consent");
  const [view, setView] = useState<View | null>(null);
  const [problem, setProblem] = useState<Problem | null>(null);
  const [otp, setOtp] = useState<{ id: string; destination: string } | null>(null);
  const [code, setCode] = useState("");
  const [busy, setBusy] = useState(false);

  const open = useCallback(async () => {
    setProblem(null);
    setView(null);
    setCode("");
    setOtp(null);
    try {
      setView(await call<View>(`/consents/${consentToken}`));
    } catch (e) {
      setProblem(asProblem(e));
    }
  }, [consentToken]);
  useEffect(() => {
    void Promise.resolve().then(open);
  }, [open]);

  async function sendCode() {
    setBusy(true);
    try {
      const res = await call<{ otp_id: string; destination: string }>(`/consents/${consentToken}/otp`, {
        method: "POST",
      });
      setOtp({ id: res.otp_id, destination: res.destination });
    } catch (e) {
      setProblem(asProblem(e));
    } finally {
      setBusy(false);
    }
  }

  async function answer(granted: boolean) {
    if (!view || busy || (view.requires_otp && (!otp || code.length !== 6))) return;
    setBusy(true);
    try {
      await call(`/consents/${consentToken}`, {
        method: "POST",
        json: { granted, otp_id: otp?.id ?? null, code: code || null },
      });
      await open();
    } catch (e) {
      setProblem(asProblem(e));
    } finally {
      setBusy(false);
    }
  }

  if (problem) return <ProblemView problem={problem} onRetry={() => void open()} />;
  if (!view) return <InlineLoading label={c("title")} />;
  const known = ["pending", "granted", "declined", "withdrawn"].includes(view.status) ? view.status : "pending";
  const awaitingCode = view.requires_otp && (!otp || code.length !== 6);
  return (
    <div className="mx-auto flex max-w-2xl flex-col gap-6">
      <header className="flex flex-col gap-2">
        <h1 className="text-2xl font-bold">{c("title")}</h1>
        <p className="text-muted">{view.title}</p>
        <p>{c("intro")}</p>
      </header>
      <Card tone="flow">
        <CardContent className="flex flex-col gap-3 p-5">
          <h2 className="flex items-center gap-2 text-lg font-bold">
            <Bot aria-hidden className="size-5 text-ai-fg" /> {t("noticeTitle")}
          </h2>
          <p className="whitespace-pre-line leading-8">{view.notice}</p>
          <ul className="list-disc ps-5 text-sm">
            {view.what_is_recorded.transcript ? <li>{t("r_transcript")}</li> : null}
            {!view.what_is_recorded.audio_kept ? <li>{t("r_audio")}</li> : null}
            {!view.what_is_recorded.face ? <li>{t("r_face")}</li> : null}
            {!view.what_is_recorded.tone_or_emotion ? <li>{t("r_tone")}</li> : null}
            <li>{t("r_decision")}</li>
          </ul>
        </CardContent>
      </Card>
      {view.requires_otp ? (
        <div className="flex flex-col gap-2">
          <p className="text-sm text-muted">{c("otp")}</p>
          {otp ? (
            <>
              <p className="text-sm">{c("codeSent", { to: otp.destination })}</p>
              <OtpInput value={code} disabled={busy} onChange={setCode} label={c("code")} />
            </>
          ) : (
            <Button variant="outline" className="self-start" loading={busy} onClick={() => void sendCode()}>
              <MessageSquareText aria-hidden /> {c("sendCode")}
            </Button>
          )}
        </div>
      ) : null}
      {known === "granted" ? <Alert tone="success">{t("agreed")}</Alert> : null}
      {known === "declined" ? <Alert tone="info">{t("declined")}</Alert> : null}
      <p className="text-sm text-muted">{t("status", { status: t(`s_${known}` as never) })}</p>
      <div className="flex flex-wrap gap-3">
        <Button loading={busy} onClick={() => void answer(true)} disabled={known === "granted" || awaitingCode}>
          <Check aria-hidden /> {t("agree")}
        </Button>
        <Button
          variant="outline"
          loading={busy}
          onClick={() => void answer(false)}
          disabled={known === "declined" || awaitingCode}
        >
          <X aria-hidden /> {t("decline")}
        </Button>
      </div>
    </div>
  );
}
