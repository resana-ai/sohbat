"use server";

import { redirect } from "next/navigation";
import { getLocale, getTranslations } from "next-intl/server";
import type { ActionResult } from "@/lib/action-result";
import { idempotency, settle, text } from "@/lib/actions";
import { api } from "@/lib/api/client";

export async function createLive(form: FormData): Promise<ActionResult<{ id: string }>> {
  const client = await api();
  const scheduled = text(form, "scheduled_at");
  if (scheduled) {
    // A Date constructor silently carries 31 February into March and 24:00 into tomorrow.
    const wall = new Date(scheduled + ":00Z");
    if (
      !/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}$/.test(scheduled) ||
      !Number.isFinite(wall.getTime()) ||
      wall.toISOString().slice(0, 16) !== scheduled
    ) {
      const title =
        (await getLocale()) === "en" ? "Check the interview date and time." : "تاریخ و ساعت مصاحبه را بررسی کنید.";
      return { ok: false, error: { status: 422, title, fields: { scheduled_at: title } } };
    }
  }
  const result = await client.POST<{ id: string }>("/v1/live-sessions", {
    body: {
      kit_id: text(form, "kit_id"),
      kit_version_id: text(form, "kit_version_id"),
      title: text(form, "title") ?? "",
      candidate_name: text(form, "candidate_name"),
      candidate_phone: text(form, "candidate_phone"),
      source: text(form, "source") ?? "room",
      language: text(form, "language") ?? "fa",
      // the field gives a Tehran wall clock; the server runs in another zone
      scheduled_at: scheduled ? new Date(`${scheduled}:00+03:30`).toISOString() : undefined,
      external_ref: text(form, "external_ref"),
    },
    headers: idempotency(form),
  });
  if (result.response.ok && result.data) redirect(`/org/live/${result.data.id}`);
  return settle(result);
}

const post =
  (path: string) =>
  async (form: FormData): Promise<ActionResult> => {
    const client = await api();
    return settle(
      await client.POST(`/v1/live-sessions/${text(form, "live_id")}${path}`, {
        body: path === "/consent" ? { granted: true } : undefined,
        headers: idempotency(form),
      }),
    );
  };
export const interviewerConsent = post("/consent");
export const sendConsentLinks = post("/consent-links");
export const startLive = post("/start");
export const stopLive = post("/stop");

export async function addSegments(
  liveId: string,
  segments: { speaker: string; text: string; start_ms: number; source: string; kind: string }[],
): Promise<ActionResult> {
  const client = await api();
  return settle(
    await client.POST(`/v1/live-sessions/${liveId}/segments`, {
      body: segments as unknown as Record<string, unknown>,
      headers: { "Idempotency-Key": crypto.randomUUID() },
    }),
  );
}

export async function markCovered(liveId: string, questionId: string, covered: boolean): Promise<ActionResult> {
  const client = await api();
  const current = await client.GET<{ version: number }>(`/v1/live-sessions/${liveId}`);
  if (!current.response.ok) return settle(current);
  if (!current.data || !Number.isSafeInteger(current.data.version) || current.data.version < 1) {
    return { ok: false, error: { status: 502, title: (await getTranslations("errors"))("genericTitle") } };
  }
  return settle(
    await client.PATCH(`/v1/live-sessions/${liveId}`, {
      body: { covered: { [questionId]: covered } },
      headers: { "If-Match": `"${current.data.version}"` },
    }),
  );
}

type Coverage = {
  transcription_allowed: boolean;
  covered: number;
  total: number;
  items: {
    question_id: string;
    text_fa: string;
    text_en: string;
    covered: boolean;
    by: string | null;
    suggested_probes: { text_fa: string; text_en: string }[];
  }[];
};

export async function getCoverage(liveId: string): Promise<Coverage | null> {
  const client = await api();
  const result = await client.GET<Coverage>(`/v1/live-sessions/${liveId}/coverage`);
  return result.data ?? null;
}

export async function saveScorecard(
  liveId: string,
  items: unknown[],
  summary: string,
  submit: boolean,
  decision?: string,
): Promise<ActionResult> {
  const client = await api();
  return settle(
    await client.POST(`/v1/live-sessions/${liveId}/scorecard`, {
      body: { items, summary, submit, decision },
      headers: { "Idempotency-Key": crypto.randomUUID() },
    }),
  );
}
