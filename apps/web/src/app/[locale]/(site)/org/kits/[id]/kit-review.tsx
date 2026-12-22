"use client";

import { Alert } from "@resana/ui/alert";
import { Badge } from "@resana/ui/badge";
import { Button } from "@resana/ui/button";
import { Card, CardContent } from "@resana/ui/card";
import { ConfirmDialog } from "@resana/ui/dialog";
import { ArrowUpRight, FileCheck2, GitMerge, ListChecks, Save, Undo2 } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import type { KitView } from "@/lib/kit";
import type { useKitDraft } from "./use-kit-draft";

type Editor = ReturnType<typeof useKitDraft>;

function Summary({ name, kit }: { name: string; kit: Pick<KitView, "title" | "doc"> }) {
  const t = useTranslations("kits");
  return (
    <div className="min-w-0 rounded-lg border border-border bg-muted/5 p-3 text-sm [overflow-wrap:anywhere]">
      <p className="text-xs text-muted">{name}</p>
      <p className="mt-1 font-semibold">
        <bdi>{kit.title}</bdi>
      </p>
      <p className="mt-2 text-xs leading-relaxed">
        {t("minutesSummary", {
          minutes: kit.doc.duration_min,
          questions: kit.doc.questions.length,
          skills: kit.doc.competencies.length,
        })}
      </p>
    </div>
  );
}

function Conflict({ editor, kitId }: { editor: Editor; kitId: string }) {
  const t = useTranslations("kits");
  const locale = useLocale();
  const { newer, comparison, recover } = editor;
  if (!newer || !comparison) return null;
  const overlap = comparison.conflicts.length > 0;
  const labels = new Intl.ListFormat(locale, { type: "conjunction" });
  return (
    <div data-slot="draft-conflict" className="grid gap-3">
      <Alert tone="warning" title={t("compareTitle")}>
        {newer.status === "draft" ? t("compareBody") : t("latestLocked")}
      </Alert>
      <div className="grid gap-3 sm:grid-cols-2">
        <Summary name={t("mine")} kit={editor} />
        <Summary name={t("current")} kit={newer} />
      </div>
      {comparison.changed.length > 0 && (
        <div className="text-sm">
          <p className="font-semibold">{t(overlap ? "overlap" : "changed")}</p>
          <p>{labels.format((overlap ? comparison.conflicts : comparison.changed).map((part) => t(part)))}</p>
          {!overlap && <p className="mt-1 text-muted">{t("noOverlap")}</p>}
        </div>
      )}
      <a
        href={`${locale === "en" ? "/en" : ""}/org/kits/${encodeURIComponent(kitId)}`}
        target="_blank"
        rel="noopener noreferrer"
        className="inline-flex min-h-11 items-center gap-1.5 text-sm underline underline-offset-4"
      >
        {t("openLatest")} <ArrowUpRight aria-hidden className="size-4" />
      </a>
      {newer.status === "draft" && (
        <div className="grid gap-2 sm:flex sm:flex-wrap">
          {editor.dirty && (
            <Button onClick={() => recover(true)} className="min-h-11">
              <GitMerge aria-hidden /> {t(overlap ? "keepMine" : "combine")}
            </Button>
          )}
          <Button onClick={() => recover(false)} variant="outline" className="min-h-11">
            {t("useTheirs")}
          </Button>
        </div>
      )}
    </div>
  );
}

export function KitReview({ editor, kitId }: { editor: Editor; kitId: string }) {
  const t = useTranslations("kits");
  const common = useTranslations("common");
  const { saved, dirty, ready, pending, lint, confirm, setConfirm } = editor;

  return (
    <Card id="kit-review" className="scroll-mt-24" tabIndex={-1} aria-labelledby="kit-review-title">
      <CardContent className="flex flex-col gap-4 pt-5" aria-busy={pending}>
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="font-bold" id="kit-review-title">
            {t("review")}
          </h2>
          <p className="text-xs text-muted">{t("revision", { number: saved.version })}</p>
        </div>
        {editor.error && <Alert tone="danger">{editor.error}</Alert>}
        {editor.retry && (
          <Button variant="outline" onClick={editor.tryAgain} disabled={pending}>
            {t("retryLatest")}
          </Button>
        )}
        {editor.newer ? (
          <Conflict editor={editor} kitId={kitId} />
        ) : (
          !editor.retry && (
            <>
              <div className="flex flex-wrap items-center gap-2 text-sm" aria-live="polite">
                {dirty ? (
                  <>
                    <Badge tone="warning">{t("unsaved")}</Badge>
                    <span>{t("bench")}</span>
                  </>
                ) : (
                  <>
                    {t("lint")}
                    <Badge
                      tone={lint.status === "blocked" ? "danger" : lint.status === "warning" ? "warning" : "product"}
                    >
                      {t(`lintStatus.${lint.status}`)}
                    </Badge>
                  </>
                )}
              </div>
              {!dirty && saved.publish_problems.length > 0 && <p className="text-sm text-muted">{t("needsGuide")}</p>}
              {editor.notice === "recovered" && <Alert tone="info">{t("recovered")}</Alert>}
              <div className="grid gap-2 sm:flex sm:flex-wrap">
                {dirty ? (
                  <Button onClick={editor.save} loading={pending} className="min-h-11">
                    <Save aria-hidden /> {t("saveAndCheck")}
                  </Button>
                ) : (
                  <Button variant="outline" onClick={editor.save} disabled={pending} className="min-h-11">
                    <ListChecks aria-hidden /> {t("runLint")}
                  </Button>
                )}
                {editor.canUndo && (
                  <Button onClick={editor.undo} variant="outline" disabled={pending} className="min-h-11">
                    <Undo2 aria-hidden /> {t("restoreLocal")}
                  </Button>
                )}
                <ConfirmDialog
                  open={confirm}
                  onOpenChange={setConfirm}
                  title={t("confirmPublish")}
                  description={
                    <span className="[overflow-wrap:anywhere]">{t("confirmBody", { title: saved.title })}</span>
                  }
                  confirmLabel={t("publish")}
                  cancelLabel={common("cancel")}
                  onConfirm={editor.publish}
                  confirmDisabled={!ready}
                  loading={pending}
                  trigger={
                    <Button disabled={!ready} className="min-h-11 sm:ms-auto">
                      <FileCheck2 aria-hidden /> {t("publish")}
                    </Button>
                  }
                />
              </div>
            </>
          )
        )}
      </CardContent>
    </Card>
  );
}
