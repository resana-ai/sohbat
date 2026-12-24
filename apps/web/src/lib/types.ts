/** Shapes of the API answers the pages read (the API sends plain JSON documents). */

export interface Page<T> {
  items: T[];
  next_cursor?: string | null;
}

export interface TemplateSummary {
  id: string;
  role: string;
  title_fa: string;
  title_en: string;
  type: "behavioral" | "technical" | "mixed";
  summary_fa: string;
  summary_en: string;
  default_duration_min: number;
  competencies?: { id: string; name_fa: string; name_en: string }[];
  questions?: number;
}

export interface PracticeSession {
  id: string;
  status: string;
  language: string;
  mode: string;
  template_id: string | null;
  created_at: string;
  ended_at: string | null;
  feedback_ready: boolean;
  questions: number;
  retry_of: string | null;
  keep_audio_until: string | null;
}

export interface FeedbackItem {
  question_id: string;
  question_fa?: string;
  question_en?: string;
  competency: { key: string; name_fa: string; name_en: string };
  score: number | null;
  quotes: { quote: string; start_ms: number; end_ms: number; verified: boolean }[];
  strengths: string[];
  improvements: string[];
  better_answer: string | null;
  ask_for_detail: boolean;
  star: { situation?: boolean; task?: boolean; action?: boolean; result?: boolean; has_number?: boolean };
  metrics: { words?: number; filler_words?: number; words_per_minute?: number | null };
  source: string;
  previous?: { score: number | null; quotes: { quote: string }[]; star: Record<string, boolean> };
}

export interface Feedback {
  session_id: string;
  status: string;
  notice: string | null;
  items: FeedbackItem[];
}

export interface Plan {
  id: string;
  template_id: string | null;
  interview_date: string;
  daily_minutes: number;
  free_weekdays: number[];
  focus_competencies: string[];
  channel: string;
  reminder_time: string;
  status: string;
  days: { date: string; minutes: number; kind: string; focus: string[]; done: boolean }[];
  version: number;
}

export interface Progress {
  sessions: number;
  competencies: {
    key: string;
    name_fa: string;
    name_en: string;
    latest: number | null;
    first: number | null;
    points: { date: string; score: number }[];
  }[];
}
