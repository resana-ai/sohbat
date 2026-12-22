"use client";

import { Alert } from "@resana/ui/alert";
import { Button } from "@resana/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@resana/ui/card";
import { Field, type FieldProps } from "@resana/ui/field";
import { Input, Textarea } from "@resana/ui/input";
import { NativeSelect } from "@resana/ui/select";
import { ArrowDown, ArrowUp, Plus, Trash2, WandSparkles } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { blankCompetency, blankQuestion, type Competency, type KitView, newId, type Question } from "@/lib/kit";
import { KitReview } from "./kit-review";
import { useKitDraft } from "./use-kit-draft";

/** Published text remains selectable and wraps even at narrow widths or large text sizes. */
function KitField({
  readOnly,
  label,
  value,
  children,
}: Pick<FieldProps, "label" | "children"> & {
  readOnly: boolean;
  value: string | number;
}) {
  if (!readOnly) return <Field label={label}>{children}</Field>;
  return (
    <dl className="min-w-0 space-y-1">
      <dt className="text-sm font-medium text-muted">{label}</dt>
      <dd dir="auto" className="whitespace-pre-wrap [overflow-wrap:anywhere]">
        {value === "" ? "—" : value}
      </dd>
    </dl>
  );
}

/** The kit builder: competencies with a behavioural rubric, fixed questions with approved probes. */
export function KitBuilder({ kit, readOnly }: { kit: KitView; readOnly: boolean }) {
  const t = useTranslations("kits");
  const locale = useLocale();
  const editor = useKitDraft(kit);
  const { title, setTitle, doc, edit, lint, notice, ad, setAd, pending } = editor;
  const canDraft =
    ad.trim().length >= 40 && ad.length <= 20000 && doc.duration_min >= 10 && doc.duration_min <= 45 && !editor.newer;
  const setComp = (id: string, patch: Partial<Competency>) =>
    edit({ ...doc, competencies: doc.competencies.map((c) => (c.id === id ? { ...c, ...patch } : c)) });
  const setQuestion = (id: string, patch: Partial<Question>) =>
    edit({ ...doc, questions: doc.questions.map((q) => (q.id === id ? { ...q, ...patch } : q)) });
  const move = (index: number, delta: number) => {
    const next = [...doc.questions];
    const target = index + delta;
    if (target < 0 || target >= next.length) return;
    [next[index], next[target]] = [next[target]!, next[index]!];
    edit({ ...doc, questions: next });
  };
  const findingsFor = (id: string) =>
    editor.dirty ? [] : [...lint.blocking, ...lint.warnings].filter((x) => x.question_id === id);

  const label = (c: Competency) => (locale === "en" ? c.name_en || c.name_fa : c.name_fa) || "—";
  return (
    <div className="flex flex-col gap-6">
      {!readOnly && (
        <div className="flex flex-wrap items-center justify-between gap-x-3">
          <span className="text-xs text-muted" aria-live="polite">
            {editor.dirty ? t("unsaved") : t("revision", { number: editor.saved.version })}
          </span>
          <a
            href="#kit-review"
            className="inline-flex min-h-11 items-center gap-1.5 text-sm font-medium underline underline-offset-4"
          >
            {t("reviewLink")} <ArrowDown className="size-4" aria-hidden />
          </a>
        </div>
      )}
      {!editor.dirty && lint.blocking.length ? (
        <Alert tone="danger" title={t("blocking")}>
          {t("blockingBody")}
        </Alert>
      ) : null}
      {notice === "rules" ? <Alert tone="warning">{t("draftRules")}</Alert> : null}
      <fieldset className="flex min-w-0 flex-col gap-6" disabled={pending || readOnly}>
        {!readOnly ? (
          <Card>
            <CardHeader>
              <CardTitle>{t("draftFromAd")}</CardTitle>
            </CardHeader>
            <CardContent className="flex flex-col gap-3">
              <Textarea
                value={ad}
                onChange={(e) => setAd(e.target.value)}
                rows={4}
                maxLength={20000}
                aria-label={t("adText")}
                placeholder={t("adHint")}
              />
              <div className="flex flex-wrap items-center gap-x-3 gap-y-2">
                <Button variant="outline" onClick={editor.draft} disabled={!canDraft} className="min-h-11">
                  <WandSparkles aria-hidden /> {t("draftFromAd")}
                </Button>
                <span className="text-xs leading-5 text-muted">
                  {ad && !canDraft ? t("adRequirements") : t("draftOnly")}
                </span>
              </div>
              {editor.preview && (
                <section className="grid gap-3 border-t border-border pt-4" aria-labelledby="draft-heading">
                  <h3 id="draft-heading" className="font-semibold">
                    {t("suggested")}
                  </h3>
                  {editor.preview.notice === "rules" && <Alert tone="warning">{t("draftRules")}</Alert>}
                  {editor.preview.lint.blocking.length > 0 && <Alert tone="danger">{t("blockingBody")}</Alert>}
                  <ol className="grid list-decimal gap-2 ps-5 text-sm leading-relaxed [overflow-wrap:anywhere]">
                    {editor.preview.draft.questions.map((item) => (
                      <li key={item.id}>
                        <bdi>{doc.language === "en" ? item.text_en || item.text_fa : item.text_fa}</bdi>
                      </li>
                    ))}
                  </ol>
                  <p className="text-sm text-muted">{t("applyHelp")}</p>
                  <div className="grid gap-2 sm:flex sm:flex-wrap">
                    <Button onClick={editor.useDraft} className="min-h-11">
                      {t("applyDraft")}
                    </Button>
                    <Button onClick={editor.dismissDraft} className="min-h-11" variant="outline">
                      {t("dismissDraft")}
                    </Button>
                  </div>
                </section>
              )}
            </CardContent>
          </Card>
        ) : null}
        <Card>
          <CardContent className="grid gap-4 pt-6 md:grid-cols-3">
            <KitField readOnly={readOnly} label={t("name")} value={title}>
              <Input value={title} maxLength={200} onChange={(e) => setTitle(e.target.value)} disabled={readOnly} />
            </KitField>
            <KitField readOnly={readOnly} label={t("language")} value={doc.language === "en" ? "English" : "فارسی"}>
              <NativeSelect
                value={doc.language}
                onChange={(e) => edit({ ...doc, language: e.target.value as "fa" | "en" })}
                disabled={readOnly}
              >
                <option value="fa">فارسی</option>
                <option value="en">English</option>
              </NativeSelect>
            </KitField>
            <KitField readOnly={readOnly} label={t("duration")} value={doc.duration_min}>
              <Input
                type="number"
                min={5}
                max={60}
                value={doc.duration_min}
                onChange={(e) => edit({ ...doc, duration_min: Number(e.target.value) })}
                disabled={readOnly}
                ltr
              />
            </KitField>
          </CardContent>
        </Card>

        <section aria-labelledby="competencies" className="flex flex-col gap-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 id="competencies" className="text-lg font-bold">
              {t("competencies")} <span className="text-sm font-normal text-muted">({doc.competencies.length}/8)</span>
            </h2>
            {!readOnly ? (
              <Button
                variant="outline"
                size="sm"
                onClick={() => edit({ ...doc, competencies: [...doc.competencies, blankCompetency()] })}
                disabled={doc.competencies.length >= 8}
              >
                <Plus /> {t("addCompetency")}
              </Button>
            ) : null}
          </div>
          {doc.competencies.map((c) => (
            <Card key={c.id}>
              <CardContent className="flex flex-col gap-3 pt-6">
                <div className="grid gap-3 md:grid-cols-[1fr_1fr_auto]">
                  <KitField readOnly={readOnly} label={t("nameFa")} value={c.name_fa}>
                    <Input
                      value={c.name_fa}
                      onChange={(e) => setComp(c.id, { name_fa: e.target.value })}
                      disabled={readOnly}
                    />
                  </KitField>
                  <KitField readOnly={readOnly} label={t("nameEn")} value={c.name_en}>
                    <Input
                      value={c.name_en}
                      onChange={(e) => setComp(c.id, { name_en: e.target.value })}
                      disabled={readOnly}
                      ltr
                    />
                  </KitField>
                  {!readOnly ? (
                    <Button
                      variant="ghost"
                      size="icon"
                      aria-label={t("remove")}
                      onClick={() =>
                        edit({
                          ...doc,
                          competencies: doc.competencies.filter((x) => x.id !== c.id),
                          questions: doc.questions.filter((q) => q.competency_id !== c.id),
                        })
                      }
                    >
                      <Trash2 />
                    </Button>
                  ) : null}
                </div>
                <details>
                  <summary className="min-h-11 cursor-pointer py-3 text-sm font-medium">{t("rubric")}</summary>
                  <div className="mt-3 grid gap-3 md:grid-cols-2">
                    {(["1", "2", "3", "4"] as const).map((level) => (
                      <KitField
                        key={level}
                        readOnly={readOnly}
                        label={`${t("level")} ${level}`}
                        value={doc.language === "en" ? c.anchors[level].en || c.anchors[level].fa : c.anchors[level].fa}
                      >
                        <Textarea
                          rows={3}
                          value={
                            doc.language === "en" ? c.anchors[level].en || c.anchors[level].fa : c.anchors[level].fa
                          }
                          onChange={(e) =>
                            setComp(c.id, {
                              anchors: {
                                ...c.anchors,
                                [level]: { ...c.anchors[level], [doc.language]: e.target.value },
                              },
                            })
                          }
                          disabled={readOnly}
                        />
                      </KitField>
                    ))}
                  </div>
                </details>
              </CardContent>
            </Card>
          ))}
        </section>

        <section aria-labelledby="questions" className="flex flex-col gap-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 id="questions" className="text-lg font-bold">
              {t("questions")} <span className="text-sm font-normal text-muted">({doc.questions.length}/12)</span>
            </h2>
            {!readOnly && doc.competencies[0] ? (
              <Button
                variant="outline"
                size="sm"
                onClick={() => edit({ ...doc, questions: [...doc.questions, blankQuestion(doc.competencies[0]!.id)] })}
                disabled={doc.questions.length >= 12}
              >
                <Plus /> {t("addQuestion")}
              </Button>
            ) : null}
          </div>
          {doc.questions.map((q, index) => {
            const competency = doc.competencies.find((c) => c.id === q.competency_id);
            return (
              <Card key={q.id}>
                <CardContent className="flex flex-col gap-3 pt-6">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="tabular font-semibold">{index + 1}</span>
                    {!readOnly ? (
                      <span className="flex gap-1">
                        <Button
                          variant="ghost"
                          size="icon"
                          aria-label={t("up")}
                          onClick={() => move(index, -1)}
                          disabled={index === 0}
                        >
                          <ArrowUp />
                        </Button>
                        <Button
                          variant="ghost"
                          size="icon"
                          aria-label={t("down")}
                          onClick={() => move(index, 1)}
                          disabled={index === doc.questions.length - 1}
                        >
                          <ArrowDown />
                        </Button>
                        <Button
                          variant="ghost"
                          size="icon"
                          aria-label={t("remove")}
                          onClick={() => edit({ ...doc, questions: doc.questions.filter((x) => x.id !== q.id) })}
                        >
                          <Trash2 />
                        </Button>
                      </span>
                    ) : null}
                  </div>
                  <div className="grid gap-3 md:grid-cols-2">
                    <KitField readOnly={readOnly} label={t("textFa")} value={q.text_fa}>
                      <Textarea
                        rows={2}
                        value={q.text_fa}
                        onChange={(e) => setQuestion(q.id, { text_fa: e.target.value })}
                        disabled={readOnly}
                      />
                    </KitField>
                    <KitField readOnly={readOnly} label={t("textEn")} value={q.text_en}>
                      <Textarea
                        rows={2}
                        value={q.text_en}
                        onChange={(e) => setQuestion(q.id, { text_en: e.target.value })}
                        disabled={readOnly}
                      />
                    </KitField>
                  </div>
                  <div className="grid gap-3 md:grid-cols-3">
                    <KitField readOnly={readOnly} label={t("competency")} value={competency ? label(competency) : "—"}>
                      <NativeSelect
                        value={q.competency_id}
                        onChange={(e) => setQuestion(q.id, { competency_id: e.target.value })}
                        disabled={readOnly}
                      >
                        {doc.competencies.map((c) => (
                          <option key={c.id} value={c.id}>
                            {label(c)}
                          </option>
                        ))}
                      </NativeSelect>
                    </KitField>
                    <KitField readOnly={readOnly} label={t("type")} value={t(q.type)}>
                      <NativeSelect
                        value={q.type}
                        onChange={(e) => setQuestion(q.id, { type: e.target.value as Question["type"] })}
                        disabled={readOnly}
                      >
                        <option value="behavioral">{t("behavioral")}</option>
                        <option value="technical">{t("technical")}</option>
                        <option value="situational">{t("situational")}</option>
                      </NativeSelect>
                    </KitField>
                    <KitField readOnly={readOnly} label={t("timeLimit")} value={q.time_limit_sec}>
                      <Input
                        type="number"
                        min={30}
                        max={600}
                        value={q.time_limit_sec}
                        onChange={(e) => setQuestion(q.id, { time_limit_sec: Number(e.target.value) })}
                        disabled={readOnly}
                        ltr
                      />
                    </KitField>
                  </div>
                  <fieldset className="flex flex-col gap-2">
                    <legend className="text-sm font-medium">
                      {t("probes")}{" "}
                      <span className="text-xs font-normal text-muted">
                        ({q.probes.length}/4 · {t("probesHint")})
                      </span>
                    </legend>
                    {q.probes.map((p, pi) => (
                      <div key={p.id} className="flex min-w-0 items-center gap-2">
                        {readOnly ? (
                          <p dir="auto" className="whitespace-pre-wrap [overflow-wrap:anywhere]">
                            {doc.language === "en" ? p.text_en || p.text_fa : p.text_fa}
                          </p>
                        ) : (
                          <Input
                            aria-label={`${t("probes")} ${pi + 1}`}
                            value={doc.language === "en" ? p.text_en || p.text_fa : p.text_fa}
                            onChange={(e) =>
                              setQuestion(q.id, {
                                probes: q.probes.map((x) =>
                                  x.id === p.id
                                    ? { ...x, [doc.language === "en" ? "text_en" : "text_fa"]: e.target.value }
                                    : x,
                                ),
                              })
                            }
                          />
                        )}
                        {!readOnly ? (
                          <Button
                            variant="ghost"
                            size="icon"
                            aria-label={t("remove")}
                            onClick={() => setQuestion(q.id, { probes: q.probes.filter((x) => x.id !== p.id) })}
                          >
                            <Trash2 />
                          </Button>
                        ) : null}
                      </div>
                    ))}
                    {!readOnly && q.probes.length < 4 ? (
                      <Button
                        variant="ghost"
                        size="sm"
                        className="self-start"
                        onClick={() =>
                          setQuestion(q.id, { probes: [...q.probes, { id: newId("p"), text_fa: "", text_en: "" }] })
                        }
                      >
                        <Plus /> {t("addProbe")}
                      </Button>
                    ) : null}
                  </fieldset>
                  {findingsFor(q.id).length ? (
                    <ul className="flex flex-col gap-2" aria-label={t("lint")}>
                      {findingsFor(q.id).map((x) => (
                        <li key={x.category + x.match}>
                          <Alert
                            tone={x.severity === "blocking" ? "danger" : "warning"}
                            title={`${t(`category.${x.category}`)}${x.severity === "blocking" ? ` · ${t("blocking")}` : ""}`}
                          >
                            {locale === "fa" ? x.suggestion_fa : x.suggestion_en}
                          </Alert>
                        </li>
                      ))}
                    </ul>
                  ) : null}
                </CardContent>
              </Card>
            );
          })}
        </section>
      </fieldset>
      {!readOnly && <KitReview editor={editor} kitId={kit.id} />}
    </div>
  );
}
