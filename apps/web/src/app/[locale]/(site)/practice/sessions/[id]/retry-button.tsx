"use client";

import { Button } from "@resana/ui/button";
import { useState, useTransition } from "react";
import type { ActionResult, FormAction } from "@/lib/action-result";

/** "Try this question again": makes a short session and walks into its room. */
export function RetryButton({
  sessionId,
  questionId,
  action,
  label,
  hint,
}: {
  sessionId: string;
  questionId: string;
  action: FormAction;
  label: string;
  hint: string;
}) {
  const [pending, start] = useTransition();
  const [error, setError] = useState<string | null>(null);
  return (
    <div className="flex flex-wrap items-center gap-3">
      <Button
        variant="outline"
        size="sm"
        loading={pending}
        onClick={() =>
          start(async () => {
            const form = new FormData();
            form.set("session_id", sessionId);
            form.set("question_id", questionId);
            const result: ActionResult = await action(form);
            if (result.ok) {
              const url = (result.data as { room_url?: string } | undefined)?.room_url;
              if (url) window.location.assign(url);
            } else setError(result.error.title);
          })
        }
      >
        {label}
      </Button>
      <span className="text-xs text-muted">{error ?? hint}</span>
    </div>
  );
}
