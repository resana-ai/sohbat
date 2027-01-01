import { ProductFigure } from "@/components/product-figure";
import { Alert } from "@resana/ui/alert";
import { crumbLink } from "@/components/app-link";
import { PageHeader } from "@resana/ui/page-header";
import { Table, TBody, TD, TH, THead, TR } from "@resana/ui/table";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { Empty } from "@/components/empty";
import { Status } from "@/components/status";
import { api } from "@/lib/api/client";
import { unwrap } from "@/lib/api/server";

type Props = {
  params: Promise<{ locale: string }>;
  searchParams: Promise<{ interview?: string; ids?: string | string[] }>;
};

interface Compare {
  competencies: { id: string; name_fa: string; name_en: string }[];
  sessions: {
    session_id: string;
    candidate_name: string;
    external_ref: string | null;
    kit_hash: string | null;
    scores: Record<string, number | string>;
    final_scores: Record<string, number | string> | null;
    decision: string | null;
  }[];
  warnings: string[];
}

export default async function ComparePage({ params, searchParams }: Props) {
  const { locale } = await params;
  setRequestLocale(locale);
  const sp = await searchParams;
  const t = await getTranslations("report");
  const ids = Array.isArray(sp.ids) ? sp.ids : sp.ids ? [sp.ids] : [];
  if (!sp.interview || ids.length === 0) return <Empty title={t("compareEmpty")} />;
  const result = unwrap(
    await (
      await api()
    ).POST<Compare>(`/v1/interviews/${sp.interview}/comparisons`, {
      body: { session_ids: ids.slice(0, 5) },
      headers: { "Idempotency-Key": crypto.randomUUID() },
    }),
  );
  const show = (v: number | string | undefined) =>
    v === undefined ? "—" : v === "insufficient_evidence" ? t("insufficient") : String(v);
  return (
    <>
      <div className="workspace-intro section-intro">
        <PageHeader
          title={t("compareTitle")}
          description={t("compareDescription")}
          renderLink={crumbLink}
          breadcrumbs={[{ label: t("rounds"), href: "/org/interviews" }, { label: t("compareTitle") }]}
        />
        <ProductFigure panel links={["/org/kits", "/org/interviews"]} />
      </div>
      {result.warnings.includes("kit_versions_differ") ? (
        <Alert tone="warning" className="mb-4">
          {t("kitsDiffer")}
        </Alert>
      ) : null}
      <Table aria-label={t("compareTitle")}>
        <THead>
          <TR>
            <TH>{t("competency")}</TH>
            {result.sessions.map((s) => (
              <TH key={s.session_id}>{s.candidate_name || s.external_ref || s.session_id.slice(-6)}</TH>
            ))}
          </TR>
        </THead>
        <TBody>
          {result.competencies.map((c) => (
            <TR key={c.id}>
              <TD mobileLabel={t("competency")}>{locale === "en" ? c.name_en || c.name_fa : c.name_fa}</TD>
              {result.sessions.map((s) => (
                <TD
                  mobileLabel={s.candidate_name || s.external_ref || s.session_id.slice(-6)}
                  key={s.session_id}
                  className="tabular"
                >
                  {show((s.final_scores ?? s.scores)[c.id])}
                  {s.final_scores ? <span className="ms-1 text-xs text-muted">({t("human")})</span> : null}
                </TD>
              ))}
            </TR>
          ))}
          <TR>
            <TD mobileLabel={t("competency")}>{t("decision")}</TD>
            {result.sessions.map((s) => (
              <TD mobileLabel={s.candidate_name || s.external_ref || s.session_id.slice(-6)} key={s.session_id}>
                {s.decision ? <Status value={s.decision} /> : "—"}
              </TD>
            ))}
          </TR>
        </TBody>
      </Table>
      <p className="mt-3 text-xs text-muted">{t("noTotal")}</p>
    </>
  );
}
