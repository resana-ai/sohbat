"use server";

import type { ActionResult } from "@/lib/action-result";
import { flag, idempotency, int, settle, text } from "@/lib/actions";
import { api } from "@/lib/api/client";

export async function requestReview(form: FormData): Promise<ActionResult> {
  const client = await api();
  return settle(
    await client.POST(`/v1/sessions/${text(form, "session_id")}/human-review-requests`, {
      body: {},
      headers: idempotency(form),
    }),
  );
}

export async function requestDeletion(form: FormData): Promise<ActionResult> {
  const client = await api();
  return settle(
    await client.POST(`/v1/me/interviews/${text(form, "session_id")}/deletion-requests`, {
      body: {},
      headers: idempotency(form),
    }),
  );
}

export async function saveSettings(form: FormData): Promise<ActionResult> {
  const client = await api();
  return settle(
    await client.PATCH("/v1/me/settings", {
      body: {
        practice_audio_keep_days: int(form, "practice_audio_keep_days") ?? 1,
        plan_reminder_channel: text(form, "plan_reminder_channel"),
        model_improvement_opt_in: flag(form, "model_improvement_opt_in"),
      },
    }),
  );
}
