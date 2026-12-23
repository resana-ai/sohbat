"use client";

import { Pencil } from "lucide-react";
import { Button } from "@resana/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@resana/ui/dialog";
import { Field } from "@resana/ui/field";
import { Input, Textarea } from "@resana/ui/input";
import { useTranslations } from "next-intl";
import { useState } from "react";
import { ActionForm, SubmitButton } from "@/components/action-form";
import { correctTranscript } from "../actions";

export function CorrectForm({ sessionId, segmentId, text }: { sessionId: string; segmentId: string; text: string }) {
  const t = useTranslations("report");
  const [open, setOpen] = useState(false);
  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger asChild>
        <Button variant="ghost" size="sm">
          <Pencil aria-hidden /> {t("correct")}
        </Button>
      </DialogTrigger>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{t("correct")}</DialogTitle>
          <DialogDescription>{t("correctHelp")}</DialogDescription>
        </DialogHeader>
        <ActionForm
          action={correctTranscript}
          onSuccess={() => setOpen(false)}
          success={t("corrected")}
          className="flex flex-col gap-4"
        >
          <input type="hidden" name="session_id" value={sessionId} />
          <input type="hidden" name="segment_id" value={segmentId} />
          <Field label={t("correctedText")} required>
            <Textarea name="text" rows={4} defaultValue={text} required />
          </Field>
          <Field label={t("reason")} optional>
            <Input name="reason" maxLength={300} />
          </Field>
          <DialogFooter>
            <SubmitButton>{t("correct")}</SubmitButton>
          </DialogFooter>
        </ActionForm>
      </DialogContent>
    </Dialog>
  );
}
