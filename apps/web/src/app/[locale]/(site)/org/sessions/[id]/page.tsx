import { Alert } from "@resana/ui/alert";
import { Badge } from "@resana/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@resana/ui/card";
import { crumbLink } from "@/components/app-link";
import { PageHeader } from "@resana/ui/page-header";
import { notFound } from "next/navigation";
import { getLocale, getTranslations, setRequestLocale } from "next-intl/server";
import { ScorePips } from "@/components/score-pips";
import { Status } from "@/components/status";
import { api } from "@/lib/api/client";
import { unwrap } from "@/lib/api/server";
import { formatter } from "@/lib/format";
import { getMe, LEVEL } from "@/lib/session";
import { clock } from "@/lib/time";
import { ClipPlayer } from "./clip-player";
import { CorrectionHistory, SourceTimestamp, type TranscriptEdit } from "@/components/transcript-evidence";
import { CorrectForm } from "./correct-form";
import { ReviewPanel } from "./review-panel";
import { TranscriptFiles } from "./transcript-files";

type Props = {
  params: Promise<{ locale: string; id: string }>;
  searchParams: Promise<{ kadr_application?: string | string[] }>;
};

interface Report {
  session_id: string;
  status: string;
  needs_human_review: true;
  scoring_mode?: string;
  notice?: string | null;
  external_ref: string | null;
  mode: string;
  playback_available?: boolean;
  summary: string | null;
  flags?: string[];
  asr_quality?: { segments: number; low_confidence: number; mean_confidence: number | null };
  kit_version: { id: string; hash: string } | null;
  probes_asked: { question_id: string; probe_id: string }[];
  competencies: {
    competency_id: string;
    name_fa: string;
    name_en: string;
    score: number | "insufficient_evidence";
    rationale: string;
    evidence: { segment_id?: string | null; quote: string; start_ms: number; end_ms: number; verified: boolean }[];
  }[];
  review: {
    decision: string;
    final_scores: Record<string, number | string>;
    changes: { competency_id: string; from: unknown; to: unknown; reason: string }[];
    decided_at: string;
    notes: string | null;
  } | null;
  corrections?: { segment_id: string; corrected_by: string; reason: string | null; at: string }[];
}
interface Transcript {
  corrections?: TranscriptEdit[];
  segments: {
    id: string;
    speaker: string;
    kind: string;
    text: string;
    start_ms: number;
    end_ms: number | null;
    flags: string[];
    corrected: boolean;
    asr_confidence: number | null;
  }[];
}

export default async function ReportPage({ params, searchParams }: Props) {
  const { locale, id } = await params;
  setRequestLocale(locale);
  const ref = (await searchParams).kadr_application;
  if (ref !== undefined && (typeof ref !== "string" || !/^app_[0-9A-HJKMNP-TV-Z]{26}$/.test(ref))) notFound();
  const t = await getTranslations("report");
  const f = formatter(await getLocale());
  const client = await api();
  const me = await getMe();
  const report = unwrap(
    await client.GET<Report>(`/v1/sessions/${id}/report`, { params: { query: { kadr_application: ref } } }),
  );
  const transcript = unwrap(await client.GET<Transcript>(`/v1/sessions/${id}/transcript`));
  const edits = transcript.corrections ?? report.corrections ?? [];
  const canReview = (me?.level ?? 0) >= LEVEL.hiring_manager;
  const canCorrect = (me?.level ?? 0) >= LEVEL.recruiter;
  const name = (c: Report["competencies"][number]) => (locale === "en" ? c.name_en || c.name_fa : c.name_fa);
  return (
    <>
      <PageHeader
        title={t("title")}
        renderLink={crumbLink}
        breadcrumbs={[{ label: t("rounds"), href: "/org/interviews" }, { label: t("title") }]}
        meta={
          <>
            <Status value={report.status} />
            <Badge tone="warning">{t("needsReview")}</Badge>
            {report.scoring_mode ? <Status value={report.scoring_mode} /> : null}
            {report.external_ref ? (
              <span dir="ltr" className="num-latin text-xs text-muted">
                {report.external_ref}
              </span>
            ) : null}
          </>
        }
      />
      {report.notice === "rules" ? (
        <Alert tone="warning" title={t("rulesTitle")} className="mb-4">
          {t("rulesBody")}
        </Alert>
      ) : null}
      {report.flags?.includes("injection_attempt") ? (
        <Alert tone="warning" title={t("injection")} className="mb-4">
          {t("injectionBody")}
        </Alert>
      ) : null}
      {report.flags?.includes("asr_low_quality") ? (
        <Alert tone="warning" className="mb-4">
          {t("asrLow")}
        </Alert>
      ) : null}
      {report.status === "pending" ? (
        <Alert tone="info">{t("pending")}</Alert>
      ) : (
        <div className="grid gap-6 xl:grid-cols-[1fr_26rem]">
          <div className="flex flex-col gap-4">
            {report.summary ? <p className="text-sm text-muted">{report.summary}</p> : null}
            {report.competencies.map((c) => (
              <Card key={c.competency_id}>
                <CardHeader>
                  <CardTitle className="flex flex-wrap items-center justify-between gap-3">
                    <span>{name(c)}</span>
                    <span className="flex items-center gap-2 text-sm font-normal">
                      {c.score === "insufficient_evidence" ? (
                        <Badge tone="neutral">{t("insufficient")}</Badge>
                      ) : (
                        <>
                          <ScorePips score={c.score} label={name(c)} />
                          <span className="tabular">{f.digits(c.score)}</span>
                        </>
                      )}
                    </span>
                  </CardTitle>
                </CardHeader>
                <CardContent className="flex flex-col gap-3">
                  {c.rationale ? <p className="text-sm">{c.rationale}</p> : null}
                  <ul className="flex flex-col gap-2" aria-label={t("evidence")}>
                    {c.evidence.map((e, i) => (
                      <li
                        key={`${e.segment_id ?? "quote"}-${i}`}
                        className="flex flex-col gap-2 rounded-md bg-surface-2 p-3 text-sm"
                      >
                        <span>«{e.quote}»</span>
                        <span className="flex flex-wrap items-center gap-3 text-xs text-muted">
                          <SourceTimestamp
                            segmentId={
                              transcript.segments.some((s) => s.kind !== "system" && s.id === e.segment_id)
                                ? e.segment_id
                                : null
                            }
                            locale={f.locale}
                            range={`${f.digits(clock(e.start_ms))}–${f.digits(clock(e.end_ms))}`}
                          />
                          {e.verified ? <Badge tone="product">{t("verified")}</Badge> : null}
                          {report.playback_available === true ? (
                            <ClipPlayer
                              sessionId={id}
                              startMs={e.start_ms}
                              label={t("play")}
                              unavailable={t("noRecording")}
                            />
                          ) : null}
                        </span>
                      </li>
                    ))}
                  </ul>
                </CardContent>
              </Card>
            ))}
            {report.probes_asked.length ? (
              <p className="text-xs text-muted">
                {t("probesAsked")}: {report.probes_asked.map((p) => p.probe_id).join("، ")}
              </p>
            ) : null}
            <Card>
              <CardHeader>
                <CardTitle>{t("transcript")}</CardTitle>
              </CardHeader>
              <CardContent>
                <details>
                  <summary className="cursor-pointer text-sm font-medium">{t("showTranscript")}</summary>
                  <ol className="mt-3 flex flex-col gap-2">
                    {transcript.segments
                      .filter((s) => s.kind !== "system")
                      .map((s) => (
                        <li
                          key={s.id}
                          id={`segment-${s.id}`}
                          tabIndex={-1}
                          className="flex scroll-mt-24 flex-wrap items-start justify-between gap-2 rounded-md p-2 text-sm target:bg-surface-2 focus:outline-2 focus:outline-ring sm:flex-nowrap"
                        >
                          <div className="min-w-0 flex-1 basis-56 break-words">
                            <span className="tabular me-2 text-xs text-muted">{f.digits(clock(s.start_ms))}</span>
                            <strong>
                              {s.speaker === "ai"
                                ? "AI"
                                : s.speaker === "interviewer"
                                  ? locale === "fa"
                                    ? "مصاحبه‌گر"
                                    : "Interviewer"
                                  : t("candidate")}
                              :{" "}
                            </strong>
                            {s.text}
                            {s.flags.includes("low_confidence") ? (
                              <Badge tone="warning" className="ms-2">
                                {t("lowConfidence")}
                              </Badge>
                            ) : null}
                            {s.flags.includes("injection_suspect") ? (
                              <Badge tone="danger" className="ms-2">
                                {t("suspect")}
                              </Badge>
                            ) : null}
                            {s.corrected ? <Badge className="ms-2">{t("correctedBadge")}</Badge> : null}
                            <CorrectionHistory
                              locale={f.locale}
                              edits={edits.filter((edit) => edit.segment_id === s.id)}
                            />
                          </div>
                          {canCorrect && s.speaker === "candidate" && s.kind === "answer" ? (
                            <CorrectForm sessionId={id} segmentId={s.id} text={s.text} />
                          ) : null}
                        </li>
                      ))}
                  </ol>
                  <TranscriptFiles
                    id={id}
                    lines={transcript.segments.map(({ speaker, kind, text, start_ms, end_ms }) => ({
                      speaker,
                      kind,
                      text,
                      start_ms,
                      end_ms,
                    }))}
                    labels={{
                      text: t("saveText"),
                      vtt: t("saveSubtitles"),
                      candidate: t("candidate"),
                      note: t("saveNote"),
                    }}
                  />
                </details>
              </CardContent>
            </Card>
          </div>
          <div className="flex flex-col gap-4">
            {canReview ? (
              <ReviewPanel sessionId={id} competencies={report.competencies} current={report.review} />
            ) : null}
            {report.review ? (
              <Card>
                <CardHeader>
                  <CardTitle>{t("currentDecision")}</CardTitle>
                </CardHeader>
                <CardContent className="flex flex-col gap-2 text-sm">
                  <Status value={report.review.decision} />
                  <span className="tabular text-xs text-muted">{f.dateTime(report.review.decided_at)}</span>
                  {report.review.changes.map((c) => (
                    <p key={c.competency_id + c.reason}>
                      {String(c.from)} → {String(c.to)}: {c.reason}
                    </p>
                  ))}
                </CardContent>
              </Card>
            ) : null}
          </div>
        </div>
      )}
    </>
  );
}
