"use client";

import { Braces, CornerDownLeft, LoaderCircle, Play, Terminal } from "lucide-react";
import { useTranslations } from "next-intl";
import { useEffect, useRef, useState } from "react";
import { ApiProblem, call, type Joined } from "@/lib/api";

const languages = {
  python: "Python",
  javascript: "JavaScript",
  typescript: "TypeScript",
  go: "Go",
  java: "Java",
  cpp: "C++",
  php: "PHP",
  sql: "SQL",
};
interface Run {
  id: string;
  status: string;
  verdict?: string;
  cases?: { stdout?: string; stderr?: string }[];
  compile_output?: string;
  cpu_ms?: number;
}

export function CodeWorkbench({
  joined,
  question,
  remaining,
  onInsert,
}: {
  joined: Joined;
  question: string;
  remaining: number;
  onInsert: (text: string) => void;
}) {
  const t = useTranslations("coding");
  const [language, setLanguage] = useState("python");
  const [source, setSource] = useState("");
  const [stdin, setStdin] = useState("");
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState("");
  const [result, setResult] = useState<Run | null>(null);
  const active = useRef<AbortController | null>(null);
  useEffect(() => () => active.current?.abort(), []);
  function clear() {
    setNote("");
    setResult(null);
  }
  async function execute() {
    if (active.current || !source.trim()) return;
    const controller = new AbortController();
    active.current = controller;
    const path = `/sessions/${joined.session_id}/code-runs`;
    const request = { bearer: joined.session_token, signal: controller.signal };
    clear();
    setBusy(true);
    try {
      const start = await call<Run>(path, {
        ...request,
        method: "POST",
        json: { language, source, stdin, question_id: question },
      });
      for (let n = 0; n < 18; n++) {
        await new Promise((resolve) => setTimeout(resolve, n ? 1100 : 480));
        if (controller.signal.aborted) return;
        const run = await call<Run>(
          `${path}/${encodeURIComponent(start.id)}?question_id=${encodeURIComponent(question)}`,
          request,
        );
        if (run.status === "done" || run.status === "error") {
          setResult(run);
          if (run.status === "error") setNote(t("error"));
          return;
        }
      }
      setNote(t("timeout"));
    } catch (error) {
      if (!controller.signal.aborted)
        setNote(t(error instanceof ApiProblem && error.problem.status === 429 ? "quota" : "error"));
    } finally {
      active.current = null;
      if (!controller.signal.aborted) setBusy(false);
    }
  }
  const output = [result?.compile_output, result?.cases?.[0]?.stdout, result?.cases?.[0]?.stderr]
    .filter(Boolean)
    .join("\n");
  return (
    <section className="code-studio" aria-label={t("label")}>
      <header>
        <h2>
          <Braces size={18} aria-hidden />
          {t("label")}
        </h2>
        <select
          aria-label={t("language")}
          dir="ltr"
          value={language}
          disabled={busy}
          onChange={(e) => {
            setLanguage(e.target.value);
            clear();
          }}
        >
          {Object.entries(languages).map(([id, name]) => (
            <option key={id} value={id}>
              {name}
            </option>
          ))}
        </select>
      </header>
      <textarea
        aria-label={t("source")}
        value={source}
        rows={8}
        dir="ltr"
        maxLength={6000}
        autoComplete="off"
        spellCheck={false}
        disabled={busy}
        placeholder={t("placeholder")}
        onChange={(e) => {
          setSource(e.target.value);
          clear();
        }}
      />
      <details>
        <summary>{t("stdin")}</summary>
        <textarea
          aria-label={t("stdin")}
          value={stdin}
          rows={2}
          dir="ltr"
          spellCheck={false}
          disabled={busy}
          maxLength={8000}
          onChange={(e) => {
            setStdin(e.target.value);
            clear();
          }}
        />
      </details>
      <div className="code-actions">
        <button type="button" disabled={busy || !source.trim()} onClick={() => void execute()}>
          {busy ? (
            <LoaderCircle size={15} className="motion-safe:animate-spin" aria-hidden />
          ) : (
            <Play size={15} aria-hidden />
          )}
          {t(busy ? "running" : "run")}
        </button>
        <button
          type="button"
          disabled={busy || !source.trim() || source.length > remaining}
          onClick={() => {
            onInsert(source);
            setNote(t("added"));
          }}
        >
          <CornerDownLeft size={15} aria-hidden />
          {t("insert")}
        </button>
      </div>
      <p>{t(source.length > remaining ? "limit" : "privacy")}</p>
      <div role="status">
        {note && <p>{note}</p>}
        {result && result.status === "done" && (
          <>
            <h3>
              <Terminal size={15} aria-hidden />
              {t("output")}{" "}
              <bdi>
                {result.verdict} {result.cpu_ms != null && `· ${result.cpu_ms} ms`}
              </bdi>
            </h3>
            <pre dir="ltr">{output || t("empty")}</pre>
          </>
        )}
      </div>
    </section>
  );
}
