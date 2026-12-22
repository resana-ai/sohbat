import { Alert } from "@resana/ui/alert";
import { PageHeader } from "@resana/ui/page-header";
import { NativeSelect } from "@resana/ui/select";
import { Table, TBody, TD, TH, THead, TR } from "@resana/ui/table";
import { getLocale, getTranslations, setRequestLocale } from "next-intl/server";
import { Empty } from "@/components/empty";
import { api } from "@/lib/api/client";
import { unwrap } from "@/lib/api/server";
import { formatter } from "@/lib/format";
import type { Page } from "@/lib/types";

type Props = { params: Promise<{ locale: string }>; searchParams: Promise<{ interview_id?: string }> };

interface Analysis {
  enough_people: boolean;
  minimum: number;
  people: number;
  alert?: boolean;
  dimensions: Record<
    string,
    {
      groups: { value: string; n: number; rate: number; ratio_to_best: number | null }[];
      suppressed_people: number;
      min_ratio: number | null;
      alert: boolean;
    }
  >;
}

export default async function FairnessPage({ params, searchParams }: Props) {
  const { locale } = await params;
  setRequestLocale(locale);
  const sp = await searchParams;
  const t = await getTranslations("fairness");
  const f = formatter(await getLocale());
  const client = await api();
  const rounds = unwrap(await client.GET<Page<{ id: string; title: string }>>("/v1/interviews")).items;
  const chosen = sp.interview_id ?? rounds[0]?.id;
  const data = chosen
    ? unwrap(await client.GET<Analysis>("/v1/org/fairness", { params: { query: { interview_id: chosen } } }))
    : null;
  return (
    <>
      <PageHeader title={t("title")} description={t("description")} />
      <form className="mb-4 flex items-end gap-3" aria-label={t("round")}>
        <NativeSelect name="interview_id" defaultValue={chosen} aria-label={t("round")} className="w-72">
          {rounds.map((r) => (
            <option key={r.id} value={r.id}>
              {r.title}
            </option>
          ))}
        </NativeSelect>
        <button type="submit" className="rounded-md border border-border px-3 py-2 text-sm">
          {t("show")}
        </button>
      </form>
      {!data ? (
        <Empty title={t("noRounds")} />
      ) : !data.enough_people ? (
        <Alert tone="info" title={t("notEnough")}>
          {t("notEnoughBody", { min: f.digits(data.minimum), n: f.digits(data.people) })}
        </Alert>
      ) : (
        <div className="flex flex-col gap-6">
          {data.alert ? <Alert tone="warning">{t("alert")}</Alert> : null}
          {Object.entries(data.dimensions).map(([name, dim]) => (
            <section key={name} aria-labelledby={`d-${name}`}>
              <h2 id={`d-${name}`} className="mb-2 text-lg font-bold">
                {t(`dimension.${name}`)}
              </h2>
              <Table aria-label={t(`dimension.${name}`)}>
                <THead>
                  <TR>
                    <TH>{t("group")}</TH>
                    <TH>{t("people")}</TH>
                    <TH>{t("movedOn")}</TH>
                    <TH>{t("ratio")}</TH>
                  </TR>
                </THead>
                <TBody>
                  {dim.groups.map((g) => (
                    <TR key={g.value}>
                      <TD mobileLabel={t("group")}>{g.value}</TD>
                      <TD mobileLabel={t("people")} className="tabular">
                        {f.digits(g.n)}
                      </TD>
                      <TD mobileLabel={t("movedOn")} className="tabular">
                        {f.percent(g.rate)}
                      </TD>
                      <TD mobileLabel={t("ratio")} className="tabular">
                        {g.ratio_to_best === null ? "—" : f.digits(g.ratio_to_best)}
                      </TD>
                    </TR>
                  ))}
                </TBody>
              </Table>
              {dim.suppressed_people ? (
                <p className="mt-1 text-xs text-muted">{t("suppressed", { n: f.digits(dim.suppressed_people) })}</p>
              ) : null}
            </section>
          ))}
          <p className="text-xs text-muted">{t("aggregateOnly")}</p>
        </div>
      )}
    </>
  );
}
