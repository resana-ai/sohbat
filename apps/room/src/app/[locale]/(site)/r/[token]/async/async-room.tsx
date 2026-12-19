"use client";

import { Alert } from "@resana/ui/alert";
import { Badge } from "@resana/ui/badge";
import { Button } from "@resana/ui/button";
import { Card, CardContent } from "@resana/ui/card";
import { ConfirmDialog } from "@resana/ui/dialog";
import { Textarea } from "@resana/ui/input";
import { InlineLoading } from "@resana/ui/loading";
import { Progress } from "@resana/ui/progress";
import { Check, CheckCircle2, Circle, Mic, Save, Square } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { useEffect, useRef, useState } from "react";
import { asProblem, ProblemView } from "@/components/problem-view";
import { useRouter } from "@/i18n/navigation";
import { ApiProblem, call, type Joined, loadSession, type Problem, problemSlug, uploadBlob } from "@/lib/api";
import { formatter } from "@/lib/format";
import { AnswerRecorder } from "@/lib/recorder";
import { collect, type Recognition, recognitionCtor, speechLang } from "@/lib/speech";

interface Question {
  id: string;
  order: number;
  text_fa: string;
  text_en: string;
  time_limit_sec: number;
  answered: boolean;
}
interface State {
  language: string;
  recording: boolean;
  questions: Question[] | null;
  status: string;
}

const loadState = (joined: Joined) =>
  call<State>(`/sessions/${joined.session_id}/state`, { bearer: joined.session_token });

type Upload = { sent: number; total: number; failed: boolean; done: boolean };

/** Asynchronous mode: every question at once; each answer is saved when sent, its audio uploads in pieces. */
export function AsyncRoom({ token }: { token: string }) {
  const t = useTranslations("async");
  const room = useTranslations("room");
  const locale = useLocale();
  const f = formatter(locale);
  const router = useRouter();
  const [joined, setJoined] = useState<Joined | null | undefined>(undefined);
  const [state, setState] = useState<State | null>(null);
  const [openingError, setOpeningError] = useState<Problem | null>(null);
  const [attempt, setAttempt] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const [uploads, setUploads] = useState<Record<string, Upload>>({});
  const [activeMic, setActiveMic] = useState<string | null>(null);
  const [ending, setEnding] = useState(false);
  const [confirmEnd, setConfirmEnd] = useState(false);

  useEffect(() => {
    void Promise.resolve().then(() => setJoined(loadSession(token)));
  }, [token]);
  useEffect(() => {
    if (joined === null) router.replace(`/r/${token}/check`);
  }, [joined, router, token]);

  const refresh = async () => {
    if (!joined) return;
    try {
      const next = await loadState(joined);
      if (state?.recording && !next.recording) {
        setActiveMic(null);
        setUploads({});
      }
      setState(next);
      return next;
    } catch (e) {
      setError(asProblem(e).title);
    }
  };

  useEffect(() => {
    if (!joined) return;
    let active = true;
    loadState(joined).then(
      (next) => {
        if (active) setState(next);
      },
      (e: unknown) => {
        if (active) setOpeningError(asProblem(e));
      },
    );
    return () => {
      active = false;
    };
  }, [joined, attempt]);

  if (openingError)
    return (
      <ProblemView
        problem={openingError}
        onRetry={() => {
          setOpeningError(null);
          setAttempt((n) => n + 1);
        }}
      />
    );
  if (!joined || !state) return <InlineLoading label={room("waitingInterviewer")} />;
  const questions = state.questions ?? [];
  const answered = questions.filter((q) => q.answered).length;
  const uploading = Object.values(uploads).some((u) => !u.done && !u.failed);

  async function finish() {
    if (!joined) return;
    setEnding(true);
    try {
      await call(`/sessions/${joined.session_id}/end`, {
        method: "POST",
        bearer: joined.session_token,
        json: { reason: "stop" },
      });
      router.push(`/r/${token}/done`);
    } catch (e) {
      if (e instanceof ApiProblem && problemSlug(e.problem) === "session-already-completed")
        return router.push(`/r/${token}/done`);
      setError(
        e instanceof ApiProblem && problemSlug(e.problem) === "upload-incomplete"
          ? t("pendingUploads")
          : asProblem(e).title,
      );
      setEnding(false);
      setConfirmEnd(false);
    }
  }

  return (
    <div className="mx-auto flex max-w-2xl flex-col gap-6">
      <header className="flex flex-col gap-2">
        <h1 className="text-2xl font-bold">{t("title")}</h1>
        <p className="text-muted">{t("intro")}</p>
        <Progress
          value={questions.length ? (answered / questions.length) * 100 : 0}
          label={t("progress", { n: f.digits(answered), total: f.digits(questions.length) })}
          size="sm"
        />
      </header>

      {error ? <Alert tone="danger">{error}</Alert> : null}
      <Alert tone="info">{t(state.recording && joined.recording ? "recordSupplement" : "recordNeedsConsent")}</Alert>

      <ol className="flex flex-col gap-4">
        {questions.map((q) => (
          <li key={q.id}>
            <QuestionCard
              q={q}
              language={state.language}
              joined={joined}
              canRecord={state.recording && joined.recording}
              micBusy={activeMic !== null && activeMic !== q.id}
              setActiveMic={setActiveMic}
              upload={uploads[q.id]}
              onSaved={refresh}
              onUpload={(u) => setUploads((all) => ({ ...all, [q.id]: u }))}
              onError={setError}
            />
          </li>
        ))}
      </ol>

      <div className="flex flex-col gap-2">
        {answered < questions.length ? <p className="text-sm text-muted">{t("finishPartial")}</p> : null}
        <ConfirmDialog
          open={confirmEnd}
          onOpenChange={setConfirmEnd}
          trigger={
            <Button
              className="self-start"
              disabled={uploading || answered === 0 || activeMic !== null}
              data-testid="finish"
            >
              <Check aria-hidden /> {t("finish")}
            </Button>
          }
          title={room("endAsk")}
          description={answered < questions.length ? t("finishPartial") : room("endBody")}
          confirmLabel={room("endYes")}
          cancelLabel={room("endNo")}
          loading={ending}
          onConfirm={finish}
        />
      </div>
    </div>
  );
}

function QuestionCard({
  q,
  language,
  joined,
  canRecord,
  micBusy,
  setActiveMic,
  upload,
  onSaved,
  onUpload,
  onError,
}: {
  q: Question;
  language: string;
  joined: Joined;
  canRecord: boolean;
  micBusy: boolean;
  setActiveMic: (id: string | null) => void;
  upload: Upload | undefined;
  onSaved: () => Promise<State | undefined>;
  onUpload: (u: Upload) => void;
  onError: (message: string | null) => void;
}) {
  const t = useTranslations("async");
  const room = useTranslations("room");
  const invite = useTranslations("invite");
  const f = formatter(useLocale());
  const [text, setText] = useState("");
  const [saving, setSaving] = useState(false);
  const [recording, setRecording] = useState(false);
  const [changingMic, setChangingMic] = useState(false);
  const [clip, setClip] = useState<{ blob: Blob; durationMs: number } | null>(null);
  const [dictating, setDictating] = useState(false);
  const [viaSpeech, setViaSpeech] = useState(false);
  const [receipt, setReceipt] = useState<{ upload_id: string | null } | null>(null);
  const [needsRefresh, setNeedsRefresh] = useState(false);
  const transfer = useRef<AbortController | null>(null);
  const recorder = useRef<AnswerRecorder | null>(null);
  const recognition = useRef<Recognition | null>(null);
  const body = language === "en" && q.text_en ? q.text_en : q.text_fa;

  useEffect(
    () => () => {
      const r = recognition.current;
      recognition.current = null;
      r?.abort();
      transfer.current?.abort();
      recorder.current?.discard();
      recorder.current = null;
    },
    [],
  );

  // Clear just the recording on consent withdrawal. Keep the typed draft.
  if (!canRecord && (changingMic || recording || clip)) {
    setRecording(false);
    setChangingMic(false);
    setClip(null);
  }

  useEffect(() => {
    if (canRecord) return;
    transfer.current?.abort();
    transfer.current = null;
    recorder.current?.discard();
    recorder.current = null;
  }, [canRecord]);

  async function toggleRecord() {
    if (!canRecord || changingMic || micBusy || dictating || saving) return;
    const current = (recorder.current ??= new AnswerRecorder());
    setChangingMic(true);
    setActiveMic(q.id);
    try {
      if (recording) {
        const result = await current.finish();
        if (recorder.current !== current) return;
        setRecording(false);
        setActiveMic(null);
        setClip(result);
        if (!result) onError(t("recordFailed"));
      } else {
        const ok = await current.begin();
        if (recorder.current !== current) return;
        setRecording(ok);
        if (ok) {
          setClip(null);
          onError(null);
        } else {
          setActiveMic(null);
          onError(room("asrDenied"));
        }
      }
    } finally {
      if (recorder.current === current) setChangingMic(false);
    }
  }

  function dictate() {
    const Ctor = recognitionCtor();
    if (!Ctor) return onError(room("asrNo"));
    if (dictating) {
      recognition.current?.stop();
      return;
    }
    const r = new Ctor();
    r.lang = speechLang(language);
    r.continuous = true;
    r.interimResults = false;
    r.onresult = (event) => {
      if (recognition.current !== r) return;
      const got = collect(event);
      if (got.final) {
        setText((d) => `${d}${d && !d.endsWith(" ") ? " " : ""}${got.final.trim()}`);
        setViaSpeech(true);
      }
    };
    const done = () => {
      if (recognition.current !== r) return;
      recognition.current = null;
      setDictating(false);
      setActiveMic(null);
    };
    r.onerror = (event) => {
      if (recognition.current !== r) return;
      done();
      onError(room(event.error === "not-allowed" ? "asrDenied" : "asrError"));
    };
    r.onend = done;
    recognition.current = r;
    setActiveMic(q.id);
    try {
      r.start();
      setDictating(true);
    } catch {
      done();
      onError(room("asrError"));
    }
  }

  async function save() {
    if (saving || !text.trim() || text.length > 6000) return;
    setSaving(true);
    onError(null);
    try {
      // A failed state read or upload must never submit the written answer a second time.
      const res =
        receipt ??
        (await call<{ upload_id: string | null }>(`/sessions/${joined.session_id}/async-answers`, {
          method: "POST",
          bearer: joined.session_token,
          json: {
            question_id: q.id,
            text: text.trim() || null,
            source: viaSpeech ? "browser_asr" : "text",
            bytes_total: clip && canRecord ? clip.blob.size : 0,
            content_type: clip?.blob.type || "audio/webm",
            duration_ms: clip?.durationMs ?? 0,
          },
        }));
      setReceipt(res);
      const latest = await onSaved();
      setNeedsRefresh(!latest);
      if (res.upload_id && clip && canRecord && latest?.recording) {
        const controller = new AbortController();
        transfer.current = controller;
        onUpload({ sent: 0, total: clip.blob.size, failed: false, done: false });
        void uploadBlob(
          res.upload_id,
          clip.blob,
          joined.session_token,
          (sent, total) => {
            if (controller.signal.aborted) return;
            onUpload({ sent, total, failed: false, done: sent >= total });
            if (sent >= total) setClip(null);
          },
          undefined,
          controller.signal,
        ).catch(() => {
          if (!controller.signal.aborted) onUpload({ sent: 0, total: clip.blob.size, failed: true, done: false });
        });
      }
    } catch (e) {
      onError(asProblem(e).title);
    } finally {
      setSaving(false);
    }
  }

  const pct = upload && upload.total ? Math.round((upload.sent / upload.total) * 100) : 0;
  return (
    <Card tone={q.answered ? "sunken" : "default"}>
      <CardContent className="flex flex-col gap-3 p-5">
        <div className="flex items-start justify-between gap-3">
          <h2 className="text-base font-bold">
            <span className="text-muted">{f.digits(q.order)}. </span>
            {body}
          </h2>
          <Badge tone={q.answered ? "success" : "neutral"}>
            {q.answered ? <CheckCircle2 aria-hidden /> : <Circle aria-hidden />}
            {q.answered ? t("answered") : t("unanswered")}
          </Badge>
        </div>
        {!q.answered ? (
          <>
            <Textarea
              dir="auto"
              rows={4}
              maxLength={6000}
              value={text}
              disabled={saving || Boolean(receipt)}
              onChange={(e) => setText(e.target.value)}
              placeholder={room("placeholder")}
              aria-label={room("yourAnswer")}
            />
            {text.length > 6000 ? <Alert tone="warning">{t("shortenAnswer")}</Alert> : null}
            {viaSpeech ? (
              <p className="text-xs text-muted">
                <Badge tone="outline">{room("browserMade")}</Badge> {room("asrLabel")}
              </p>
            ) : null}
            <div className="flex flex-wrap items-center gap-2">
              <Button
                onClick={() => void save()}
                loading={saving}
                disabled={
                  Boolean(receipt) || !text.trim() || text.length > 6000 || changingMic || recording || dictating
                }
              >
                <Save aria-hidden /> {t("saveAnswer")}
              </Button>
              <Button
                type="button"
                variant="outline"
                disabled={Boolean(receipt) || micBusy || changingMic || recording || saving}
                onClick={dictate}
              >
                <Mic aria-hidden /> {dictating ? room("stopSpeaking") : t("dictate")}
              </Button>
              {canRecord ? (
                <Button
                  type="button"
                  variant={recording ? "danger" : "outline"}
                  disabled={Boolean(receipt) || micBusy || changingMic || dictating || saving}
                  onClick={() => void toggleRecord()}
                  aria-pressed={recording}
                >
                  {recording ? <Square aria-hidden /> : <Mic aria-hidden />}
                  {recording ? t("recordStop") : t("recordAnswer")}
                </Button>
              ) : null}
            </div>
          </>
        ) : null}
        {upload ? (
          <p className="text-xs text-muted" role="status">
            {upload.failed ? t("uploadFailed") : upload.done ? t("uploaded") : t("uploading", { pct: f.digits(pct) })}
          </p>
        ) : null}
        {needsRefresh || (upload?.failed && canRecord && clip) ? (
          <Button type="button" variant="outline" loading={saving} onClick={() => void save()}>
            {invite("retry")}
          </Button>
        ) : null}
      </CardContent>
    </Card>
  );
}
