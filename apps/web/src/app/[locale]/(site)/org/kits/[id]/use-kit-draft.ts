"use client";

import { toast } from "@resana/ui/toast";
import { unstable_rethrow } from "next/navigation";
import { useTranslations } from "next-intl";
import { useEffect, useRef, useState, useTransition } from "react";
import type { ActionResult } from "@/lib/action-result";
import type { KitDoc, KitView, LintView } from "@/lib/kit";
import { compareKitDrafts, type KitDraft } from "@/lib/kit-draft";
import { draftFromAd, publishKit, readKit, saveKit } from "../actions";

type Preview = { draft: KitDoc; notice: string | null; lint: LintView };

export function useKitDraft(kit: KitView) {
  const t = useTranslations("kits");
  const [saved, setSaved] = useState(kit);
  const [title, changeTitle] = useState(kit.title);
  const [doc, changeDoc] = useState(kit.doc);
  const [ad, changeAd] = useState("");
  const [preview, setPreview] = useState<Preview | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [pending, start] = useTransition();
  const [confirm, setConfirm] = useState(false);
  const [error, setError] = useState("");
  const [newer, setNewer] = useState<KitView | null>(null);
  const [retry, setRetry] = useState(false);
  const [backup, setBackup] = useState<KitDraft | null>(null);
  const revision = useRef(0);
  const receipt = useRef<{ version: number; id: string } | null>(null);
  const dirty = title !== saved.title || JSON.stringify(doc) !== JSON.stringify(saved.doc);
  const lint = saved.lint;
  const comparison = newer && compareKitDrafts(saved, { title, doc }, newer);
  const ready =
    !pending &&
    !dirty &&
    !newer &&
    !retry &&
    !preview &&
    saved.status === "draft" &&
    !saved.publish_problems.length &&
    lint.status !== "blocked";

  useEffect(() => {
    if (!dirty) return;
    const warn = (event: BeforeUnloadEvent) => event.preventDefault();
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [dirty]);

  const changed = () => {
    revision.current += 1;
    setPreview(null);
    setBackup(null);
    setError("");
    setConfirm(false);
  };
  const edit = (next: KitDoc) => {
    changed();
    changeDoc(next);
  };
  const setTitle = (next: string) => {
    changed();
    changeTitle(next);
  };
  const setAd = (next: string) => {
    changeAd(next);
    setPreview(null);
  };
  const run = (work: () => Promise<void>) => {
    if (pending) return;
    start(async () => {
      setError("");
      try {
        await work();
      } catch (cause) {
        unstable_rethrow(cause);
        setConfirm(false);
        setError(t("unavailable"));
      }
    });
  };

  const latest = async () => {
    setRetry(true);
    const value = await readKit(kit.id);
    if (!value) {
      setError(t("recoverFailed"));
      return;
    }
    setRetry(false);
    setNewer(value);
  };
  const failed = async (result: Extract<ActionResult, { ok: false }>) => {
    setConfirm(false);
    if (result.error.status === 412 || [409, 428].includes(result.error.status)) {
      await latest();
      return;
    }
    setError(result.error.detail || result.error.title || t("noSave"));
  };

  // Combining is local only. Another explicit save checks the newer revision
  // again. Loading the server copy keeps an undo until editing or moving on.
  const recover = (keepEdits: boolean) => {
    if (!newer || !comparison || newer.status !== "draft") return;
    changed();
    const choice = keepEdits ? comparison.merged : newer;
    if (!keepEdits && dirty) setBackup({ title, doc });
    changeTitle(choice.title);
    changeDoc(choice.doc);
    setSaved(newer);
    setNewer(null);
    setNotice(keepEdits ? "recovered" : null);
  };
  const undo = () => {
    if (!backup) return;
    changed();
    changeTitle(backup.title);
    changeDoc(backup.doc);
    setNotice("recovered");
  };
  const save = () =>
    run(async () => {
      if (newer || retry) return;
      if (!dirty) {
        // A GET computes the lint and returns its exact revision. Never label
        // an obsolete document with the result for a newer saved one.
        const current = await readKit(kit.id);
        if (!current) {
          setError(t("unavailable"));
          return;
        }
        if (current.version !== saved.version || current.status !== "draft") {
          setNewer(current);
          return;
        }
        setSaved(current);
        toast({ title: t("fairSaved"), tone: "success" });
        return;
      }
      if (
        title.trim().length < 2 ||
        title.length > 200 ||
        !Number.isInteger(doc.duration_min) ||
        doc.duration_min < 5 ||
        doc.duration_min > 60
      ) {
        setError(t("invalidDraft"));
        return;
      }
      const at = revision.current;
      const result = await saveKit(kit.id, saved.version, title, doc);
      if (!result.ok) {
        await failed(result);
        return;
      }
      if (!result.data) {
        setError(t("noSave"));
        return;
      }
      setSaved(result.data);
      if (at !== revision.current) return;
      changeTitle(result.data.title);
      changeDoc(result.data.doc);
      setNotice(null);
      setBackup(null);
      toast({ title: t("saved"), tone: "success" });
    });

  const draft = () =>
    run(async () => {
      const at = revision.current;
      const result = await draftFromAd(kit.id, ad, doc.duration_min);
      if (!result.ok) {
        await failed(result);
        return;
      }
      if (at === revision.current && result.data) setPreview(result.data);
    });
  const useDraft = () => {
    if (!preview) return;
    edit({ ...preview.draft, language: doc.language });
    setBackup({ title, doc });
    setNotice(preview.notice);
  };
  const publish = () => {
    if (!ready || !confirm) return;
    run(async () => {
      if (receipt.current?.version !== saved.version) {
        receipt.current = { version: saved.version, id: crypto.randomUUID() };
      }
      const result = await publishKit(kit.id, saved.version, receipt.current.id);
      setConfirm(false);
      if (!result.ok) {
        await failed(result);
        return;
      }
      receipt.current = null;
      setSaved((current) => ({ ...current, status: "published" }));
      toast({ title: t("published"), tone: "success" });
    });
  };

  return {
    title,
    setTitle,
    doc,
    edit,
    ad,
    setAd,
    lint,
    notice,
    dirty,
    pending,
    error,
    saved,
    newer,
    comparison,
    ready,
    retry,
    recover,
    tryAgain: () => run(latest),
    preview,
    draft,
    useDraft,
    dismissDraft: () => setPreview(null),
    save,
    confirm,
    setConfirm,
    publish,
    canUndo: !!backup,
    undo,
  };
}
