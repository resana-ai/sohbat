import { Card, CardContent } from "@resana/ui/card";
import { Field } from "@resana/ui/field";
import { Input, Textarea } from "@resana/ui/input";
import { PageHeader } from "@resana/ui/page-header";
import { NativeSelect } from "@resana/ui/select";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { ActionForm, SubmitButton } from "@/components/action-form";
import { TimeField } from "@/components/date-time-field";
import { api } from "@/lib/api/client";
import { unwrap } from "@/lib/api/server";
import { saveOrgSettings } from "./actions";

type Props = { params: Promise<{ locale: string }> };

interface OrgSettings {
  recording_retention_days: number;
  report_retention_days: number;
  default_language: string;
  allowed_modes: string[];
  default_deadline_days: number;
  disclosure_text: string;
  alt_path_contact: string;
  quiet_hours: { start: string; end: string };
  review_reminder_hours: number;
  monthly_spend_cap: number | null;
  company_name: string;
  new_report_notice: boolean;
  version: number;
}

export default async function OrgSettingsPage({ params }: Props) {
  const { locale } = await params;
  setRequestLocale(locale);
  const t = await getTranslations("orgSettings");
  const s = unwrap(await (await api()).GET<OrgSettings>("/v1/org/settings"));
  return (
    <>
      <PageHeader title={t("title")} description={t("description")} />
      <Card className="max-w-3xl">
        <CardContent className="pt-6">
          <ActionForm action={saveOrgSettings} success={t("saved")} className="grid gap-5 md:grid-cols-2">
            <input type="hidden" name="version" value={s.version} />
            <Field label={t("company")}>
              <Input name="company_name" defaultValue={s.company_name} />
            </Field>
            <Field label={t("altContact")} hint={t("altContactHint")} required>
              <Input name="alt_path_contact" defaultValue={s.alt_path_contact} ltr />
            </Field>
            <Field label={t("recordingRetention")} hint={t("recordingHint")}>
              <Input
                name="recording_retention_days"
                type="number"
                min={30}
                max={180}
                defaultValue={s.recording_retention_days}
                ltr
              />
            </Field>
            <Field label={t("reportRetention")} hint={t("reportHint")}>
              <Input
                name="report_retention_days"
                type="number"
                min={90}
                max={730}
                defaultValue={s.report_retention_days}
                ltr
              />
            </Field>
            <Field label={t("defaultLanguage")}>
              <NativeSelect name="default_language" defaultValue={s.default_language}>
                <option value="fa">فارسی</option>
                <option value="en">English</option>
              </NativeSelect>
            </Field>
            <Field label={t("deadline")}>
              <Input
                name="default_deadline_days"
                type="number"
                min={1}
                max={14}
                defaultValue={s.default_deadline_days}
                ltr
              />
            </Field>
            <Field label={t("quietStart")}>
              <TimeField name="quiet_start" defaultValue={s.quiet_hours.start} />
            </Field>
            <Field label={t("quietEnd")}>
              <TimeField name="quiet_end" defaultValue={s.quiet_hours.end} />
            </Field>
            <Field label={t("reviewReminder")}>
              <Input
                name="review_reminder_hours"
                type="number"
                min={12}
                max={336}
                defaultValue={s.review_reminder_hours}
                ltr
              />
            </Field>
            <Field label={t("spendCap")} hint={t("spendCapHint")} optional>
              <Input
                name="monthly_spend_cap_toman"
                type="number"
                min={0}
                defaultValue={s.monthly_spend_cap ? s.monthly_spend_cap / 10 : ""}
                ltr
              />
            </Field>
            <fieldset className="md:col-span-2">
              <legend className="mb-1 text-sm font-medium">{t("modes")}</legend>
              <div className="flex flex-wrap gap-4">
                {(["voice", "audio_low", "text", "async"] as const).map((m) => (
                  <label key={m} className="flex items-center gap-1.5 text-sm">
                    <input
                      type="checkbox"
                      name="allowed_modes"
                      value={m}
                      defaultChecked={s.allowed_modes.includes(m) || m === "text"}
                      disabled={m === "text"}
                    />{" "}
                    {t(`mode.${m}`)}
                  </label>
                ))}
                <input type="hidden" name="allowed_modes" value="text" />
              </div>
              <p className="mt-1 text-xs text-muted">{t("textAlways")}</p>
            </fieldset>
            <Field label={t("disclosure")} hint={t("disclosureHint")} className="md:col-span-2" optional>
              <Textarea name="disclosure_text" rows={3} defaultValue={s.disclosure_text} />
            </Field>
            <label className="flex items-center gap-2 text-sm md:col-span-2">
              <input type="checkbox" name="new_report_notice" defaultChecked={s.new_report_notice} />{" "}
              {t("newReportNotice")}
            </label>
            <div className="md:col-span-2">
              <SubmitButton>{t("save")}</SubmitButton>
            </div>
          </ActionForm>
        </CardContent>
      </Card>
    </>
  );
}
