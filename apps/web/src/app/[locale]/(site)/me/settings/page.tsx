import { Card, CardContent } from "@resana/ui/card";
import { Field } from "@resana/ui/field";
import { NativeSelect } from "@resana/ui/select";
import { PageHeader } from "@resana/ui/page-header";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { ActionForm, SubmitButton } from "@/components/action-form";
import { api } from "@/lib/api/client";
import { unwrap } from "@/lib/api/server";
import { saveSettings } from "../actions";

type Props = { params: Promise<{ locale: string }> };

interface Settings {
  practice_audio_keep_days: number;
  plan_reminder_channel: string | null;
  model_improvement_opt_in: boolean;
}

export default async function MySettings({ params }: Props) {
  const { locale } = await params;
  setRequestLocale(locale);
  const t = await getTranslations("me");
  const p = await getTranslations("plan");
  const s = unwrap(await (await api()).GET<Settings>("/v1/me/settings"));
  return (
    <>
      <PageHeader title={t("settings")} description={t("settingsDescription")} />
      <Card className="max-w-xl">
        <CardContent className="pt-6">
          <ActionForm action={saveSettings} success={t("saved")} className="flex flex-col gap-5">
            <Field label={t("audioKeep")}>
              <NativeSelect name="practice_audio_keep_days" defaultValue={String(s.practice_audio_keep_days)}>
                <option value="1">{t("audio1")}</option>
                <option value="30">{t("audio30")}</option>
              </NativeSelect>
            </Field>
            <Field label={t("reminderChannel")}>
              <NativeSelect name="plan_reminder_channel" defaultValue={s.plan_reminder_channel ?? "email"}>
                {(["email", "telegram", "bale", "sms", "push"] as const).map((c) => (
                  <option key={c} value={c}>
                    {p(c)}
                  </option>
                ))}
              </NativeSelect>
            </Field>
            <label className="flex items-start gap-3 text-sm">
              <input
                type="checkbox"
                name="model_improvement_opt_in"
                defaultChecked={s.model_improvement_opt_in}
                className="mt-1"
              />
              <span>
                {t("optIn")}
                <span className="block text-xs text-muted">{t("optInHint")}</span>
              </span>
            </label>
            <SubmitButton>{t("settings")}</SubmitButton>
          </ActionForm>
          <p className="mt-6 text-sm">
            <a className="underline" href="/api/me/export" download>
              {t("export")}
            </a>
          </p>
        </CardContent>
      </Card>
    </>
  );
}
