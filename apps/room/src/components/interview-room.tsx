"use client";

import { Alert } from "@resana/ui/alert";
import { Badge } from "@resana/ui/badge";
import { Button } from "@resana/ui/button";
import { Card, CardContent } from "@resana/ui/card";
import { ConfirmDialog } from "@resana/ui/dialog";
import { InlineLoading } from "@resana/ui/loading";
import { Progress } from "@resana/ui/progress";
import { SwitchField } from "@resana/ui/switch";
import { Textarea } from "@resana/ui/input";
import { CodeWorkbench } from "./code-workbench";
import {
  ArrowRight,
  Bot,
  Check,
  Mic,
  MicOff,
  Play,
  RefreshCw,
  Repeat2,
  Send,
  SkipForward,
  Timer,
  VideoOff,
  Volume2,
} from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { useCallback, useEffect, useRef, useState } from "react";
import { asProblem } from "@/components/problem-view";
import { useRouter } from "@/i18n/navigation";
import { ApiProblem, problemSlug, putBlob } from "@/lib/api";
import { clock } from "@/lib/clock";
import { formatter } from "@/lib/format";
import { connectMedia, type MediaConnection, type MediaState } from "@/lib/media";
import { AnswerRecorder } from "@/lib/recorder";
import {
  collect,
  type Recognition,
  recognitionCtor,
  speak,
  speechLang,
  speechRecognitionAvailable,
  stopSpeaking,
} from "@/lib/speech";
import { type Message, useInterview } from "@/lib/use-interview";

const SPEAK_ROLES = new Set(["disclosure", "question", "probe", "notice", "closing", "break"]);

/**
 * The interview itself, in text or with the browser's own speech. Everything the interviewer says
 * is shown as text (captions are always on), the AI badge stays in the header, and anything made
 * by the browser (recognised words, the reading voice) is marked as such.
 */
export function InterviewRoom({ token, voice }: { token: string; voice: boolean }) {
  const t = useTranslations("room");
  const locale = useLocale();
  const f = formatter(locale);
  const router = useRouter();
  const iv = useInterview(token);
  const { messages, phase, current, joined } = iv;

  const [now, setNow] = useState(() => Date.now());
  const [sending, setSending] = useState(false);
  const [sendError, setSendError] = useState<string | null>(null);
  const [ending, setEnding] = useState(false);
  const [confirmEnd, setConfirmEnd] = useState(false);
  const [readAloud, setReadAloud] = useState(voice);
  const [listening, setListening] = useState(false);
  const [interim, setInterim] = useState("");
  const [asrNote, setAsrNote] = useState<string | null>(null);
  const [usedAsr, setUsedAsr] = useState(false);
  const [recordingOn, setRecordingOn] = useState(false);
  const [mediaState, setMediaState] = useState<MediaState | "off">("off");
  const [micMuted, setMicMuted] = useState(false);
  const [muting, setMuting] = useState(false);
  const [opening, setOpening] = useState(false);
  const listeningId = useRef(0);
  const recording = useRef<ReturnType<AnswerRecorder["finish"]> | null>(null);
  const media = useRef<MediaConnection | null>(null);
  const recognition = useRef<Recognition | null>(null);
  const wantListening = useRef(false);
  const confidences = useRef<number[]>([]);
  const spokeAt = useRef(0);
  const recorder = useRef<AnswerRecorder | null>(null);
  const speakStart = useRef(0);
  const log = useRef<HTMLOListElement | null>(null);
  const spoken = useRef(new Set<string>());
  const slow = iv.accommodations.includes("slow_tts");
  const lastAi = [...messages].reverse().find((m) => m.speaker === "ai");
  const onBreak = lastAi?.role === "break" && messages[messages.length - 1] === lastAi;
  const closed = phase === "ended" || phase === "elsewhere" || phase === "failed";

  useEffect(() => {
    if (iv.missing) router.replace(`/r/${token}/check`);
  }, [iv.missing, router, token]);

  useEffect(() => {
    const id = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(id);
  }, []);

  // keep the newest line in view
  useEffect(() => {
    log.current?.lastElementChild?.scrollIntoView({ block: "nearest", behavior: "auto" });
  }, [messages.length]);

  const stopRecording = useCallback(() => {
    listeningId.current++;
    setOpening(false);
    if (recorder.current) {
      recording.current = recorder.current.finish();
      recorder.current = null;
    }
    setRecordingOn(false);
  }, []);

  // read the interviewer aloud with the browser's voice, once per line, when asked to
  useEffect(() => {
    if (!voice || !readAloud || !lastAi || spoken.current.has(lastAi.id) || !SPEAK_ROLES.has(lastAi.role)) return;
    spoken.current.add(lastAi.id);
    stopRecording();
    wantListening.current = false;
    recognition.current?.abort();
    setListening(false);
    spokeAt.current = Date.now();
    speak(lastAi.spoken ?? lastAi.text, iv.language, slow);
  }, [voice, readAloud, lastAi, iv.language, slow, stopRecording]);

  useEffect(() => () => stopSpeaking(), []);

  // the microphone over the media server, when the API handed out a room: the page keeps working
  // on typed answers and events either way, so a failure here only means "carry on by typing"
  const ready = voice && !closed && phase !== "loading" && !iv.missing;
  const livekit = ready && joined?.transport === "livekit" ? joined.livekit : null;
  const canRecognise =
    ready &&
    (!livekit || mediaState === "disconnected") &&
    typeof window !== "undefined" &&
    speechRecognitionAvailable();
  const allowed = !livekit?.recording || joined?.recording === true;
  useEffect(() => {
    if (!livekit || !allowed) return;
    let cancelled = false;
    const controller = new AbortController();
    void connectMedia(
      livekit,
      {
        onState: (state) => {
          if (cancelled) return;
          if (state === "connecting") {
            setMicMuted(false);
            setMuting(false);
          }
          setMediaState(state);
        },
        onBargeIn: stopSpeaking,
        onNotice: (code) => code === "asr_unavailable" && setAsrNote(t("asrFallback")),
      },
      { signal: controller.signal, forceRelay: sessionStorage.getItem("sohbat.udp") === "blocked" },
    )
      .then((connection) => {
        if (cancelled) void connection.disconnect();
        else media.current = connection;
      })
      .catch(() => !cancelled && setMediaState("disconnected"));
    return () => {
      cancelled = true;
      controller.abort();
      void media.current?.disconnect();
      media.current = null;
    };
  }, [allowed, livekit, t]);

  async function toggleMute() {
    const current = media.current;
    if (!current || muting) return;
    const next = !micMuted;
    setMuting(true);
    try {
      await current.mute(next);
      if (media.current === current) setMicMuted(next);
    } catch {
      // A mute that failed must never leave the candidate speaking unknowingly.
      if (media.current === current) {
        setMediaState("disconnected");
        media.current = null;
        await current.disconnect();
      }
    } finally {
      setMuting(false);
    }
  }

  // a partly written answer is kept on the server, so a drop or a reload does not lose it
  const saveDraft = iv.saveDraft;
  useEffect(() => {
    if (closed || sending || iv.offline || phase === "loading") return;
    const id = setTimeout(() => void saveDraft(iv.draft), iv.draft ? 1500 : 0);
    return () => clearTimeout(id);
  }, [iv.draft, closed, sending, iv.offline, phase, saveDraft]);

  // after the closing words, go to the last page
  useEffect(() => {
    if (phase !== "ended") return;
    const id = setTimeout(() => router.push(`/r/${token}/done`), 4000);
    return () => clearTimeout(id);
  }, [phase, router, token]);

  const stopListening = useCallback(() => {
    stopRecording();
    wantListening.current = false;
    recognition.current?.stop();
    setListening(false);
    setInterim("");
  }, [stopRecording]);

  const startListening = useCallback(async () => {
    if (!canRecognise || opening || sending) return;
    const id = ++listeningId.current;
    const Ctor = recognitionCtor();
    if (!Ctor) return setAsrNote(t("asrNo"));
    stopSpeaking();
    setAsrNote(null);
    // audio is recorded only if the candidate agreed to it on the invitation page
    if (joined?.recording && !recorder.current?.active) {
      recorder.current ??= new AnswerRecorder();
      setOpening(true);
      const ok = await recorder.current.begin();
      if (id !== listeningId.current) return;
      setOpening(false);
      if (ok) recording.current = null;
      setRecordingOn(ok);
      speakStart.current = Date.now();
    }
    const r = new Ctor();
    r.lang = speechLang(iv.language);
    r.continuous = true;
    r.interimResults = true;
    r.maxAlternatives = 1;
    r.onresult = (event) => {
      const got = collect(event);
      if (got.final) {
        iv.setDraft((d) => `${d}${d && !d.endsWith(" ") ? " " : ""}${got.final.trim()}`);
        setUsedAsr(true);
        if (got.confidence !== null) confidences.current.push(got.confidence);
      }
      setInterim(got.interim);
    };
    r.onerror = (event) => {
      if (event.error === "not-allowed" || event.error === "service-not-allowed") {
        wantListening.current = false;
        stopRecording();
        setAsrNote(t("asrDenied"));
      } else if (event.error !== "no-speech" && event.error !== "aborted") setAsrNote(t("asrError"));
    };
    r.onend = () => {
      if (wantListening.current) {
        try {
          r.start(); // browsers end a recognition after a pause: carry on while the candidate has not stopped it
        } catch {
          wantListening.current = false;
          stopRecording();
          setListening(false);
        }
      } else setListening(false);
    };
    recognition.current = r;
    wantListening.current = true;
    try {
      r.start();
      setListening(true);
    } catch {
      wantListening.current = false;
      stopRecording();
      setAsrNote(t("asrError"));
    }
  }, [canRecognise, opening, sending, iv, joined?.recording, stopRecording, t]);

  useEffect(
    () => () => {
      listeningId.current++;
      wantListening.current = false;
      recognition.current?.abort();
      recorder.current?.discard();
      recorder.current = null;
      recording.current = null;
    },
    [ready, joined?.session_id, joined?.recording],
  );

  async function submit() {
    const text = iv.draft.trim();
    if (!text || sending || closed) return;
    setSending(true);
    setSendError(null);
    stopListening();
    const confidence = confidences.current.length
      ? confidences.current.reduce((a, b) => a + b, 0) / confidences.current.length
      : null;
    try {
      await iv.send("answer", text, {
        source: usedAsr ? "browser_asr" : "text",
        confidence,
        duration_ms: speakStart.current ? Date.now() - speakStart.current : undefined,
      });
      // the audio of this answer, if there is one and it was agreed to
      const clip = await recording.current;
      recording.current = null;
      if (clip && joined?.recording) {
        const path = `/sessions/${joined.session_id}/recording?question_id=${current?.id ?? ""}&start_ms=0`;
        const upload = () => putBlob(path, clip.blob, joined.session_token);
        // the written answer is already sent: a lost recording is said, it never stops the interview
        void upload()
          .catch(upload)
          .catch(() => setAsrNote(t("recordingNotSaved")));
      }
      confidences.current = [];
      setUsedAsr(false);
      speakStart.current = 0;
    } catch (error) {
      setSendError(error instanceof ApiProblem ? error.problem.title : t("offline"));
    } finally {
      setSending(false);
    }
  }

  async function quick(kind: "repeat" | "skip" | "continue") {
    if (sending || closed) return;
    setSending(true);
    setSendError(null);
    try {
      await iv.send(kind);
    } catch (error) {
      setSendError(error instanceof ApiProblem ? error.problem.title : t("offline"));
    } finally {
      setSending(false);
    }
  }

  async function finish() {
    setEnding(true);
    try {
      await iv.end();
    } catch (error) {
      if (!(error instanceof ApiProblem) || problemSlug(error.problem) !== "session-already-completed") {
        setSendError(asProblem(error).title);
        setEnding(false);
        setConfirmEnd(false);
        return;
      }
    }
    stopListening();
    stopSpeaking();
    router.push(`/r/${token}/done`);
  }

  if (iv.missing || phase === "loading") return <InlineLoading label={t("waitingInterviewer")} />;

  if (phase === "elsewhere") {
    return (
      <div className="mx-auto flex max-w-xl flex-col gap-4 pt-6">
        <Alert tone="warning" title={t("elsewhereTitle")}>
          {t("elsewhereBody")}
        </Alert>
        <Button className="self-start" onClick={() => void iv.takeOver()}>
          {t("elsewhereUse")}
        </Button>
      </div>
    );
  }
  if (phase === "failed") {
    return (
      <div className="mx-auto flex max-w-xl flex-col gap-4 pt-6">
        <Alert tone="danger" title={t("failedTitle")}>
          {t("failedBody")}
        </Alert>
        <Button className="self-start" onClick={() => window.location.reload()}>
          <RefreshCw aria-hidden /> {t("reload")}
        </Button>
      </div>
    );
  }

  const remaining = current ? current.limitSec - (now - current.askedAt) / 1000 : 0;
  const waitedLong = messages.length === 0 && phase !== "ended";
  return (
    <div className="mx-auto flex max-w-2xl flex-col gap-4 pb-4">
      <div className="interview-head flex flex-col gap-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h1 className="text-lg font-bold">
            {current ? t("questionOf", { i: f.digits(current.index), n: f.digits(current.total) }) : t("title")}
          </h1>
          {current ? (
            <span className="tabular flex items-center gap-1 text-sm text-muted" aria-hidden={remaining < 0}>
              {remaining >= 0 && <Timer size={15} aria-hidden />}
              {remaining >= 0 ? t("timeLeft", { time: f.digits(clock(remaining)) }) : null}
            </span>
          ) : null}
        </div>
        {current ? (
          <Progress
            value={((current.index - 1) / current.total) * 100}
            aria-label={t("questionOf", { i: f.digits(current.index), n: f.digits(current.total) })}
            size="sm"
          />
        ) : null}
        {current && remaining < 0 ? <p className="text-xs text-muted">{t("timeOver")}</p> : null}
        <ul className="flex flex-wrap gap-2 text-xs text-muted">
          <li>
            <VideoOff size={14} aria-hidden />
            {t("noCamera")}
          </li>
          {livekit && allowed ? <li>{livekit.recording ? t("recordingRoom") : t("noRecordingRoom")}</li> : null}
          {voice && !livekit ? (
            <li>{joined?.recording ? (recordingOn ? t("recordingOn") : t("recordingIdle")) : t("recordingOff")}</li>
          ) : null}
        </ul>
      </div>

      {livekit ? (
        <div className="sticky top-14 z-10 flex flex-wrap items-center gap-3 border-b border-line bg-bg py-2">
          <p role="status" className="min-w-0 flex-1 text-sm text-muted" data-testid="media-state">
            {!allowed
              ? t("mediaFailed")
              : mediaState === "connected"
                ? t(micMuted ? "mediaMuted" : "mediaConnected")
                : mediaState === "reconnecting"
                  ? t("mediaReconnecting")
                  : mediaState === "disconnected"
                    ? t("mediaOff")
                    : t("mediaConnecting")}
          </p>
          {allowed && mediaState === "connected" ? (
            <Button
              type="button"
              variant="outline"
              className="min-h-11"
              aria-pressed={micMuted}
              disabled={muting}
              onClick={() => void toggleMute()}
            >
              {micMuted ? <MicOff aria-hidden /> : <Mic aria-hidden />} {micMuted ? t("unmute") : t("mute")}
            </Button>
          ) : null}
        </div>
      ) : null}
      {iv.offline ? <Alert tone="warning">{t("offline")}</Alert> : null}
      {phase === "reconnecting" ? <Alert tone="info">{t("reconnecting")}</Alert> : null}

      <ol
        ref={log}
        role="log"
        aria-live="polite"
        aria-label={t("log")}
        className="flex flex-col gap-3"
        data-testid="log"
      >
        {messages.map((m) => (
          <li key={m.id}>
            <Bubble m={m} />
          </li>
        ))}
        {waitedLong ? (
          <li>
            <InlineLoading label={t("waitingInterviewer")} />
          </li>
        ) : null}
      </ol>

      {phase === "live" && joined && current && iv.coding?.includes(current.id) && (
        <CodeWorkbench
          key={current.id}
          joined={joined}
          question={current.id}
          remaining={6000 - iv.draft.length - (iv.draft ? 2 : 0)}
          onInsert={(code) => iv.setDraft((draft) => (draft ? draft + "\n\n" + code : code))}
        />
      )}

      {phase === "ended" ? (
        <Card tone="flow">
          <CardContent className="flex flex-col gap-3 p-5">
            <h2 className="font-bold">{t("closingTitle")}</h2>
            <Button className="self-start" onClick={() => router.push(`/r/${token}/done`)}>
              <Play aria-hidden /> {t("closingGo")}
            </Button>
          </CardContent>
        </Card>
      ) : onBreak ? (
        <Card>
          <CardContent className="flex flex-col gap-3 p-5">
            <h2 className="font-bold">{t("breakTitle")}</h2>
            <p className="text-sm text-muted">{t("breakBody")}</p>
            <Button className="self-start" onClick={() => void quick("continue")} data-testid="continue">
              <ArrowRight aria-hidden className="rtl:rotate-180" /> {t("continue")}
            </Button>
          </CardContent>
        </Card>
      ) : (
        <form
          className="-mx-4 flex flex-col gap-3 border-t border-line bg-bg px-4 pb-3 pt-3 sm:mx-0 sm:border-0 sm:px-0"
          onSubmit={(event) => {
            event.preventDefault();
            void submit();
          }}
        >
          <label htmlFor="answer" className="text-sm font-semibold">
            {t("yourAnswer")}
          </label>
          <Textarea
            id="answer"
            dir="auto"
            rows={4}
            maxLength={6000}
            readOnly={sending}
            value={iv.draft}
            onChange={(e) => iv.setDraft(e.target.value)}
            placeholder={t("placeholder")}
            onKeyDown={(e) => {
              if ((e.metaKey || e.ctrlKey) && e.key === "Enter") void submit();
            }}
            data-testid="answer"
          />
          {interim ? (
            <p aria-hidden className="text-sm text-muted">
              {interim}
            </p>
          ) : null}
          {usedAsr ? (
            <p className="flex items-center gap-1 text-xs text-muted">
              <Badge tone="outline">{t("browserMade")}</Badge> {t("asrLabel")}
            </p>
          ) : null}
          {asrNote ? <Alert tone="warning">{asrNote}</Alert> : null}
          {sendError ? <Alert tone="danger">{sendError}</Alert> : null}
          <div className="flex flex-wrap items-center gap-2">
            <Button type="submit" loading={sending} disabled={!iv.draft.trim()} data-testid="send">
              <Send aria-hidden /> {t("send")}
            </Button>
            {ready && (!livekit || mediaState === "disconnected") ? (
              canRecognise ? (
                <Button
                  type="button"
                  variant={listening ? "danger" : "outline"}
                  disabled={opening || sending}
                  onClick={() => (listening ? stopListening() : void startListening())}
                  aria-pressed={listening}
                >
                  {listening ? <MicOff aria-hidden /> : <Mic aria-hidden />}
                  {listening ? t("stopSpeaking") : t("speak")}
                </Button>
              ) : (
                <span className="text-xs text-muted">{t("asrNo")}</span>
              )
            ) : null}
            {livekit && mediaState === "connected" ? (
              <Button
                type="button"
                variant="outline"
                onClick={() => void media.current?.answerDone().catch(() => setAsrNote(t("finishFailed")))}
                data-testid="answer-done"
              >
                <Check aria-hidden /> {t("answerFinished")}
              </Button>
            ) : null}
            <Button type="button" variant="ghost" disabled={sending} onClick={() => void quick("repeat")}>
              <Repeat2 aria-hidden /> {t("repeat")}
            </Button>
            <Button type="button" variant="ghost" disabled={sending} onClick={() => void quick("skip")}>
              <SkipForward aria-hidden /> {t("skip")}
            </Button>
            <span className="ms-auto text-xs text-muted">{t("chars", { n: f.digits(iv.draft.length) })}</span>
          </div>
          {listening ? (
            <p role="status" className="text-sm text-product-fg">
              {t("listening")}
            </p>
          ) : null}
          {voice ? (
            <SwitchField
              label={
                <span className="flex items-center gap-1">
                  <Volume2 aria-hidden className="size-4" /> {t("readAloud")}
                </span>
              }
              description={t("readAloudNote")}
              checked={readAloud}
              onCheckedChange={(v) => {
                setReadAloud(v);
                if (!v) stopSpeaking();
              }}
            />
          ) : null}
        </form>
      )}

      {phase !== "ended" ? (
        <div className="flex">
          <ConfirmDialog
            open={confirmEnd}
            onOpenChange={setConfirmEnd}
            trigger={
              <Button variant="ghost" size="sm" className="text-muted" data-testid="end">
                <Check aria-hidden /> {t("end")}
              </Button>
            }
            title={t("endAsk")}
            description={t("endBody")}
            confirmLabel={t("endYes")}
            cancelLabel={t("endNo")}
            tone="danger"
            loading={ending}
            onConfirm={finish}
          />
        </div>
      ) : null}
    </div>
  );
}

function Bubble({ m }: { m: Message }) {
  const t = useTranslations("room");
  const shell = useTranslations("shell");
  if (m.role === "disclosure") {
    return (
      <Card tone="flow" data-testid="disclosure-message">
        <CardContent className="flex flex-col gap-2 p-4">
          <p className="flex items-center gap-2 text-sm font-bold">
            <Bot aria-hidden className="size-4 text-ai-fg" /> {m.badge ?? shell("ai")}
          </p>
          <p className="whitespace-pre-line leading-8">{m.text}</p>
        </CardContent>
      </Card>
    );
  }
  if (m.speaker === "candidate") {
    return (
      <div className="flex flex-col items-end gap-1">
        <span className="text-xs text-muted">{t("you")}</span>
        <p
          className="max-w-[85%] whitespace-pre-wrap rounded-card bg-product-soft px-4 py-3 leading-8 text-product-fg"
          dir="auto"
        >
          {m.text}
        </p>
      </div>
    );
  }
  const notice = m.role === "notice" || m.role === "break";
  return (
    <div className="flex flex-col items-start gap-1">
      <span className="flex items-center gap-1 text-xs text-muted">
        <Bot aria-hidden className="size-3.5" /> {t("ai")} · {m.badge ?? shell("ai")}
        {m.notice === "not_human" ? <Badge tone="ai">{t("notHuman")}</Badge> : null}
      </span>
      <p
        className={`max-w-[90%] whitespace-pre-wrap rounded-card border border-line bg-surface px-4 py-3 leading-8 ${notice ? "text-muted" : ""}`}
        dir="auto"
      >
        {m.text}
      </p>
    </div>
  );
}
