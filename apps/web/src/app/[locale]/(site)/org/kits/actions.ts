"use server";

import { redirect } from "next/navigation";
import { getTranslations } from "next-intl/server";
import type { ActionResult } from "@/lib/action-result";
import { idempotency, int, settle, text } from "@/lib/actions";
import { api } from "@/lib/api/client";
import type { KitDoc, KitView, LintView } from "@/lib/kit";
import { kitPath } from "@/lib/kit-draft";

export async function createKit(form: FormData): Promise<ActionResult<{ id: string }>> {
  const client = await api();
  const source = text(form, "source") ?? "blank";
  const body: Record<string, unknown> = {
    title: text(form, "title"),
    language: text(form, "language") ?? "fa",
    duration_min: int(form, "duration_min") ?? 15,
  };
  if (source === "template") body.template_id = text(form, "template_id");
  if (source === "ad") body.job_text = text(form, "job_text");
  const result = await client.POST<{ id: string }>("/v1/kits", { body, headers: idempotency(form) });
  if (result.response.ok && result.data) redirect(`/org/kits/${result.data.id}`);
  return settle(result);
}

export async function saveKit(
  kitId: string,
  version: number,
  title: string,
  doc: KitDoc,
): Promise<ActionResult<KitView>> {
  if (!Number.isSafeInteger(version) || version < 1) throw new TypeError("Invalid draft version");
  const client = await api();
  return settle(
    await client.PATCH<KitView>(kitPath(kitId), { body: { title, doc }, headers: { "If-Match": `"${version}"` } }),
  );
}

/** The detail response includes the fairness assessment of that exact revision. */
export async function readKit(kitId: string): Promise<KitView | null> {
  const client = await api();
  const result = await client.GET<KitView>(kitPath(kitId));
  return result.data ?? null;
}

export async function publishKit(kitId: string, version: number, receipt: string): Promise<ActionResult> {
  if (!Number.isSafeInteger(version) || version < 1) throw new TypeError("Invalid draft version");
  if (typeof receipt !== "string" || !/^[a-f0-9-]{36}$/i.test(receipt)) throw new TypeError("Invalid request ID");
  const client = await api();
  return settle(
    await client.POST(kitPath(kitId) + "/publish", {
      headers: { "Idempotency-Key": receipt, "If-Match": `"${version}"` },
    }),
  );
}

export async function reopenKit(form: FormData): Promise<ActionResult> {
  const client = await api();
  return settle(await client.POST(kitPath(text(form, "kit_id")) + "/reopen", { headers: idempotency(form) }));
}

export async function duplicateKit(form: FormData): Promise<ActionResult<{ id: string }>> {
  const client = await api();
  const result = await client.POST<{ id: string }>(kitPath(text(form, "kit_id")) + "/duplicate", {
    headers: idempotency(form),
  });
  if (result.response.ok && result.data) redirect(`/org/kits/${result.data.id}`);
  return settle(result);
}

export async function archiveKit(form: FormData): Promise<ActionResult> {
  const client = await api();
  return settle(await client.POST(kitPath(text(form, "kit_id")) + "/archive", { headers: idempotency(form) }));
}

export async function draftFromAd(
  kitId: string,
  jobText: string,
  durationMin: number,
): Promise<ActionResult<{ draft: KitDoc; notice: string | null; lint: LintView }>> {
  const client = await api();
  return settle(
    await client.POST<{ draft: KitDoc; notice: string | null; lint: LintView }>(kitPath(kitId) + "/draft-questions", {
      body: { job_text: jobText, duration_min: durationMin },
    }),
  );
}

export async function previewKit(form: FormData): Promise<ActionResult<{ room_url: string }>> {
  const client = await api();
  return settle(
    await client.POST<{ room_url: string }>(kitPath(text(form, "kit_id")) + "/preview-sessions", {
      headers: idempotency(form),
    }),
  );
}

export async function addBankItem(form: FormData): Promise<ActionResult> {
  const client = await api();
  const probes = (text(form, "probes") ?? "")
    .split("\n")
    .map((p) => p.trim())
    .filter(Boolean)
    .map((p) => ({ text_fa: p, text_en: "" }));
  if (probes.length > 4 || probes.some((probe) => probe.text_fa.length > 400)) {
    const t = await getTranslations("kits");
    const title = t("probesBankHint");
    return { ok: false, error: { status: 422, title, fields: { probes: title } } };
  }
  return settle(
    await client.POST("/v1/question-bank", {
      body: {
        competency_name: text(form, "competency_name"),
        text_fa: text(form, "text_fa"),
        text_en: text(form, "text_en") ?? "",
        type: text(form, "type") ?? "behavioral",
        probes,
      },
      headers: idempotency(form),
    }),
  );
}

export async function deleteBankItem(form: FormData): Promise<ActionResult> {
  const client = await api();
  return settle(await client.DELETE(`/v1/question-bank/${text(form, "item_id")}`));
}
