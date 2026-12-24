import type { api } from "./api/client";
import { optional } from "./api/server";

export interface ScorecardChoice {
  id: string;
  kit_id: string;
  version: number;
  title: string;
  role_en: string | null;
  role_fa: string | null;
  duration_min: number;
  language: "fa" | "en";
  published_at: string;
  status: "published" | "retired";
}
export interface ScorecardPage {
  items: ScorecardChoice[];
  total: number;
  next_cursor: string | null;
}

export function scorecardPage(client: Awaited<ReturnType<typeof api>>, query: Record<string, string> = {}) {
  return client.GET<ScorecardPage>("/v1/kit-versions", { params: { query: { ...query, limit: 12 } } });
}

export async function publishedKits(client: Awaited<ReturnType<typeof api>>) {
  return optional(await scorecardPage(client));
}
