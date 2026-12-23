"use client";

import { Alert } from "@resana/ui/alert";
import { Badge } from "@resana/ui/badge";
import { Button } from "@resana/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@resana/ui/card";
import { Input } from "@resana/ui/input";
import { Progress } from "@resana/ui/progress";
import { NativeSelect } from "@resana/ui/select";
import { toast } from "@resana/ui/toast";
import { Mic, Plus, Square } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { useCallback, useEffect, useRef, useState, useTransition } from "react";
import { formatter } from "@/lib/format";
import { addSegments, getCoverage, markCovered } from "../actions";

type Coverage = NonNullable<Awaited<ReturnType<typeof getCoverage>>>;
// the browser's own recognition (not a Core service); marked as such in the transcript
interface Recognition extends EventTarget {
  lang: string;
  continuous: boolean;
  interimResults: boolean;
  onresult:
    | ((event: { resultIndex: number; results: ArrayLike<{ isFinal: boolean; 0: { transcript: string } }> }) => void)
    | null;
  onend: (() => void) | null;
  start(): void;
  stop(): void;
}

/** During the interview: question coverage and probe ideas from the kit (no scores), quick notes
 * and, where the browser has speech recognition, a live transcript marked as browser-made. */
export function LiveConsole({
  liveId,
  status,
  consented,
  language,
}: {
  liveId: string;
  status: string;
  consented: boolean;
  language: string;
}) {
  const t = useTranslations("live");
  const locale = useLocale();
  const { digits } = formatter(locale);
  const [coverage, setCoverage] = useState<Coverage | null>(null);
  const [note, setNote] = useState("");
  const [speaker, setSpeaker] = useState<"interviewer" | "candidate">("candidate");
  const [text, setText] = useState("");
  const [listening, setListening] = useState(false);
  const [pending, start] = useTransition();
  const recognition = useRef<Recognition | null>(null);
  const lastPoll = useRef<symbol | null>(null);
  const allowed = consented && status === "live" && coverage?.transcription_allowed === true;
  const [started] = useState(() => Date.now());

  const refresh = useCallback(async () => {
    const poll = Symbol();
    lastPoll.current = poll;
    try {
      const next = await getCoverage(liveId);
      // A late reply from before withdrawal must not restore transcription.
      if (poll === lastPoll.current) setCoverage(next);
    } catch {
      if (poll === lastPoll.current) setCoverage(null);
    }
  }, [liveId]);
  useEffect(() => {
    if (!allowed || !listening) return;
    return () => {
      const active = recognition.current;
      if (active) {
        recognition.current = null;
        active.onresult = null;
        active.onend = null;
        active.stop();
        setListening(false);
      }
    };
  }, [allowed, listening, liveId]);
  useEffect(() => {
    void Promise.resolve().then(refresh);
    const timer = setInterval(() => void refresh(), 5000);
    return () => {
      lastPoll.current = null;
      clearInterval(timer);
    };
  }, [refresh]);

  const send = (items: { speaker: string; text: string; kind: string; source: string }[], saved?: () => void) =>
    start(async () => {
      const result = await addSegments(
        liveId,
        items.map((i) => ({ ...i, start_ms: Date.now() - started })),
      );
      if (!result.ok)
        toast({ title: result.error.title, description: result.error.detail ?? undefined, tone: "danger" });
      else {
        saved?.();
        void refresh();
      }
    });

  const SR =
    typeof window !== "undefined"
      ? ((
          window as unknown as {
            SpeechRecognition?: new () => Recognition;
            webkitSpeechRecognition?: new () => Recognition;
          }
        ).SpeechRecognition ??
        (window as unknown as { webkitSpeechRecognition?: new () => Recognition }).webkitSpeechRecognition)
      : undefined;
  const listen = () => {
    if (!SR || !allowed || recognition.current) return;
    const r = new SR();
    r.lang = language === "en" ? "en-US" : "fa-IR";
    r.continuous = true;
    r.interimResults = false;
    r.onresult = (event) => {
      if (recognition.current !== r) return;
      for (let i = event.resultIndex; i < event.results.length; i++) {
        const piece = event.results[i];
        if (piece?.isFinal)
          send([{ speaker, text: piece[0].transcript.trim(), kind: "answer", source: "browser_asr" }]);
      }
    };
    r.onend = () => {
      if (recognition.current !== r) return;
      recognition.current = null;
      setListening(false);
    };
    try {
      r.start();
      recognition.current = r;
      setListening(true);
    } catch {
      toast({ title: t("noBrowserSpeech"), tone: "danger" });
    }
  };

  return (
    <div className="flex flex-col gap-4">
      <Card>
        <CardHeader className="flex-row flex-wrap items-center justify-between gap-3">
          <CardTitle>{t("coverage")}</CardTitle>
          {coverage && coverage.total > 0 ? (
            <bdi dir="ltr" className="tabular text-sm font-medium">
              {digits(coverage.covered)} / {digits(coverage.total)}
            </bdi>
          ) : null}
        </CardHeader>
        <CardContent className="flex flex-col gap-3">
          {coverage && coverage.total > 0 ? (
            <Progress value={(100 * coverage.covered) / coverage.total} aria-label={t("coverage")} />
          ) : null}
          <p className="text-sm leading-6 text-muted">{t(coverage?.total === 0 ? "noKitQuestions" : "noScoresLive")}</p>
          <ol className="flex flex-col gap-3">
            {coverage?.items.map((q, i) => (
              <li key={q.question_id} className="rounded-lg border border-border p-3">
                <div className="flex items-start justify-between gap-3">
                  <label className="flex items-start gap-2 text-sm">
                    <input
                      type="checkbox"
                      checked={q.covered}
                      disabled={pending}
                      className="mt-1 size-4 shrink-0 accent-current"
                      onChange={(event) => {
                        const next = event.currentTarget.checked;
                        start(async () => {
                          const result = await markCovered(liveId, q.question_id, next);
                          if (!result.ok) toast({ title: result.error.title, tone: "danger" });
                          await refresh();
                        });
                      }}
                    />
                    <span>
                      {digits(i + 1)}. {locale === "en" ? q.text_en || q.text_fa : q.text_fa}
                    </span>
                  </label>
                  {q.by === "detected" ? <Badge tone="info">{t("detected")}</Badge> : null}
                </div>
                {!q.covered && q.suggested_probes.length ? (
                  <ul className="mt-2 flex flex-col gap-1 ps-6 text-xs text-muted">
                    {q.suggested_probes.map((p) => (
                      <li key={p.text_fa}>↳ {locale === "en" ? p.text_en || p.text_fa : p.text_fa}</li>
                    ))}
                  </ul>
                ) : null}
              </li>
            ))}
          </ol>
        </CardContent>
      </Card>
      <Card>
        <CardHeader>
          <CardTitle>{t(allowed ? "transcribe" : "quickNote")}</CardTitle>
        </CardHeader>
        <CardContent className="flex flex-col gap-3">
          {!allowed && (!consented || status === "live") ? <Alert tone="info">{t("manualOnly")}</Alert> : null}
          {allowed ? (
            <>
              <div className="flex flex-wrap items-center gap-2">
                <NativeSelect
                  disabled={listening}
                  value={speaker}
                  onChange={(e) => setSpeaker(e.target.value as "interviewer" | "candidate")}
                  className="w-40"
                  aria-label={t("speaker")}
                >
                  <option value="candidate">{t("roles.candidate")}</option>
                  <option value="interviewer">{t("roles.interviewer")}</option>
                </NativeSelect>
                {SR ? (
                  listening ? (
                    <Button variant="outline" onClick={() => setListening(false)}>
                      <Square /> {t("stopListening")}
                    </Button>
                  ) : (
                    <Button variant="outline" onClick={listen}>
                      <Mic /> {t("listen")}
                    </Button>
                  )
                ) : (
                  <span className="text-xs text-muted">{t("noBrowserSpeech")}</span>
                )}
                {SR ? <Badge>{t("browserMade")}</Badge> : null}
              </div>
              <form
                className="flex gap-2"
                onSubmit={(e) => {
                  e.preventDefault();
                  if (!text.trim()) return;
                  send([{ speaker, text: text.trim(), kind: "answer", source: "manual" }], () =>
                    setText((draft) => (draft === text ? "" : draft)),
                  );
                }}
              >
                <Input
                  value={text}
                  onChange={(e) => setText(e.target.value)}
                  aria-label={t("addLine")}
                  placeholder={t("addLine")}
                />
                <Button type="submit" variant="outline" loading={pending}>
                  <Plus aria-hidden /> {t("add")}
                </Button>
              </form>
            </>
          ) : null}
          <form
            className="flex flex-col gap-2 sm:flex-row"
            onSubmit={(e) => {
              e.preventDefault();
              if (!note.trim()) return;
              send([{ speaker: "interviewer", text: note.trim(), kind: "note", source: "manual" }], () => {
                setNote((draft) => (draft === note ? "" : draft));
                toast({ title: locale === "fa" ? "یادداشت ذخیره شد" : "Note saved" });
              });
            }}
          >
            <Input
              value={note}
              onChange={(e) => setNote(e.target.value)}
              aria-label={t("quickNote")}
              placeholder={t("quickNote")}
            />
            <Button type="submit" variant="outline" loading={pending}>
              <Plus aria-hidden /> {t("addNote")}
            </Button>
          </form>
        </CardContent>
      </Card>
    </div>
  );
}
