"use server";

import type { ActionResult } from "@/lib/action-result";
import { flag, int, list, settle, text } from "@/lib/actions";
import { api } from "@/lib/api/client";

export async function saveOrgSettings(form: FormData): Promise<ActionResult> {
  const client = await api();
  const cap = int(form, "monthly_spend_cap_toman");
  // the version this form was opened on: another admin's save in between is a conflict, not a silent overwrite
  const version =
    int(form, "version") ?? (await client.GET<{ version: number }>("/v1/org/settings")).data?.version ?? 1;
  return settle(
    await client.PUT("/v1/org/settings", {
      headers: { "If-Match": `"${version}"` },
      body: {
        recording_retention_days: int(form, "recording_retention_days") ?? 90,
        report_retention_days: int(form, "report_retention_days") ?? 365,
        default_language: text(form, "default_language") ?? "fa",
        allowed_modes: list(form, "allowed_modes"),
        default_deadline_days: int(form, "default_deadline_days") ?? 5,
        disclosure_text: text(form, "disclosure_text") ?? "",
        alt_path_contact: text(form, "alt_path_contact") ?? "",
        quiet_hours: { start: text(form, "quiet_start") ?? "22:00", end: text(form, "quiet_end") ?? "08:00" },
        review_reminder_hours: int(form, "review_reminder_hours") ?? 72,
        monthly_spend_cap: cap === undefined ? null : cap * 10,
        company_name: text(form, "company_name") ?? "",
        new_report_notice: flag(form, "new_report_notice"),
      },
    }),
  );
}
