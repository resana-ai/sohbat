import type { KitView } from "./kit";

export type KitDraft = Pick<KitView, "title" | "doc">;
export type Part = "name" | "language" | "duration" | "modes" | "guide";

// A question refers to a competency. Copy these two arrays as one unit so no
// question can end up referring to a deleted row after a concurrent revision.
function guide({ doc }: KitDraft) {
  return { competencies: doc.competencies, questions: doc.questions };
}

export function compareKitDrafts(base: KitDraft, mine: KitDraft, current: KitDraft) {
  const conflicts: Part[] = [];
  const changed: Part[] = [];
  function merge<T>(key: Part, before: T, local: T, latest: T) {
    const theirs = JSON.stringify(latest);
    const original = JSON.stringify(before);
    const edited = JSON.stringify(local);
    if (theirs !== original) changed.push(key);
    if (edited === original || edited === theirs) return latest;
    if (theirs !== original) conflicts.push(key);
    return local;
  }
  const merged = {
    title: merge("name", base.title, mine.title, current.title),
    doc: {
      ...current.doc,
      language: merge("language", base.doc.language, mine.doc.language, current.doc.language),
      duration_min: merge("duration", base.doc.duration_min, mine.doc.duration_min, current.doc.duration_min),
      modes: merge("modes", base.doc.modes, mine.doc.modes, current.doc.modes),
      ...merge("guide", guide(base), guide(mine), guide(current)),
    },
  };
  return { merged, conflicts, changed };
}

/** Dynamic IDs are data, including when called as server actions. */
export function kitPath(id: unknown): string {
  if (typeof id !== "string" || !/^[a-zA-Z0-9_-][a-zA-Z0-9_.:-]{0,254}$/.test(id)) {
    throw new TypeError("Invalid interview template reference");
  }
  return "/v1/kits/" + encodeURIComponent(id);
}
