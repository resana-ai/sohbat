"use client";

import { AudioLines, CheckCircle2, Keyboard, Mic, RefreshCw, Square, Wifi, WifiOff } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { useEffect, useRef, useState } from "react";
import { Button } from "@resana/ui/button";
import { Card, CardContent } from "@resana/ui/card";
import { call } from "@/lib/api";
import { formatter } from "@/lib/format";
import { testMicrophone } from "@/lib/netcheck";
import { RoomSignal } from "./room-signal";

type Limits = {
  text_always_available: true;
  max_answer_characters: number;
  max_recording_bytes: number;
  slow_round_trip_ms: number;
  low_downlink_kbps: number;
};
type Readiness = "idle" | "waiting" | "failed" | { ms: number; slow: boolean; limits: Limits };
type Microphone = "idle" | "testing" | "quiet" | "heard";

async function connectionCheck(signal: AbortSignal) {
  const samples: number[] = [];
  let limits: Limits | undefined;
  for (let attempt = 0; attempt < 3; attempt++) {
    const start = performance.now();
    limits = await call<Limits>("/public/room-preparation", {
      cache: "no-store",
      credentials: "omit",
      referrerPolicy: "no-referrer",
      signal,
    });
    samples.push(performance.now() - start);
    if (
      !limits?.text_always_available ||
      ![
        limits.slow_round_trip_ms,
        limits.low_downlink_kbps,
        limits.max_answer_characters,
        limits.max_recording_bytes,
      ].every((value) => Number.isSafeInteger(value) && value > 0)
    )
      throw new Error("Unexpected room policy");
  }
  if (!limits) throw new Error("No room policy");
  const ms = Math.round(samples.sort((a, b) => a - b)[1]!);
  const link = (navigator as Navigator & { connection?: { downlink?: number } }).connection;
  const kbps = (link?.downlink ?? 0) * 1000;
  return { ms, slow: ms > limits.slow_round_trip_ms || (kbps > 0 && kbps < limits.low_downlink_kbps), limits };
}

export function Preparation() {
  const t = useTranslations("preparation");
  const c = useTranslations("check");
  const format = formatter(useLocale());
  const [status, setStatus] = useState<Readiness>("idle");
  const [mic, setMic] = useState<Microphone>("idle");
  const [level, setLevel] = useState(0);
  const net = useRef<AbortController | null>(null);
  const audio = useRef<AbortController | null>(null);
  useEffect(
    () => () => {
      net.current?.abort();
      audio.current?.abort();
    },
    [],
  );

  async function checkConnection() {
    if (net.current) return;
    const operation = new AbortController();
    net.current = operation;
    setStatus("waiting");
    const timer = window.setTimeout(() => {
      if (!operation.signal.aborted) {
        operation.abort();
        setStatus("failed");
        net.current = null;
      }
    }, 9000);
    try {
      const result = await connectionCheck(operation.signal);
      if (!operation.signal.aborted) setStatus(result);
    } catch {
      if (!operation.signal.aborted) setStatus("failed");
    } finally {
      window.clearTimeout(timer);
      if (net.current === operation) net.current = null;
    }
  }
  async function checkMic() {
    if (audio.current) {
      audio.current.abort();
      audio.current = null;
      setMic("idle");
      setLevel(0);
      return;
    }
    const operation = new AbortController();
    audio.current = operation;
    setMic("testing");
    try {
      const heard = await testMicrophone(
        (value) => {
          if (!operation.signal.aborted) setLevel(value);
        },
        3000,
        operation.signal,
      );
      if (!operation.signal.aborted) setMic(heard ? "heard" : "quiet");
    } catch {
      if (!operation.signal.aborted) setMic("quiet");
    } finally {
      if (audio.current === operation) audio.current = null;
    }
  }

  const result = typeof status === "object" ? status : null;
  return (
    <Card>
      <CardContent className="space-y-5 p-5">
        <header className="flex flex-col-reverse items-start gap-4 sm:flex-row sm:gap-7">
          <div>
            <h2 className="text-lg font-bold">{t("title")}</h2>
            <p className="mt-2 text-sm leading-6 text-muted">{t("intro")}</p>
          </div>
          <RoomSignal level={mic === "testing" ? level : null} pending={status === "waiting" && mic !== "testing"} />
        </header>
        <section className="border-t border-line pt-4" aria-labelledby="readiness-network">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <h3 id="readiness-network" className="flex items-center gap-2 font-semibold">
              {status === "failed" ? <WifiOff size={19} aria-hidden /> : <Wifi size={19} aria-hidden />}
              {c("network")}
            </h3>
            <Button type="button" variant="outline" disabled={status === "waiting"} onClick={checkConnection}>
              {status === "idle" ? (
                <Wifi aria-hidden />
              ) : (
                <RefreshCw aria-hidden className={status === "waiting" ? "motion-safe:animate-spin" : ""} />
              )}
              {status === "idle" ? t("test") : status === "waiting" ? t("checking") : t("retry")}
            </Button>
          </div>
          <div role="status" className="mt-2 space-y-1 text-sm leading-6">
            {status === "idle" && <p className="text-muted">{t("method")}</p>}
            {status === "failed" && <p>{t("unreachable")}</p>}
            {result && (
              <>
                <p>{result.slow ? t("slow") : t("steady")}</p>
                <p className="text-muted">{t("median", { ms: format.digits(result.ms) })}</p>
              </>
            )}
          </div>
        </section>
        <section className="border-t border-line pt-4" aria-labelledby="readiness-mic">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <h3 id="readiness-mic" className="flex items-center gap-2 font-semibold">
              <AudioLines size={19} aria-hidden />
              {c("mic")}
            </h3>
            <Button type="button" variant="outline" onClick={checkMic}>
              {mic === "testing" ? <Square aria-hidden /> : <Mic aria-hidden />}
              {mic === "testing" ? t("stop") : mic === "idle" ? c("micTest") : c("micRetry")}
            </Button>
          </div>
          <p className="mt-2 text-sm leading-6 text-muted">{t("audio")}</p>
          {mic === "testing" && (
            <meter min="0" max="1" value={level} className="mt-2 h-3 w-full" aria-label={t("level")} />
          )}
          <div role="status" className="text-sm leading-6">
            {mic === "testing" && <p>{t("say")}</p>}
            {mic === "heard" && (
              <p className="mt-1 flex items-center gap-2">
                <CheckCircle2 aria-hidden size={17} />
                {c("micOk")}
              </p>
            )}
            {mic === "quiet" && <p className="mt-1">{c("micRecovery")}</p>}
          </div>
        </section>
        <div className="flex items-start gap-3 rounded-xl border border-line bg-bg p-4 text-sm leading-6">
          <Keyboard className="mt-0.5 shrink-0" size={20} aria-hidden />
          <div>
            <p className="font-semibold">{t("text")}</p>
            {result && (
              <p className="mt-1 text-muted">
                {t("limits", {
                  chars: format.digits(result.limits.max_answer_characters),
                  size: format.digits(Math.floor(result.limits.max_recording_bytes / 1048576)),
                })}
              </p>
            )}
          </div>
        </div>
      </CardContent>
    </Card>
  );
}
