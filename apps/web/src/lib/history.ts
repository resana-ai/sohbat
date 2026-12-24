import { isProblem, type Result } from "@/lib/api/client";
import { unwrap } from "@/lib/api/server";
import type { Page } from "@/lib/types";

/** A stale bookmark should offer a route back to recent activity. Never
 * present permission failures or an outage as an empty history. */
export function historyPage<T>(result: Result<Page<T>>, cursor: string | undefined): Page<T> {
  if (
    cursor &&
    result.response.status === 400 &&
    isProblem(result.error) &&
    ["invalid_cursor", "invalid-cursor"].includes(result.error.code)
  ) {
    return { items: [] };
  }
  return unwrap(result);
}

/** Mirror the 14-day review window. The API rechecks it at submission. */
export function canRequestReview(endedAt: string | null, now: number): boolean {
  if (!endedAt) return false;
  const age = now - Date.parse(endedAt);
  return age >= 0 && age <= 14 * 24 * 60 * 60 * 1000;
}
