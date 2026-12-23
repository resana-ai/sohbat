"use server";

import { redirect } from "next/navigation";
import type { ActionResult } from "@/lib/action-result";
import { idempotency, int, settle, text } from "@/lib/actions";
import { api } from "@/lib/api/client";

type Started = { session_id: string; room_url: string; quota: { practice_remaining: number } };

export async function startPractice(form: FormData): Promise<ActionResult<Started>> {
  const client = await api();
  const jobImport = text(form, "job_import_id");
  const body = {
    template_id: jobImport ? undefined : text(form, "template_id"),
    job_import_id: jobImport,
    removed_question_ids: form.getAll("removed").map(String),
    language: text(form, "language") ?? "fa",
    mode: text(form, "mode") ?? "text",
    duration_min: int(form, "duration_min") ?? 15,
  };
  return settle(await client.POST<Started>("/v1/practice/sessions", { body, headers: idempotency(form) }));
}

export async function importJobAd(form: FormData): Promise<ActionResult<{ id: string }>> {
  const client = await api();
  const result = await client.POST<{ id: string }>("/v1/practice/job-imports", {
    body: {
      text: text(form, "text"),
      language: text(form, "language") ?? "fa",
      duration_min: int(form, "duration_min") ?? 15,
    },
    headers: idempotency(form),
  });
  if (result.response.ok && result.data) redirect(`/practice/${result.data.id}`);
  return settle(result);
}

export async function retryQuestion(form: FormData): Promise<ActionResult<Started>> {
  const client = await api();
  const id = text(form, "session_id") ?? "";
  return settle(
    await client.POST<Started>(`/v1/practice/sessions/${id}/retry`, {
      body: { question_id: text(form, "question_id"), mode: text(form, "mode") },
      headers: idempotency(form),
    }),
  );
}

export async function rateFeedback(form: FormData): Promise<ActionResult> {
  const client = await api();
  return settle(
    await client.POST(`/v1/practice/sessions/${text(form, "session_id")}/feedback-rating`, {
      body: { rating: int(form, "rating") ?? 5, reason: text(form, "reason") },
      headers: idempotency(form),
    }),
  );
}

export async function keepAudio(form: FormData): Promise<ActionResult> {
  const client = await api();
  return settle(
    await client.POST(`/v1/practice/sessions/${text(form, "session_id")}/keep-audio`, { headers: idempotency(form) }),
  );
}

export async function deleteSession(form: FormData): Promise<ActionResult> {
  const client = await api();
  const result = await client.DELETE(`/v1/practice/sessions/${text(form, "session_id")}`);
  if (result.response.ok) redirect("/practice");
  return settle(result);
}

export async function createPlan(form: FormData): Promise<ActionResult> {
  const client = await api();
  return settle(
    await client.POST("/v1/practice/plans", {
      body: {
        interview_date: text(form, "interview_date"),
        daily_minutes: int(form, "daily_minutes") ?? 15,
        free_weekdays: form.getAll("free_weekdays").map(Number),
        template_id: text(form, "template_id"),
        channel: text(form, "channel"),
        reminder_time: text(form, "reminder_time") ?? "18:00",
      },
      headers: idempotency(form),
    }),
  );
}

export async function patchPlan(form: FormData): Promise<ActionResult> {
  const client = await api();
  const id = text(form, "plan_id");
  const date = text(form, "interview_date");
  return settle(
    await client.PATCH(`/v1/practice/plans/${id}`, {
      body: { interview_date: date, status: text(form, "status") },
      headers: { "If-Match": `"${text(form, "version") ?? "1"}"` },
    }),
  );
}

export async function deletePlan(form: FormData): Promise<ActionResult> {
  const client = await api();
  return settle(await client.DELETE(`/v1/practice/plans/${text(form, "plan_id")}`));
}
