"use client";
import { Pause, Play, RotateCcw, Timer, Download } from "lucide-react";
import { useEffect, useState } from "react";
import type { TemplateSummary } from "@/lib/types";

type Role = Pick<TemplateSummary, "id" | "title_fa" | "title_en" | "summary_fa" | "summary_en">;
export function InterviewRehearsal({ roles, fa }: { roles: Role[]; fa: boolean }) {
  const [id, setId] = useState("");
  const role = roles.find((r) => r.id === id) ?? roles[0];
  const [notes, setNotes] = useState(["", "", "", ""]);
  const [step, setStep] = useState(0);
  const [seconds, setSeconds] = useState(120);
  const [running, setRunning] = useState(false);
  useEffect(() => {
    if (!running || seconds === 0) return;
    const timer = window.setTimeout(() => setSeconds((left) => Math.max(0, left - 1)), 1000);
    return () => window.clearTimeout(timer);
  }, [running, seconds]);
  if (!role) return null;
  const title = (r: Role) => (fa ? r.title_fa : r.title_en) || r.title_fa;
  const labels = fa ? ["موقعیت", "مسئولیت", "اقدام", "نتیجه"] : ["Situation", "Task", "Action", "Result"];
  const hints = fa
    ? [
        "یک موقعیت واقعی و مرتبط با این نقش را شرح دهید.",
        "چه مسئولیتی داشتید؟",
        "خودتان چه کارهایی انجام دادید؟",
        "نتیجه را با یک عدد یا شاهد مشخص کنید.",
      ]
    : [
        "Describe a real situation relevant to this role.",
        "What were you responsible for?",
        "What specific actions did you take?",
        "What changed? Add a measurable result.",
      ];
  const timerText = [Math.floor(seconds / 60), seconds % 60].map((x) => String(x).padStart(2, "0")).join(":");
  const exportText = [title(role), ...notes.map((note, i) => labels[i] + "\n" + note)].join("\n\n");
  return (
    <section className="workbench">
      <header>
        <Timer aria-hidden />
        <div>
          <h2>{fa ? "تمرین دو دقیقه‌ای پاسخ رفتاری" : "Two-minute STAR rehearsal"}</h2>
          <p>
            {fa
              ? "چهار نکته بنویسید و پاسخ را با صدای بلند تمرین کنید. صدا ضبط نمی‌شود و یادداشت‌ها در این صفحه می‌مانند."
              : "Outline one story, then rehearse aloud. No recording. Notes stay on this page."}
          </p>
        </div>
      </header>
      <div className="wb-row">
        <label className="grow">
          {fa ? "نقش مصاحبه" : "Interview role"}
          <select
            value={role.id}
            onChange={(e) => {
              setId(e.target.value);
              setStep(0);
              setSeconds(120);
              setRunning(false);
            }}
          >
            {roles.map((r) => (
              <option key={r.id} value={r.id}>
                {title(r)}
              </option>
            ))}
          </select>
        </label>
        <output dir="ltr" className="text-2xl font-bold tabular-nums" aria-live="off">
          {timerText}
        </output>
        <button
          type="button"
          onClick={() => {
            if (!seconds) setSeconds(120);
            setRunning(!running || !seconds);
          }}
        >
          {running && seconds > 0 ? <Pause aria-hidden /> : <Play aria-hidden />}
          {running && seconds > 0 ? (fa ? "مکث" : "Pause") : fa ? "شروع" : "Start"}
        </button>
        <button
          type="button"
          aria-label={fa ? "تنظیم دوباره زمان" : "Reset timer"}
          onClick={() => {
            setSeconds(120);
            setRunning(false);
          }}
        >
          <RotateCcw aria-hidden />
        </button>
      </div>
      <p>{fa ? role.summary_fa : role.summary_en}</p>
      <div className="wb-row">
        {labels.map((label, i) => (
          <button type="button" key={label} aria-pressed={i === step} onClick={() => setStep(i)}>
            {notes[i]?.trim() ? "✓ " : ""}
            {label}
          </button>
        ))}
      </div>
      <label>
        {hints[step]}
        <textarea
          rows={3}
          value={notes[step] ?? ""}
          onChange={(e) => setNotes(notes.map((v, i) => (i === step ? e.target.value : v)))}
        />
      </label>
      <div className="wb-row">
        {notes.some((n) => n.trim()) ? (
          <a download="sohbat-star.txt" href={"data:text/plain;charset=utf-8," + encodeURIComponent(exportText)}>
            <Download aria-hidden />
            {fa ? "ذخیرهٔ یادداشت" : "Save notes"}
          </a>
        ) : null}
        <a href={(fa ? "" : "/en") + "/practice/" + role.id}>{fa ? "تمرین کامل نقش" : "Full role practice"}</a>
      </div>
    </section>
  );
}
