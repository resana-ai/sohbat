import { Alert } from "@resana/ui/alert";
import { PageHeader } from "@resana/ui/page-header";
import { Progress } from "@resana/ui/progress";
import { Stat } from "@resana/ui/stat";
import { getLocale, getTranslations, setRequestLocale } from "next-intl/server";
import { api } from "@/lib/api/client";
import { unwrap } from "@/lib/api/server";
import { formatter } from "@/lib/format";

type Props = { params: Promise<{ locale: string }> };

interface Usage {
  period: string;
  completed_interviews: number;
  included: number;
  extra: number;
  estimated_cost_rials: number;
  price_per_interview_rials: number;
  seats: number;
  spend_cap_rials: number | null;
  reported_to_billing: number;
  percent_of_included: number | null;
  alerts: string[];
}

export default async function UsagePage({ params }: Props) {
  const { locale } = await params;
  setRequestLocale(locale);
  const t = await getTranslations("usage");
  const f = formatter(await getLocale());
  const u = unwrap(await (await api()).GET<Usage>("/v1/org/usage"));
  return (
    <>
      <PageHeader title={t("title")} description={t("description")} />
      {u.alerts.includes("100") ? (
        <Alert tone="warning" className="mb-4">
          {t("alert100")}
        </Alert>
      ) : u.alerts.includes("80") ? (
        <Alert tone="info" className="mb-4">
          {t("alert80")}
        </Alert>
      ) : null}
      <div className="grid grid-cols-2 gap-4 md:grid-cols-4">
        <Stat label={t("completed")} value={f.number(u.completed_interviews)} />
        <Stat label={t("included")} value={u.included < 0 ? "∞" : f.number(u.included)} />
        <Stat label={t("extra")} value={f.number(u.extra)} />
        <Stat label={t("cost")} value={f.money(u.estimated_cost_rials)} />
      </div>
      {u.percent_of_included !== null ? (
        <div className="mt-6 max-w-xl">
          <Progress value={Math.min(100, u.percent_of_included)} label={t("ofIncluded")} />
        </div>
      ) : null}
      <p className="mt-6 text-sm text-muted">
        {t("price")}: {f.money(u.price_per_interview_rials)} · {t("reported")}: {f.number(u.reported_to_billing)} ·{" "}
        {t("cap")}: {u.spend_cap_rials ? f.money(u.spend_cap_rials) : t("capOff")}
      </p>
    </>
  );
}
