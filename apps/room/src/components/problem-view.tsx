"use client";

import { RefreshCw } from "lucide-react";
import { Alert } from "@resana/ui/alert";
import { Button } from "@resana/ui/button";
import { useTranslations } from "next-intl";
import { ApiProblem, type Problem, problemSlug } from "@/lib/api";

/** What a candidate sees when a link cannot be used: what happened and what to do next. */
export function ProblemView({ problem, onRetry }: { problem: Problem | null; onRetry?: () => void }) {
  const t = useTranslations("invite");
  const slug = problem && problemSlug(problem);
  const known = slug && t.has(`problem_${slug}` as never);
  const key = known ? `problem_${slug}` : "problem_other";
  const retryable = !problem || problem.status >= 500 || problem.status === 429 || !known;
  return (
    <div className="mx-auto max-w-xl pt-6">
      <Alert
        tone={known && problem && problem.status < 500 ? "warning" : "danger"}
        title={t(key as never)}
        action={
          retryable && onRetry ? (
            <Button size="sm" variant="outline" onClick={onRetry}>
              <RefreshCw aria-hidden /> {t("retry")}
            </Button>
          ) : undefined
        }
      >
        {t(`${key}Body` as never)}
        {problem?.trace_id ? (
          <span className="num-latin mt-1 block text-xs text-muted">{t("trace", { id: problem.trace_id })}</span>
        ) : null}
      </Alert>
    </div>
  );
}

export function asProblem(error: unknown): Problem {
  if (error instanceof ApiProblem) return error.problem;
  return { type: "about:blank", title: "network", status: 0, code: "network" };
}
