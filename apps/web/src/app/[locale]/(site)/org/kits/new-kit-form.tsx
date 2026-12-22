"use client";

import { Field } from "@resana/ui/field";
import { Input, Textarea } from "@resana/ui/input";
import { NativeSelect } from "@resana/ui/select";
import { useLocale, useTranslations } from "next-intl";
import { useState } from "react";
import { ActionForm, SubmitButton } from "@/components/action-form";
import { pick } from "@/lib/time";
import { createKit } from "./actions";

export function NewKitForm({ templates }: { templates: { id: string; title_fa: string; title_en: string }[] }) {
  const t = useTranslations("kits");
  const locale = useLocale();
  const [source, setSource] = useState("template");
  return (
    <ActionForm action={createKit} className="flex flex-col gap-4">
      <Field label={t("name")} required>
        <Input name="title" required minLength={2} />
      </Field>
      <Field label={t("source")}>
        <NativeSelect name="source" value={source} onChange={(e) => setSource(e.target.value)}>
          <option value="template">{t("fromTemplate")}</option>
          <option value="ad">{t("fromAd")}</option>
          <option value="blank">{t("blank")}</option>
        </NativeSelect>
      </Field>
      {source === "template" ? (
        <Field label={t("template")}>
          <NativeSelect name="template_id">
            {templates.map((x) => (
              <option key={x.id} value={x.id}>
                {pick(locale, x.title_fa, x.title_en)}
              </option>
            ))}
          </NativeSelect>
        </Field>
      ) : null}
      {source === "ad" ? (
        <Field label={t("adText")} hint={t("adHint")}>
          <Textarea name="job_text" rows={6} required minLength={40} />
        </Field>
      ) : null}
      <div className="grid grid-cols-2 gap-3">
        <Field label={t("language")}>
          <NativeSelect name="language" defaultValue={locale}>
            <option value="fa">{locale === "en" ? "Persian" : "فارسی"}</option>
            <option value="en">{locale === "en" ? "English" : "انگلیسی"}</option>
          </NativeSelect>
        </Field>
        <Field label={t("duration")}>
          <NativeSelect name="duration_min" defaultValue="15">
            {[10, 15, 20, 30, 45].map((d) => (
              <option key={d} value={d}>
                {d}
              </option>
            ))}
          </NativeSelect>
        </Field>
      </div>
      <SubmitButton>{t("new")}</SubmitButton>
    </ActionForm>
  );
}
