"use server";

import { redirect } from "next/navigation";
import type { ActionResult } from "@/lib/action-result";
import { flag, idempotency, int, list, settle, text } from "@/lib/actions";
import { api } from "@/lib/api/client";
import type { InviteReceipt } from "./[id]/invite/invitation-form";

export async function createInterview(form: FormData): Promise<ActionResult<{ id: string }>> {
  const client = await api();
  const result = await client.POST<{ id: string }>("/v1/interviews", {
    body: {
      kit_id: text(form, "kit_id"),
      kit_version_id: text(form, "kit_version_id"),
      title: text(form, "title"),
      deadline_days: int(form, "deadline_days") ?? 5,
      allowed_modes: list(form, "allowed_modes"),
      public_link: flag(form, "public_link"),
      about_text: text(form, "about_text") ?? "",
      notice_text: text(form, "notice_text") ?? "",
      alt_path_contact: text(form, "alt_path_contact"),
      company_name: text(form, "company_name"),
    },
    headers: idempotency(form),
  });
  if (result.response.ok && result.data) redirect(`/org/interviews/${result.data.id}`);
  return settle(result);
}

export async function closeInterview(form: FormData): Promise<ActionResult> {
  const client = await api();
  return settle(
    await client.POST(`/v1/interviews/${text(form, "interview_id")}/close`, { headers: idempotency(form) }),
  );
}

export async function rotateLink(form: FormData): Promise<ActionResult> {
  const client = await api();
  return settle(
    await client.POST(`/v1/interviews/${text(form, "interview_id")}/public-link/rotate`, {
      headers: idempotency(form),
    }),
  );
}

export async function exportCsv(form: FormData): Promise<ActionResult<{ url: string | null; rows: number }>> {
  const client = await api();
  return settle(
    await client.POST<{ url: string | null; rows: number }>(`/v1/interviews/${text(form, "interview_id")}/exports`, {
      headers: idempotency(form),
    }),
  );
}

export async function inviteOne(form: FormData): Promise<ActionResult<InviteReceipt>> {
  const client = await api();
  return settle(
    await client.POST<InviteReceipt>(`/v1/interviews/${text(form, "interview_id")}/invitations`, {
      body: {
        channel: text(form, "channel") ?? "link",
        deadline_days: int(form, "deadline_days"),
        candidates: [
          {
            name: text(form, "name"),
            phone: text(form, "phone"),
            email: text(form, "email"),
            external_ref: text(form, "external_ref"),
          },
        ],
      },
      headers: idempotency(form),
    }),
  );
}

export async function inviteCsv(form: FormData): Promise<ActionResult<InviteReceipt>> {
  const client = await api();
  return settle(
    await client.POST<InviteReceipt>(`/v1/interviews/${text(form, "interview_id")}/invitation-imports`, {
      body: {
        csv: text(form, "csv"),
        channel: text(form, "channel") ?? "link",
        deadline_days: int(form, "deadline_days"),
      },
      headers: idempotency(form),
    }),
  );
}

export async function remind(form: FormData): Promise<ActionResult> {
  const client = await api();
  return settle(
    await client.POST(`/v1/invitations/${text(form, "invitation_id")}/remind`, { headers: idempotency(form) }),
  );
}

export async function revoke(form: FormData): Promise<ActionResult> {
  const client = await api();
  return settle(
    await client.POST(`/v1/invitations/${text(form, "invitation_id")}/revoke`, { headers: idempotency(form) }),
  );
}

export async function extend(form: FormData): Promise<ActionResult> {
  const client = await api();
  return settle(
    await client.POST(`/v1/invitations/${text(form, "invitation_id")}/extend`, {
      body: { days: int(form, "days") ?? 2 },
      headers: idempotency(form),
    }),
  );
}
