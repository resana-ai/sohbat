"use client";

import { Field } from "@resana/ui/field";
import { NativeSelect } from "@resana/ui/select";
import { useLocale, useTranslations } from "next-intl";
import { ActionForm, SubmitButton } from "@/components/action-form";
import { startPractice } from "../actions";

/** Starts a practice and walks the person into the room the API returned. */
export function StartForm({
  templateId,
  jobImportId,
  language,
  duration,
}: {
  templateId?: string;
  jobImportId?: string;
  language?: string;
  duration: number;
}) {
  const t = useTranslations("practice");
  const locale = useLocale();
  return (
    <ActionForm
      id="start"
      action={startPractice}
      className="flex flex-col gap-4"
      onSuccess={(result) => {
        const url = (result.data as { room_url?: string } | undefined)?.room_url;
        if (url) window.location.assign(url);
      }}
    >
      {jobImportId ? (
        <input type="hidden" name="job_import_id" value={jobImportId} />
      ) : (
        <input type="hidden" name="template_id" value={templateId} />
      )}
      <Field label={t("language")}>
        <NativeSelect name="language" defaultValue={language ?? locale}>
          <option value="fa">فارسی</option>
          <option value="en">English</option>
        </NativeSelect>
      </Field>
      <Field label={t("duration")}>
        <NativeSelect name="duration_min" defaultValue={String(duration)}>
          {[10, 15, 20].map((d) => (
            <option key={d} value={d}>
              {d}
            </option>
          ))}
        </NativeSelect>
      </Field>
      <Field label={t("mode")} hint={t("modeHint")}>
        <NativeSelect name="mode" defaultValue="text">
          <option value="text">{t("modeText")}</option>
          <option value="voice">{t("modeVoice")}</option>
          <option value="audio_low">{t("modeLow")}</option>
          <option value="async">{t("modeAsync")}</option>
        </NativeSelect>
      </Field>
      <SubmitButton>{t("startSession")}</SubmitButton>
    </ActionForm>
  );
}
