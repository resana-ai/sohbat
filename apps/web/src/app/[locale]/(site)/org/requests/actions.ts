"use server";

import type { ActionResult } from "@/lib/action-result";
import { idempotency, settle, text } from "@/lib/actions";
import { api } from "@/lib/api/client";

export async function resolveRequest(form: FormData): Promise<ActionResult> {
  const client = await api();
  return settle(
    await client.POST(`/v1/alternative-requests/${text(form, "request_id")}/resolve`, {
      body: { resolution: text(form, "resolution") },
      headers: idempotency(form),
    }),
  );
}
