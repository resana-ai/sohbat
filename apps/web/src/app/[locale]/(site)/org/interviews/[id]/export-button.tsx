"use client";

import { Button } from "@resana/ui/button";
import { toast } from "@resana/ui/toast";
import { useTransition } from "react";
import type { FormAction } from "@/lib/action-result";

/** Makes the CSV (status, competency scores and the human decision, no transcripts) and opens it. */
export function ExportButton({
  action,
  interviewId,
  label,
}: {
  action: FormAction;
  interviewId: string;
  label: string;
}) {
  const [pending, start] = useTransition();
  return (
    <Button
      variant="outline"
      loading={pending}
      onClick={() =>
        start(async () => {
          const form = new FormData();
          form.set("interview_id", interviewId);
          const result = await action(form);
          const url = result.ok ? (result.data as { url?: string | null } | undefined)?.url : null;
          if (url) window.open(url, "_blank", "noopener");
          else if (!result.ok) toast({ title: result.error.title, tone: "danger" });
        })
      }
    >
      {label}
    </Button>
  );
}
