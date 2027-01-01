"use client";

import { Button } from "@resana/ui/button";
import { Check, Copy, X } from "lucide-react";
import { useTranslations } from "next-intl";
import { unstable_rethrow } from "next/navigation";
import { useEffect, useRef, useState, type ReactNode } from "react";
import { useFormStatus } from "react-dom";
import type { FormAction } from "@/lib/action-result";

type Row = { csv_row?: number; status: string; link?: string };
type Failed = { reason: string; row?: number; csv_row?: number };
export type InviteReceipt = { items: Row[]; skipped: Failed[]; row_errors?: Failed[] };

function CopyInvitation({ link, row }: { link: string; row?: number }) {
  const t = useTranslations("interviews");
  const [state, setState] = useState<"ready" | "copied" | "failed">("ready");
  async function copy() {
    try {
      await navigator.clipboard.writeText(link);
      setState("copied");
    } catch {
      setState("failed");
    }
  }
  return (
    <li>
      <Button type="button" size="sm" variant="outline" onClick={copy}>
        {state === "copied" ? <Check aria-hidden /> : <Copy aria-hidden />}
        <span aria-live="polite">
          {row ? t("sourceRow", { row }) + " · " : null}
          {state === "copied" ? t("linkCopied") : t("copyPrivate")}
        </span>
      </Button>
      {state === "failed" ? <p role="alert">{t("copyFailed")}</p> : null}
    </li>
  );
}

const reasonKeys: Record<
  string,
  "duplicateRow" | "missingContact" | "missingName" | "phoneRequired" | "emailRequired" | "badColumns"
> = {
  duplicate: "duplicateRow",
  "missing-name-or-contact": "missingContact",
  "missing-contact": "missingContact",
  "missing-name": "missingName",
  "phone-required": "phoneRequired",
  "invalid-phone": "phoneRequired",
  "email-required": "emailRequired",
  "extra-columns": "badColumns",
};

function InviteFields({ children, locked }: { children: ReactNode; locked: boolean }) {
  const { pending } = useFormStatus();
  return (
    <fieldset disabled={pending || locked} className="flex min-w-0 flex-col gap-4">
      {children}
    </fieldset>
  );
}

/** Only explicit copy clicks put the individual invitation on the clipboard. */
export function InvitationForm({
  action,
  children,
  bulk = false,
}: {
  action: FormAction<InviteReceipt>;
  children: ReactNode;
  bulk?: boolean;
}) {
  const t = useTranslations("interviews");
  const [receipt, setReceipt] = useState<InviteReceipt>();
  const [error, setError] = useState<string>();
  const key = useRef<string | null>(null);
  const [draft, setDraft] = useState(0);
  const feedback = useRef<HTMLDivElement>(null);
  const form = useRef<HTMLFormElement>(null);

  useEffect(() => {
    const clear = () => setReceipt(undefined);
    window.addEventListener("pagehide", clear);
    return () => window.removeEventListener("pagehide", clear);
  }, []);
  useEffect(() => {
    if (receipt || error) feedback.current?.focus();
  }, [receipt, error]);

  async function submit(values: FormData) {
    setError(undefined);
    setReceipt(undefined);
    try {
      values.set("_idem", (key.current ??= crypto.randomUUID()));
      const result = await action(values);
      if (!result.ok) {
        setError(result.error.title);
        return;
      }
      const data = result.data;
      if (!data || !Array.isArray(data.items) || !Array.isArray(data.skipped)) {
        setError(t("missingReceipt"));
        return;
      }
      // Only rotate the key once the user can inspect a receipt.
      key.current = null;
      // Show the fresh fields and the receipt in the same render. A partial
      // result leaves the source rows in place for the next correction.
      if (data.items.length && !data.skipped.length && !data.row_errors?.length) {
        setDraft((version) => version + 1);
      }
      setReceipt(data);
    } catch (error) {
      unstable_rethrow(error);
      setError(t("retryInvite"));
    }
  }

  const links = receipt?.items.filter((row) => !!row.link) ?? [];
  const issues = [...(receipt?.skipped ?? []), ...(receipt?.row_errors ?? [])];
  const sent = receipt?.items.filter((row) => row.status === "sent" && !row.link).length ?? 0;
  return (
    <>
      <form
        action={submit}
        ref={form}
        onInput={() => {
          key.current = null;
          setReceipt(undefined);
          setError(undefined);
        }}
        onResetCapture={(event) => event.preventDefault()}
      >
        <InviteFields key={draft} locked={links.length > 0}>
          {children}
        </InviteFields>
      </form>
      <div tabIndex={-1} ref={feedback} className="mt-3 space-y-2 text-sm">
        {error ? <p role="alert">{error}</p> : null}
        {receipt ? (
          <>
            <p role="status">
              {t("receiptSummary", {
                links: links.length,
                sent,
                pending: receipt.items.length - sent - links.length,
                skipped: issues.length,
              })}
            </p>
            {links.length > 0 ? (
              <>
                <p>{t("privateHint")}</p>
                <ul className="max-h-72 space-y-2 overflow-y-auto p-1">
                  {links.map((row, index) =>
                    row.link && (!bulk || (Number.isInteger(row.csv_row) && Number(row.csv_row) >= 2)) ? (
                      <CopyInvitation link={row.link} row={row.csv_row} key={index} />
                    ) : (
                      <li key={index}>{t("missingRow")}</li>
                    ),
                  )}
                </ul>
              </>
            ) : null}
            {issues.length > 0 ? (
              <ul className="max-h-60 space-y-1 overflow-y-auto">
                {issues.map((issue, index) => {
                  const row = issue.csv_row ?? issue.row;
                  return (
                    <li key={index}>
                      {bulk && row ? t("sourceRow", { row }) + " · " : null}
                      {t(reasonKeys[issue.reason] ?? "invalidRow")}
                    </li>
                  );
                })}
              </ul>
            ) : null}
            <Button
              type="button"
              variant="ghost"
              size="sm"
              onClick={() => {
                setReceipt(undefined);
                requestAnimationFrame(() =>
                  form.current?.querySelector<HTMLElement>("input:not([type=hidden]),textarea")?.focus(),
                );
              }}
            >
              <X aria-hidden />
              {t("dismissReceipt")}
            </Button>
          </>
        ) : null}
      </div>
    </>
  );
}
