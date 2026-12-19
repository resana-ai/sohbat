"use client";

import { Alert } from "@resana/ui/alert";
import { Button } from "@resana/ui/button";
import { Card, CardContent } from "@resana/ui/card";
import { InlineLoading } from "@resana/ui/loading";
import { RadioGroup } from "@resana/ui/radio-group";
import { AlertTriangle, ArrowLeft, CheckCircle2, Mic, VideoOff, Wifi } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { useCallback, useEffect, useRef, useState } from "react";
import { asProblem, ProblemView } from "@/components/problem-view";
import { useRouter } from "@/i18n/navigation";
import { ApiProblem, call, deviceId, type Joined, loadPrefs, type Problem, problemSlug, saveSession } from "@/lib/api";
import { formatter } from "@/lib/format";
import { cameraBlocked, measureNetwork, probeUdp, testMicrophone } from "@/lib/netcheck";
import { FINISHED, type Mode, type RoomView } from "@/lib/room-types";
import { speechRecognitionAvailable, speechSynthesisAvailable } from "@/lib/speech";

interface Suggestion {
  recommended_mode: Mode;
  net_profile: string;
  allowed_modes: Mode[];
}

type Net =
  | { state: "measuring" }
  | { state: "done"; rtt: number | null; downlink: number | null; low: boolean; udp: boolean | null };
type Mic = "untested" | "testing" | "ok" | "no";

const PAGES: Record<Mode, string> = { voice: "live", audio_low: "live", text: "text", async: "async" };

/** The 20-second pre-check: a suggestion about the mode, never a forced one (spec §3). */
export function Check({ token }: { token: string }) {
  const t = useTranslations("check");
  const locale = useLocale();
  const f = formatter(locale);
  const router = useRouter();
  const [view, setView] = useState<RoomView | null>(null);
  const [problem, setProblem] = useState<Problem | null>(null);
  const [net, setNet] = useState<Net>({ state: "measuring" });
  const test = useRef<AbortController | null>(null);
  const [cameraOff, setCameraOff] = useState<boolean | null>(null);
  const [mic, setMic] = useState<Mic>("untested");
  const [level, setLevel] = useState(0);
  const [suggestion, setSuggestion] = useState<Suggestion | null>(null);
  const [mode, setMode] = useState<Mode>("text");
  const [round, setRound] = useState(0); // "Try again" asks the server again
  const [starting, setStarting] = useState(false);
  const [startError, setStartError] = useState<Problem | null>(null);
  const recognition = typeof window !== "undefined" && speechRecognitionAvailable();
  const synthesis = typeof window !== "undefined" && speechSynthesisAvailable();

  const suggest = useCallback(
    async (nextMic: Mic, measured: { rtt: number | null; downlink: number | null }, udp: boolean | null = null) => {
      try {
        const answer = await call<Suggestion>(`/room/${token}/network-check`, {
          method: "POST",
          json: {
            microphone: nextMic !== "no",
            downlink_kbps: measured.downlink,
            rtt_ms: measured.rtt,
            udp,
            speech_recognition: recognition,
            speech_synthesis: synthesis,
            browser: navigator.userAgent.slice(0, 120),
          },
        });
        setSuggestion(answer);
        setMode(loadPrefs(token).textMode ? "text" : answer.recommended_mode);
      } catch (error) {
        setProblem(asProblem(error));
      }
    },
    [token, recognition, synthesis],
  );

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const room = await call<RoomView>(`/room/${token}`);
        if (cancelled) return;
        if (room.status === "withdrawn") return router.replace(`/r/${token}`);
        if (FINISHED.includes(room.status)) return router.replace(`/r/${token}/done`);
        if (!room.consents.disclosure_confirmed) return router.replace(`/r/${token}`);
        setView(room);
        setCameraOff(cameraBlocked());
        const measured = await measureNetwork();
        if (cancelled) return;
        const low = (measured.downlink !== null && measured.downlink < 128) || (measured.rtt ?? 0) > 600;
        const udp = await probeUdp();
        if (cancelled) return;
        setNet({ state: "done", rtt: measured.rtt, downlink: measured.downlink, low, udp });
        await suggest("untested", measured, udp);
      } catch (error) {
        if (!cancelled) setProblem(asProblem(error));
      }
    })();
    return () => {
      cancelled = true;
      test.current?.abort();
    };
  }, [token, router, suggest, round]);

  async function runMic() {
    const controller = new AbortController();
    test.current?.abort();
    test.current = controller;
    setMic("testing");
    const ok = await testMicrophone(setLevel, 3000, controller.signal);
    if (controller.signal.aborted) return;
    const next: Mic = ok ? "ok" : "no";
    if (net.state === "done") await suggest(next, net, net.udp);
    if (!controller.signal.aborted) setMic(next);
  }

  async function start() {
    if (!view?.consents.disclosure_confirmed || starting || mic === "testing") return;
    setStarting(true);
    setStartError(null);
    try {
      const joined = await call<Joined>(`/room/${token}/join`, {
        method: "POST",
        json: { device_id: deviceId(), mode, net_profile: suggestion?.net_profile ?? null },
      });
      saveSession(token, joined);
      const destination = PAGES[joined.mode as Mode] ?? PAGES[mode];
      router.push(`/r/${token}/${destination}`);
    } catch (error) {
      setStartError(asProblem(error));
      setStarting(false);
    }
  }

  if (problem)
    return (
      <ProblemView
        problem={problem}
        onRetry={() => {
          setProblem(null);
          setRound((n) => n + 1);
        }}
      />
    );
  if (!view || !suggestion) return <InlineLoading label={t("intro")} />;

  const modes = (suggestion.allowed_modes.length ? suggestion.allowed_modes : view.modes).filter((m) => {
    if (loadPrefs(token).textMode) return m === "text";
    return true;
  });
  const startMessage = startError
    ? problemSlug(startError) === "media-capacity"
      ? t("capacity")
      : problemSlug(startError) === "resume-limit-reached"
        ? t("resumeLimit")
        : problemSlug(startError) === "disclosure-not-confirmed"
          ? t("disclosureFirst")
          : t("failed")
    : null;
  const voiceish = mode === "voice" || mode === "audio_low";

  return (
    <div className="mx-auto flex max-w-2xl flex-col gap-6">
      <header>
        <h1 className="text-2xl font-bold">{t("title")}</h1>
        <p className="mt-2 text-muted">{t("intro")}</p>
      </header>

      <Card>
        <CardContent className="flex flex-col gap-4 p-5">
          <Row
            icon={<Wifi aria-hidden className="size-5" />}
            title={t("network")}
            ok={net.state === "done" && (net.rtt !== null || net.downlink !== null) ? !net.low : null}
          >
            {net.state === "measuring" ? (
              <InlineLoading label={t("network")} />
            ) : (
              <>
                {net.low
                  ? t("networkLow")
                  : net.rtt === null && net.downlink === null
                    ? t("networkUnknown")
                    : t("networkGood")}
                {net.rtt !== null ? (
                  <span className="ms-2 text-muted">{t("networkValue", { ms: f.digits(net.rtt) })}</span>
                ) : null}
              </>
            )}
          </Row>

          <Row icon={<Mic aria-hidden className="size-5" />} title={t("mic")} ok={mic === "ok" ? true : null}>
            <div className="flex flex-col gap-2">
              <span role="status">
                {mic === "ok"
                  ? t("micOk")
                  : mic === "no"
                    ? t("micNo")
                    : mic === "testing"
                      ? t("micTesting")
                      : t("micSkipped")}
              </span>
              {mic === "no" ? <Alert tone="warning">{t("micRecovery")}</Alert> : null}
              {mic === "testing" ? (
                <div
                  role="meter"
                  aria-label={t("mic")}
                  aria-valuemin={0}
                  aria-valuemax={100}
                  aria-valuenow={Math.round(level * 100)}
                  className="h-2 w-full max-w-xs overflow-hidden rounded-full bg-surface-2"
                >
                  <div
                    className="h-full bg-product-strong transition-[width]"
                    style={{ width: `${Math.round(level * 100)}%` }}
                  />
                </div>
              ) : null}
              <Button
                size="sm"
                variant="outline"
                className="min-h-11 self-start"
                onClick={() => void runMic()}
                disabled={mic === "testing" || starting}
              >
                <Mic aria-hidden /> {mic === "no" ? t("micRetry") : t("micTest")}
              </Button>
              <span className="text-xs text-muted">{t("micNote")}</span>
            </div>
          </Row>

          <Row
            icon={<VideoOff aria-hidden className="size-5" />}
            title={t("camera")}
            ok={cameraOff === true ? true : null}
          >
            {cameraOff ? t("cameraBlocked") : t("cameraUnused")}
          </Row>

          <Row icon={<Mic aria-hidden className="size-5" />} title={t("speech")} ok={recognition}>
            <div className="flex flex-col gap-1">
              <span>{recognition ? t("speechYes") : t("speechNo")}</span>
              <span className="text-xs text-muted">{t("speechNote")}</span>
            </div>
          </Row>
        </CardContent>
      </Card>

      <section className="flex flex-col gap-3" aria-labelledby="mode-title">
        <h2 id="mode-title" className="text-lg font-bold">
          {t("chooseMode")}
        </h2>
        <RadioGroup
          variant="cards"
          value={mode}
          onValueChange={(v) => setMode(v as Mode)}
          aria-labelledby="mode-title"
          options={modes.map((m) => ({
            value: m,
            label: (
              <span className="flex items-center gap-2">
                {t(`mode_${m}` as never)}
                {m === suggestion.recommended_mode ? (
                  <span className="rounded-md bg-product-soft px-1.5 text-xs text-product-fg">{t("recommended")}</span>
                ) : null}
              </span>
            ),
            description: t(`mode_${m}Hint` as never),
          }))}
        />
        {voiceish ? <Alert tone="info">{t("browserVoice")}</Alert> : null}
      </section>

      {startMessage ? <Alert tone="danger">{startMessage}</Alert> : null}

      <div className="flex flex-wrap gap-3">
        <Button
          size="lg"
          disabled={mic === "testing" || starting}
          loading={starting}
          onClick={() => void start()}
          data-testid="start"
        >
          {starting ? t("starting") : t("start")}
        </Button>
        <Button variant="ghost" onClick={() => router.push(`/r/${token}`)}>
          <ArrowLeft aria-hidden className="rtl:rotate-180" /> {t("back")}
        </Button>
      </div>
    </div>
  );
}

function Row({
  icon,
  title,
  ok,
  children,
}: {
  icon: React.ReactNode;
  title: string;
  ok: boolean | null;
  children: React.ReactNode;
}) {
  return (
    <div className="flex items-start gap-3">
      <span className="mt-0.5 text-muted">{icon}</span>
      <div className="min-w-0 flex-1">
        <p className="font-semibold">{title}</p>
        <div className="text-sm">{children}</div>
      </div>
      {ok === true ? <CheckCircle2 aria-hidden className="mt-0.5 size-5 text-success-fg" /> : null}
      {ok === false ? <AlertTriangle aria-hidden className="mt-0.5 size-5 text-warning-fg" /> : null}
    </div>
  );
}

export type { ApiProblem };
