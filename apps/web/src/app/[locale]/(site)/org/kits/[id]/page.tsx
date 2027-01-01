import { Alert } from "@resana/ui/alert";
import { crumbLink } from "@/components/app-link";
import { PageHeader } from "@resana/ui/page-header";
import { getLocale, getTranslations, setRequestLocale } from "next-intl/server";
import { ActionButton } from "@/components/action-form";
import { Status } from "@/components/status";
import { api } from "@/lib/api/client";
import { unwrap } from "@/lib/api/server";
import { formatter } from "@/lib/format";
import type { KitView } from "@/lib/kit";
import { kitPath } from "@/lib/kit-draft";
import { archiveKit, duplicateKit, previewKit, reopenKit } from "../actions";
import { KitBuilder } from "./kit-builder";

type Props = { params: Promise<{ locale: string; id: string }> };

export default async function KitPage({ params }: Props) {
  const { locale, id } = await params;
  setRequestLocale(locale);
  const t = await getTranslations("kits");
  const f = formatter(await getLocale());
  const kit = unwrap(await (await api()).GET<KitView>(kitPath(id)));
  const locked = kit.status !== "draft";
  return (
    <>
      <PageHeader
        title={kit.title}
        renderLink={crumbLink}
        breadcrumbs={[{ label: t("title"), href: "/org/kits" }, { label: kit.title }]}
        meta={
          <>
            <Status value={kit.status} />
            {kit.current_version ? (
              <span className="tabular text-xs text-muted">
                v{f.digits(kit.current_version.version)} · {kit.current_version.hash.slice(0, 15)}
              </span>
            ) : null}
          </>
        }
        actions={
          <>
            <ActionButton variant="outline" action={duplicateKit} fields={{ kit_id: id }}>
              {t("duplicate")}
            </ActionButton>
            {kit.status === "published" ? (
              <ActionButton variant="outline" action={previewKit} fields={{ kit_id: id }} success={t("previewReady")}>
                {t("preview")}
              </ActionButton>
            ) : null}
            {locked && kit.status !== "archived" ? (
              <ActionButton variant="outline" action={reopenKit} fields={{ kit_id: id }}>
                {t("reopen")}
              </ActionButton>
            ) : null}
            {kit.status !== "archived" ? (
              <ActionButton
                variant="ghost"
                action={archiveKit}
                fields={{ kit_id: id }}
                confirm={{ title: t("archive"), label: t("archive"), tone: "danger" }}
              >
                {t("archive")}
              </ActionButton>
            ) : null}
          </>
        }
      />
      {locked ? (
        <Alert tone="info" className="mb-4">
          {t("locked")}
        </Alert>
      ) : null}
      <KitBuilder kit={kit} readOnly={locked} />
    </>
  );
}
