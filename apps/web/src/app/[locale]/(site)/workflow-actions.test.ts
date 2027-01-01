import {
  createKit,
  duplicateKit,
  archiveKit,
  reopenKit,
  saveKit,
  publishKit,
  previewKit,
  readKit,
  addBankItem,
  deleteBankItem,
  draftFromAd,
} from "./org/kits/actions";
import { blankCompetency, blankQuestion, type KitDoc } from "@/lib/kit";
import { createInterview } from "./org/interviews/actions";
import {
  createLive,
  getCoverage,
  addSegments,
  markCovered,
  saveScorecard,
  interviewerConsent,
  sendConsentLinks,
  startLive,
  stopLive,
} from "./org/live/actions";
import * as practice from "./practice/actions";

import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { translator } from "@/test/intl";

const { refresh, push, toast } = vi.hoisted(() => ({ refresh: vi.fn(), push: vi.fn(), toast: vi.fn() }));
let locale = "en";
vi.mock("next/cache", () => ({ refresh }));
vi.mock("next/navigation", () => ({ redirect: push, notFound: vi.fn(), unstable_rethrow: vi.fn() }));
vi.mock("next/headers", () => ({
  headers: async () => new Headers(),
  cookies: async () =>
    new Map([
      ["sohbat_session", { value: "session-fixture" }],
      ["sohbat_org", { value: "org-fixture" }],
    ]),
}));
vi.mock("next-intl/server", () => ({
  getLocale: async () => locale,
  getTranslations: async (namespace?: string) => translator(namespace, "en"),
}));
vi.mock("@/lib/env", () => ({ env: () => ({ API_INTERNAL_URL: "https://sohbat.test" }) }));
vi.mock("@/i18n/navigation", () => ({ Link: "a", useRouter: () => ({ push }) }));
vi.mock("@resana/ui/toast", () => ({ toast }));

const transport = vi.fn<typeof fetch>();
const reply = (payload: unknown, status = 200) => transport.mockResolvedValueOnce(Response.json(payload, { status }));
const opts = () => transport.mock.calls.at(-1)![1]!;
const body = () => JSON.parse(String(opts().body));
function form(fields: Record<string, string>) {
  const data = new FormData();
  for (const [name, value] of Object.entries(fields)) data.set(name, value);
  return data;
}
beforeEach(() => {
  locale = "en";
  vi.clearAllMocks();
  transport.mockReset();
  vi.stubGlobal("fetch", transport);
});
afterEach(() => vi.unstubAllGlobals());

const path = () => new URL(String(transport.mock.calls.at(-1)![0])).pathname;
const fields = { kit_id: "kit:demo", _idem: crypto.randomUUID() };
const competency = blankCompetency();
const question = blankQuestion(competency.id);
const doc: KitDoc = {
  language: "en",
  duration_min: 25,
  competencies: [competency],
  questions: [question],
  modes: ["text"],
};

it.each(["template", "ad", "blank"])("creates a %s guide with only the chosen source", async (source) => {
  reply({ id: "kit1" });
  await createKit(
    form({ ...fields, title: "Guide", duration_min: "۲۵", source, template_id: "t1", job_text: "Overview" }),
  );
  expect(body()).toEqual({
    title: "Guide",
    duration_min: 25,
    language: "fa",
    ...(source === "template" ? { template_id: "t1" } : source === "ad" ? { job_text: "Overview" } : {}),
  });
  expect(opts().headers).toMatchObject({ "X-Resana-Org": "org-fixture", "Idempotency-Key": fields._idem });
  expect(push).toHaveBeenCalledWith("/en/org/kits/kit1");
});

it.each(["en", "fa"])("keeps the %s interface even when the interview uses another language", async (ui) => {
  locale = ui;
  const prefix = ui === "en" ? "/en" : "";
  const language = ui === "en" ? "fa" : "en";
  const draft = form({ ...fields, language, title: "Design" });
  reply({ id: "kit1" });
  await createKit(draft);
  expect(body().language).toBe(language);
  reply({ id: "copy" });
  await duplicateKit(draft);
  reply({ id: "round" });
  await createInterview(draft);
  reply({ id: "live" });
  await createLive(draft);
  expect(body().language).toBe(language);
  reply({ id: "job1" });
  await practice.importJobAd(form({ language, text: "Design" }));
  reply({});
  await practice.deleteSession(form({ session_id: "session" }));
  expect(push.mock.calls).toEqual([
    [prefix + "/org/kits/kit1"],
    [prefix + "/org/kits/copy"],
    [prefix + "/org/interviews/round"],
    [prefix + "/org/live/live"],
    [prefix + "/practice/job1"],
    [prefix + "/practice"],
  ]);
});

it("records the exact saved draft and keeps the same receipt during a confirmed publish retry", async () => {
  reply({ version: 4 });
  await saveKit(fields.kit_id, 3, "Name", doc);
  expect(opts().method).toBe("PATCH");
  expect(opts().headers).toMatchObject({ "If-Match": '"3"' });
  expect(body()).toEqual({ title: "Name", doc });
  reply({ version: 4 });
  expect(await readKit(fields.kit_id)).toMatchObject({ version: 4 });
  expect(opts().method).toBe("GET");
  reply({}, 409);
  expect(await publishKit(fields.kit_id, 4, fields._idem)).toMatchObject({ ok: false });
  reply({ version: 5 });
  await publishKit(fields.kit_id, 4, fields._idem);
  expect(path()).toBe("/v1/kits/kit%3Ademo/publish");
  for (const [, req] of transport.mock.calls.slice(-2)) {
    expect(req?.headers).toMatchObject({ "If-Match": '"4"', "Idempotency-Key": fields._idem });
  }
  reply({}, 403);
  expect(await readKit(fields.kit_id)).toBeNull();
});

it("requires a version and a receipt before publish", async () => {
  await expect(saveKit("kit", 0, "Name", doc)).rejects.toThrow("version");
  await expect(publishKit("kit", 0, fields._idem)).rejects.toThrow("version");
  await expect(publishKit("kit", 1, "")).rejects.toThrow("request ID");
  expect(transport).not.toHaveBeenCalled();
});

it("returns the interview draft without saving or publishing it", async () => {
  reply({ draft: doc });
  expect(await draftFromAd(fields.kit_id, "Ad", 25)).toMatchObject({ ok: true, data: { draft: doc } });
  expect(path()).toBe("/v1/kits/kit%3Ademo/draft-questions");
  expect(body()).toEqual({ job_text: "Ad", duration_min: 25 });
  expect(transport).toHaveBeenCalledOnce();
});

it("keeps preview, duplication, archive and reopen distinct", async () => {
  const input = form(fields);
  for (const [action, suffix] of [
    [previewKit, "preview-sessions"],
    [duplicateKit, "duplicate"],
    [archiveKit, "archive"],
    [reopenKit, "reopen"],
  ] as const) {
    reply({ id: "copy" });
    await action(input);
    expect(path()).toBe("/v1/kits/kit%3Ademo/" + suffix);
  }
  expect(push).toHaveBeenCalledExactlyOnceWith("/en/org/kits/copy");
});

it.each(["A\nB\nC\nD\nE", "x".repeat(401)])("returns an error instead of truncating bank probes", async (probes) => {
  const result = await addBankItem(form({ competency_name: "Team", probes }));
  expect(result).toMatchObject({
    ok: false,
    error: { status: 422, fields: { probes: expect.stringContaining("400") } },
  });
  expect(transport).not.toHaveBeenCalled();
  expect(refresh).not.toHaveBeenCalled();
});

it("keeps four optional probes and removes the exact bank item selected", async () => {
  reply({});
  await addBankItem(form({ competency_name: "Team", probes: " A \nB\n\nC\nD" }));
  expect(body()).toMatchObject({
    type: "behavioral",
    probes: ["A", "B", "C", "D"].map((text_fa) => ({ text_fa, text_en: "" })),
  });
  reply({});
  await deleteBankItem(form({ item_id: "q1" }));
  expect(opts().method).toBe("DELETE");
  expect(path()).toBe("/v1/question-bank/q1");
});

it("converts a Tehran wall clock once before scheduling", async () => {
  reply({ id: "l1" });
  await createLive(form({ ...fields, kit_version_id: "k1", scheduled_at: "2026-12-30T01:15" }));
  expect(body()).toMatchObject({ scheduled_at: "2026-12-29T21:45:00.000Z", source: "room", language: "fa" });
  expect(push).toHaveBeenCalledWith("/en/org/live/l1");
});

it.each(["bad", "2026-02-31T09:30", "2026-12-31T24:00"])(
  "does not schedule an invalid date %s",
  async (scheduled_at) => {
    expect(await createLive(form({ ...fields, scheduled_at }))).toMatchObject({ ok: false, error: { status: 422 } });
    expect(transport).not.toHaveBeenCalled();
  },
);

it("waits for a successful version read before changing coverage", async () => {
  reply({ type: "offline", status: 503, title: "Try later" }, 503);
  expect(await markCovered("live1", "q1", true)).toMatchObject({ ok: false, error: { status: 503 } });
  expect(transport).toHaveBeenCalledOnce();
  reply({});
  expect(await markCovered("live1", "q1", false)).toMatchObject({ ok: false });
  expect(transport).toHaveBeenCalledTimes(2);
  reply({ version: 6 });
  reply({});
  await markCovered("live1", "q1", false);
  expect(opts().headers).toMatchObject({ "If-Match": '"6"' });
  expect(body()).toEqual({ covered: { q1: false } });
});

it("keeps consent, start, manual coverage, scoring and stop separate", async () => {
  for (const [action, suffix] of [
    [interviewerConsent, "consent"],
    [sendConsentLinks, "consent-links"],
    [startLive, "start"],
    [stopLive, "stop"],
  ] as const) {
    reply({});
    await action(form({ live_id: "l" }));
    expect(path()).toBe("/v1/live-sessions/l/" + suffix);
    if (suffix === "consent") expect(body()).toEqual({ granted: true });
    else expect(opts().body).toBeUndefined();
  }
  reply({}, 403);
  expect(await getCoverage("l")).toBeNull();
  reply({ transcription_allowed: false });
  expect(await getCoverage("l")).toMatchObject({ transcription_allowed: false });
  reply({});
  await addSegments("l", [{ speaker: "interviewer", text: "Note", start_ms: 0, source: "manual", kind: "note" }]);
  expect(body()).toMatchObject([{ source: "manual" }]);
  reply({});
  await saveScorecard("l", [], "Review", false);
  expect(body()).toEqual({ items: [], summary: "Review", submit: false });
});

it("does not combine an imported job and a library template, and retains deliberate omissions", async () => {
  const input = form({ job_import_id: "j", template_id: "t", removed: "first", language: "en", duration_min: "۲۰" });
  input.append("removed", "second");
  reply({});
  await practice.startPractice(input);
  expect(body()).toEqual({
    job_import_id: "j",
    language: "en",
    duration_min: 20,
    mode: "text",
    removed_question_ids: ["first", "second"],
  });
  input.delete("job_import_id");
  reply({});
  await practice.startPractice(input);
  expect(body()).toMatchObject({ template_id: "t" });
  reply({ id: "copy" });
  await practice.importJobAd(form({ text: "Ad" }));
  expect(push).toHaveBeenCalledWith("/en/practice/copy");
});

it("retries one practice question and changes audio retention only on explicit request", async () => {
  const input = form({ session_id: "session", question_id: "q", rating: "۳", reason: "notes" });
  reply({});
  await practice.retryQuestion(input);
  expect(body()).toEqual({ question_id: "q" });
  reply({});
  await practice.rateFeedback(input);
  expect(body()).toEqual({ rating: 3, reason: "notes" });
  reply({});
  await practice.keepAudio(input);
  expect(path()).toMatch(/session\/keep-audio$/);
  reply({});
  await practice.deleteSession(input);
  expect(opts().method).toBe("DELETE");
  expect(push).toHaveBeenCalledWith("/en/practice");
});

it("uses one selected plan revision when a person changes a reminder schedule", async () => {
  const input = form({ interview_date: "2027-01-01", plan_id: "plan", version: "8", free_weekdays: "2" });
  input.append("free_weekdays", "4");
  reply({});
  await practice.createPlan(input);
  expect(body()).toMatchObject({ free_weekdays: [2, 4], reminder_time: "18:00" });
  reply({});
  await practice.patchPlan(input);
  expect(opts().headers).toMatchObject({ "If-Match": '"8"' });
  reply({});
  await practice.deletePlan(input);
  expect(opts().method).toBe("DELETE");
});
