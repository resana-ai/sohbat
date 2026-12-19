"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { ApiProblem, call, deviceId, loadSession, problemSlug, saveSession, type Joined } from "./api";

export interface Message {
  id: string;
  speaker: "ai" | "candidate";
  role: string; // disclosure | question | probe | notice | break | closing | answer
  text: string;
  questionId?: string | null;
  index?: number;
  total?: number;
  limitSec?: number;
  slow?: boolean;
  badge?: string;
  audio?: string | null;
  notice?: string;
  spoken?: string;
}

export type Phase = "loading" | "waiting" | "live" | "reconnecting" | "ended" | "elsewhere" | "failed";

interface StateAnswer {
  status: string;
  cursor: string;
  conductor_alive: boolean;
  coding_questions?: string[];
  question: { id: string; order: number; total: number; time_limit_sec: number } | null;
  messages: { seq: number; speaker: string; kind: string; text: string; question_id: string | null }[];
  draft: { text?: string; question_id?: string | null } | null;
  language: string;
  accommodations: string[];
}
interface EventsAnswer {
  events: ({ id: string; type: string } & Record<string, unknown>)[];
  cursor: string;
}

/** One interview in the room: history after a drop, the interviewer's events, the candidate's turns. */
export function useInterview(token: string) {
  // the session token lives in this tab's storage, so it is read after the first render
  const [joined, setJoined] = useState<Joined | null | undefined>(undefined);
  useEffect(() => {
    void Promise.resolve().then(() => setJoined(loadSession(token)));
  }, [token]);
  const [messages, setMessages] = useState<Message[]>([]);
  const [phase, setPhase] = useState<Phase>("loading");
  const [current, setCurrent] = useState<{
    id: string;
    index: number;
    total: number;
    limitSec: number;
    askedAt: number;
  } | null>(null);
  const [coding, setCoding] = useState<string[]>([]);
  const [offline, setOffline] = useState(false);
  const [draft, setDraft] = useState("");
  const savedDraft = useRef("");
  const writes = useRef(Promise.resolve());
  const [accommodations, setAccommodations] = useState<string[]>([]);
  const [language, setLanguage] = useState<string>("fa");
  const cursor = useRef("0-0");
  const stop = useRef(false);
  const seen = useRef(new Set<string>());
  const bearer = joined?.session_token;
  const missing = joined === null;

  const add = useCallback((m: Message) => {
    if (seen.current.has(m.id)) return;
    seen.current.add(m.id);
    setMessages((all) => [...all, m]);
  }, []);

  const onEvent = useCallback(
    (e: EventsAnswer["events"][number]) => {
      if (e.type === "say") {
        const role = String(e.role);
        add({
          id: e.id,
          speaker: "ai",
          role,
          text: String(e.text ?? ""),
          questionId: (e.question_id as string) ?? null,
          index: e.index as number | undefined,
          total: e.total as number | undefined,
          limitSec: e.limit_sec as number | undefined,
          slow: Boolean(e.slow),
          badge: e.badge as string | undefined,
          audio: (e.audio as string) ?? null,
          notice: e.notice as string | undefined,
          spoken: e.spoken as string | undefined,
        });
        if (role === "question" && e.index) {
          setCurrent({
            id: String(e.question_id),
            index: Number(e.index),
            total: Number(e.total),
            limitSec: Number(e.limit_sec ?? 120),
            askedAt: Date.now(),
          });
        }
        setPhase((p) => (p === "waiting" || p === "loading" || p === "reconnecting" ? "live" : p));
        if (role === "closing") setPhase("ended");
      } else if (e.type === "end") setPhase("ended");
      else if (e.type === "status") {
        const status = String(e.status);
        setPhase(status === "reconnecting" ? "reconnecting" : status === "interrupted" ? "failed" : "live");
      }
    },
    [add],
  );

  // history and where the interview stands: after a reload or a long drop
  useEffect(() => {
    if (!bearer || !joined) return;
    let cancelled = false;
    (async () => {
      try {
        const state = await call<StateAnswer>(`/sessions/${joined.session_id}/state`, { bearer });
        if (cancelled) return;
        setLanguage(state.language);
        setAccommodations(state.accommodations);
        let first = true;
        for (const m of state.messages) {
          if (m.kind === "system" && m.speaker !== "ai") continue;
          if (m.kind === "note") continue;
          add({
            id: `h${m.seq}`,
            speaker: m.speaker === "ai" ? "ai" : "candidate",
            role: m.kind === "system" ? (first ? "disclosure" : "notice") : m.kind,
            text: m.text,
            questionId: m.question_id,
          });
          if (m.kind === "system") first = false;
        }
        setCoding(state.coding_questions ?? []);
        if (state.question)
          setCurrent({
            id: state.question.id,
            index: state.question.order,
            total: state.question.total,
            limitSec: state.question.time_limit_sec,
            askedAt: Date.now(),
          });
        const restored =
          state.draft && (!state.draft.question_id || state.draft.question_id === state.question?.id)
            ? (state.draft.text ?? "")
            : "";
        savedDraft.current = restored;
        setDraft(restored);
        cursor.current = state.messages.length ? state.cursor : "0-0";
        setPhase(
          ["completed", "partial", "evaluated"].includes(state.status)
            ? "ended"
            : state.status === "live"
              ? "live"
              : "waiting",
        );
      } catch (error) {
        if (error instanceof ApiProblem && problemSlug(error.problem) === "session-active-elsewhere")
          setPhase("elsewhere");
        else if (error instanceof ApiProblem && error.problem.status === 401) setPhase("failed");
        else setPhase("failed");
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [bearer, joined, add]);

  // the interviewer's events (long poll; also the room's heartbeat)
  const polling = phase !== "loading" && phase !== "elsewhere" && phase !== "failed" && phase !== "ended";
  useEffect(() => {
    if (!bearer || !joined || !polling) return;
    stop.current = false;
    let delay = 500;
    (async () => {
      while (!stop.current) {
        try {
          const answer = await call<EventsAnswer>(
            `/sessions/${joined.session_id}/events?after=${cursor.current}&wait=15`,
            { bearer },
          );
          cursor.current = answer.cursor;
          setOffline(false);
          delay = 500;
          for (const e of answer.events) onEvent(e);
        } catch (error) {
          if (error instanceof ApiProblem && problemSlug(error.problem) === "session-active-elsewhere") {
            setPhase("elsewhere");
            return;
          }
          setOffline(true);
          await new Promise((r) => setTimeout(r, delay));
          delay = Math.min(delay * 2, 8000);
        }
      }
    })();
    return () => {
      stop.current = true;
    };
  }, [bearer, joined, polling, onEvent]);

  useEffect(() => {
    const on = () => setOffline(false);
    const off = () => setOffline(true);
    window.addEventListener("online", on);
    window.addEventListener("offline", off);
    return () => {
      window.removeEventListener("online", on);
      window.removeEventListener("offline", off);
    };
  }, []);

  // Finish writes in order, including an intentional deletion of the last
  // character. A failed write stays eligible for the next online transition.
  const saveDraft = useCallback(
    (text: string) => {
      if (!bearer || !joined) return Promise.resolve();
      writes.current = writes.current
        .then(async () => {
          if (savedDraft.current === text) return;
          await call(`/sessions/${joined.session_id}/draft`, {
            method: "PUT",
            bearer,
            json: { text, question_id: current?.id },
          });
          savedDraft.current = text;
        })
        .catch(() => undefined);
      return writes.current;
    },
    [bearer, joined, current?.id],
  );

  const send = useCallback(
    async (
      kind: "answer" | "repeat" | "skip" | "done" | "continue" | "hello",
      text = "",
      extra: { source?: "text" | "browser_asr"; confidence?: number | null; duration_ms?: number } = {},
    ) => {
      if (!bearer || !joined) return;
      // A repeat can be requested before the autosave timer fires. Do not
      // discard that text or let a delayed autosave recreate a sent answer.
      if (kind === "repeat") await saveDraft(draft);
      else await writes.current;
      await call(`/sessions/${joined.session_id}/text-turns`, {
        method: "POST",
        bearer,
        json: {
          kind,
          text,
          source: extra.source ?? "text",
          confidence: extra.confidence,
          duration_ms: extra.duration_ms,
        },
      });
      if (kind === "answer" && text.trim())
        add({ id: `c${Date.now()}`, speaker: "candidate", role: "answer", text: text.trim(), questionId: current?.id });
      if (kind === "answer" || kind === "skip" || kind === "done") {
        savedDraft.current = "";
        setDraft("");
      }
    },
    [bearer, joined, add, current?.id, draft, saveDraft],
  );

  const end = useCallback(async () => {
    if (!bearer || !joined) return null;
    return call<{ status: string; completion: string }>(`/sessions/${joined.session_id}/end`, {
      method: "POST",
      bearer,
      json: { reason: "stop" },
    });
  }, [bearer, joined]);

  // a heartbeat besides the long poll, so a quiet moment is not a drop
  useEffect(() => {
    if (!bearer || !joined || phase !== "live") return;
    const timer = setInterval(
      () => void call(`/sessions/${joined.session_id}/heartbeat`, { method: "POST", bearer }).catch(() => undefined),
      15000,
    );
    return () => clearInterval(timer);
  }, [bearer, joined, phase]);

  // opening the interview on this device closes it on the other one (a second device wins)
  const takeOver = useCallback(async () => {
    if (!joined) return;
    const again = await call<Joined>(`/room/${token}/join`, {
      method: "POST",
      json: { device_id: deviceId(), mode: joined.mode },
    });
    saveSession(token, again);
    window.location.reload();
  }, [joined, token]);

  return {
    coding,
    joined: joined ?? null,
    missing,
    messages,
    phase,
    current,
    offline,
    draft,
    setDraft,
    send,
    saveDraft,
    end,
    accommodations,
    language,
    takeOver,
  };
}
