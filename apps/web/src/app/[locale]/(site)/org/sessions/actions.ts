"use server";

import type { ActionResult } from "@/lib/action-result";
import { idempotency, settle, text } from "@/lib/actions";
import { api } from "@/lib/api/client";

export async function submitReview(
  sessionId: string,
  body: {
    decision: string;
    scores: Record<string, number | "insufficient_evidence">;
    reasons: Record<string, string>;
    notes?: string;
  },
): Promise<ActionResult> {
  const client = await api();
  return settle(
    await client.POST(`/v1/sessions/${sessionId}/reviews`, {
      body,
      headers: { "Idempotency-Key": crypto.randomUUID() },
    }),
  );
}

export async function correctTranscript(form: FormData): Promise<ActionResult> {
  const client = await api();
  return settle(
    await client.POST(`/v1/sessions/${text(form, "session_id")}/transcript-corrections`, {
      body: { segment_id: text(form, "segment_id"), text: text(form, "text"), reason: text(form, "reason") },
      headers: idempotency(form),
    }),
  );
}
