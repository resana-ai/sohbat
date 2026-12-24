/** The kit document the builder edits (mirrors the API's KitDoc). */
export interface Anchor {
  fa: string;
  en: string;
}
export interface Probe {
  id: string;
  text_fa: string;
  text_en: string;
}
export interface Competency {
  id: string;
  name_fa: string;
  name_en: string;
  anchors: Record<"1" | "2" | "3" | "4", Anchor>;
  weight: number;
}
export interface Question {
  id: string;
  competency_id: string;
  text_fa: string;
  text_en: string;
  type: "behavioral" | "technical" | "situational";
  time_limit_sec: number;
  max_probes: number;
  probes: Probe[];
}
export interface KitDoc {
  language: "fa" | "en";
  duration_min: number;
  modes: string[];
  competencies: Competency[];
  questions: Question[];
}
export interface Finding {
  question_id: string;
  category: string;
  severity: "blocking" | "warning";
  match: string;
  suggestion_fa: string;
  suggestion_en: string;
}
export interface LintView {
  status: "clear" | "warning" | "blocked";
  blocking: Finding[];
  warnings: Finding[];
}
export interface KitView {
  id: string;
  title: string;
  language: "fa" | "en";
  status: string;
  duration_min: number;
  version: number;
  current_version_id: string | null;
  doc: KitDoc;
  lint: LintView;
  publish_problems: string[];
  current_version?: { version: number; hash: string; published_at: string; audio_status: string };
}

const uid = () => Math.random().toString(36).slice(2, 10);
export const newId = (prefix: string) => `${prefix}_${uid()}`;

export function blankCompetency(): Competency {
  const blank = { fa: "", en: "" };
  return {
    id: newId("cmp"),
    name_fa: "",
    name_en: "",
    anchors: { "1": { ...blank }, "2": { ...blank }, "3": { ...blank }, "4": { ...blank } },
    weight: 1,
  };
}
export function blankQuestion(competencyId: string): Question {
  return {
    id: newId("q"),
    competency_id: competencyId,
    text_fa: "",
    text_en: "",
    type: "behavioral",
    time_limit_sec: 150,
    max_probes: 2,
    probes: [],
  };
}
