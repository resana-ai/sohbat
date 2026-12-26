import { useState } from "react";
import { act, render } from "@testing-library/react";
import { NextIntlClientProvider } from "next-intl";
import { DateTimeField, TimeField } from "@/components/date-time-field";
import { MESSAGES } from "@/test/intl";
import { blankCompetency, blankQuestion, type KitView } from "@/lib/kit";
import { KitBuilder } from "./org/kits/[id]/kit-builder";
import { LiveConsole } from "./org/live/[id]/live-console";
import { ScorecardEditor, type Scorecard } from "./org/live/[id]/scorecard-editor";
import { ReviewPanel } from "./org/sessions/[id]/review-panel";
import { fireEvent, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { renderUI, translator } from "@/test/intl";

const { refresh, push, toast } = vi.hoisted(() => ({ refresh: vi.fn(), push: vi.fn(), toast: vi.fn() }));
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
  getLocale: async () => "en",
  getTranslations: async (namespace?: string) => translator(namespace, "en"),
}));
vi.mock("@/lib/env", () => ({ env: () => ({ API_INTERNAL_URL: "https://sohbat.test" }) }));
vi.mock("@/i18n/navigation", () => ({ Link: "a", useRouter: () => ({ push }) }));
vi.mock("@resana/ui/toast", () => ({ toast }));

const transport = vi.fn<typeof fetch>();
const reply = (payload: unknown, status = 200) => transport.mockResolvedValueOnce(Response.json(payload, { status }));
const opts = () => transport.mock.calls.at(-1)![1]!;
const body = () => JSON.parse(String(opts().body));
beforeEach(() => {
  vi.clearAllMocks();
  transport.mockReset();
  vi.stubGlobal("fetch", transport);
});
afterEach(() => vi.unstubAllGlobals());

const button = (name: string) => screen.getByRole("button", { name });
const change = (el: HTMLElement, value: string) => fireEvent.change(el, { target: { value } });
const { kits: kit, live, report } = MESSAGES.en;
const click = (name: string) => fireEvent.click(button(name));

it.each(["fa", "en"] as const)("keeps off-grid stored times and supports clearing optional values in %s", (lang) => {
  const changed = vi.fn();
  renderUI(<TimeField name="time" defaultValue="03:18:00" onChange={changed} optional />, lang);
  const [hour, minute] = screen.getAllByRole("combobox");
  const posted = document.querySelector('input[name="time"]');
  expect(minute).toHaveValue("18");
  expect(posted).toHaveValue("03:18");
  change(hour!, "00");
  change(minute!, "15");
  expect(posted).toHaveValue("00:15");
  expect(changed).toHaveBeenLastCalledWith("00:15");
  change(hour!, "");
  expect(posted).toHaveValue("");
  expect(minute).toBeDisabled();
});

it("uses the latest externally selected date when saving an adjusted time", () => {
  const changed = vi.fn();
  function Controlled() {
    const [value, setValue] = useState("2026-12-30T10:20");
    return (
      <>
        <DateTimeField value={value} onChange={changed} required name="scheduled_at" />
        <button onClick={() => setValue("2026-12-31T09:25")}>Reschedule</button>
      </>
    );
  }
  renderUI(<Controlled />, "en");
  const posted = document.querySelector('input[name="scheduled_at"]');
  expect(posted).toHaveValue("2026-12-30T10:20");
  click("Reschedule");
  expect(posted).toHaveValue("2026-12-31T09:25");
  change(screen.getByRole("combobox", { name: "Minute" }), "35");
  expect(changed).toHaveBeenLastCalledWith("2026-12-31T09:35");
});

it("keeps a required date empty until the person selects it", () => {
  const changed = vi.fn();
  renderUI(<DateTimeField name="appointment" onChange={changed} required id="select-date" />, "en");
  const posted = document.querySelector<HTMLInputElement>('input[name="appointment"]')!;
  expect(posted.checkValidity()).toBe(false);
  change(screen.getByRole("combobox", { name: "Hour" }), "13");
  expect(changed).toHaveBeenCalledWith("");
  expect(posted).toHaveValue("");
  fireEvent.focus(posted);
  expect(document.getElementById("select-date")).toHaveFocus();
});

const criteria = [
  { competency_id: "one", name_en: "Communication", name_fa: "گفتگو", score: 2 },
  { competency_id: "two", name_en: "Planning", name_fa: "برنامه", score: "insufficient_evidence" as const },
];

it("requires meaningful reasons and excludes a withdrawn correction from the review", async () => {
  renderUI(<ReviewPanel sessionId="session-1" competencies={criteria} current={null} />, "en");
  const [first, second] = screen.getAllByRole("combobox");
  expect(first).toHaveAccessibleName(/Communication/);
  expect(second).toHaveAccessibleName(/Planning/);
  change(first!, "3");
  expect(button(report.saveReview)).toBeDisabled();
  const reason = screen.getByRole("textbox", { name: /Communication/ });
  change(reason, "   ");
  expect(button(report.saveReview)).toBeDisabled();
  change(reason, "Stale reason");
  change(first!, "2");
  change(second!, "4");
  expect(button(report.saveReview)).toBeDisabled();
  change(screen.getByRole("textbox", { name: /Planning/ }), " Clear example ");
  fireEvent.click(screen.getByRole("radio", { name: report.decisions.decline }));
  expect(screen.getByText(report.declineNote)).toBeVisible();
  const notes = document.querySelector("textarea")!;
  expect(notes.maxLength).toBe(4000);
  change(notes, "Only team notes");
  reply({});
  click(report.saveReview);
  await waitFor(() => expect(refresh).toHaveBeenCalledOnce());
  expect(body()).toEqual({
    decision: "decline",
    scores: { two: 4 },
    reasons: { two: "Clear example" },
    notes: "Only team notes",
  });
});

it("retains an insufficient-evidence decision and reviewer notes when saving fails", async () => {
  renderUI(
    <ReviewPanel
      sessionId="session-2"
      competencies={criteria}
      current={{ decision: "advance", final_scores: { one: 4 } }}
    />,
    "en",
  );
  const first = screen.getAllByRole("combobox")[0]!;
  expect(first).toHaveValue("4");
  change(first, "insufficient_evidence");
  change(screen.getByRole("textbox", { name: /Communication/ }), "Missing details");
  change(document.querySelector("textarea")!, "Retry later");
  reply({ title: "Newer report", type: "conflict", status: 409 }, 409);
  click(report.saveReview);
  await waitFor(() => expect(toast).toHaveBeenCalledWith(expect.objectContaining({ tone: "danger" })));
  expect(screen.getByDisplayValue("Retry later")).toBeVisible();
  expect(body()).toMatchObject({ scores: { one: "insufficient_evidence" } });
});

const record: KitView = {
  id: "kit-1",
  status: "draft",
  version: 2,
  language: "en",
  title: "Prepared interview",
  current_version_id: null,
  duration_min: 25,
  doc: { language: "en", duration_min: 25, questions: [], competencies: [], modes: ["text"] },
  lint: { status: "clear", blocking: [], warnings: [] },
  publish_problems: [],
};

it("edits anchors, follows the chosen competency and saves questions in their visible order", async () => {
  renderUI(<KitBuilder kit={record} readOnly={false} />, "en");
  expect(screen.queryByText(kit.addQuestion)).toBeNull();
  click(kit.addCompetency);
  change(screen.getByLabelText(kit.nameFa), "گفتگو");
  change(screen.getByLabelText(kit.nameEn), "Communication");
  fireEvent.click(screen.getByText(kit.rubric));
  change(screen.getByLabelText(kit.level + " 1"), "Entry");
  change(screen.getByRole("spinbutton"), "30");
  click(kit.addQuestion);
  change(screen.getByLabelText(kit.textEn), "First");
  change(screen.getByLabelText(kit.textFa), "یک");
  change(screen.getByLabelText(kit.type), "technical");
  change(screen.getByLabelText(kit.timeLimit), "90");
  click(kit.addProbe);
  change(screen.getByLabelText(kit.probes + " 1"), "Follow up");
  click(kit.addQuestion);
  change(screen.getAllByLabelText(kit.textEn)[1]!, "Second");
  fireEvent.click(screen.getAllByRole("button", { name: kit.up })[1]!);
  expect(screen.getAllByLabelText(kit.textEn)[0]).toHaveValue("Second");
  fireEvent.click(screen.getAllByRole("button", { name: kit.down })[0]!);
  expect(screen.getAllByLabelText(kit.textEn)[0]).toHaveValue("First");
  const event = new Event("beforeunload", { cancelable: true });
  window.dispatchEvent(event);
  expect(event.defaultPrevented).toBe(true);
  reply({ ...record, version: 3 });
  click(kit.saveAndCheck);
  await waitFor(() => expect(refresh).toHaveBeenCalledOnce());
  const saved = body().doc;
  expect(saved.duration_min).toBe(30);
  expect(saved.competencies[0].anchors["1"].en).toBe("Entry");
  expect(saved.questions).toMatchObject([
    { text_en: "First", type: "technical", time_limit_sec: 90, probes: [{ text_en: "Follow up" }] },
    { text_en: "Second" },
  ]);
});

it("clears dependent questions with the removed competency and refuses invalid edits", async () => {
  const c1 = blankCompetency();
  const c2 = { ...blankCompetency(), name_en: "B" };
  const q = { ...blankQuestion(c1.id), probes: [{ id: "p", text_en: "Probe", text_fa: "پیگیری" }] };
  renderUI(
    <KitBuilder kit={{ ...record, doc: { ...record.doc, questions: [q], competencies: [c1, c2] } }} readOnly={false} />,
    "en",
  );
  change(screen.getByLabelText(kit.competency), c2.id);
  fireEvent.click(screen.getAllByRole("button", { name: kit.remove }).at(-1)!);
  expect(screen.queryByDisplayValue("Probe")).toBeNull();
  fireEvent.click(screen.getAllByRole("button", { name: kit.remove })[0]!);
  expect(screen.getByLabelText(kit.textEn)).toBeVisible();
  change(screen.getByLabelText(kit.language), "fa");
  fireEvent.click(screen.getAllByRole("button", { name: kit.remove })[0]!);
  expect(screen.queryByLabelText(kit.textEn)).toBeNull();
  change(screen.getByDisplayValue(record.title), "x");
  click(kit.saveAndCheck);
  expect(await screen.findByText(kit.invalidDraft)).toBeVisible();
  expect(transport).not.toHaveBeenCalled();
});

it("keeps an ad preview separate from the stored questions and supports dismiss", async () => {
  const c = blankCompetency();
  const question = { ...blankQuestion(c.id), text_en: "Proposal" };
  renderUI(<KitBuilder kit={record} readOnly={false} />, "en");
  change(screen.getByLabelText(kit.adText), "A short ad");
  expect(button(kit.draftFromAd)).toBeDisabled();
  change(screen.getByLabelText(kit.adText), "A long job description with the skills this job needs.");
  reply({ draft: { ...record.doc, competencies: [c], questions: [question] }, lint: record.lint, notice: null });
  click(kit.draftFromAd);
  expect(await screen.findByText("Proposal")).toBeVisible();
  await waitFor(() => expect(button(kit.dismissDraft)).toBeEnabled());
  click(kit.dismissDraft);
  expect(screen.queryByText("Proposal")).toBeNull();
  expect(transport).toHaveBeenCalledOnce();
});

const coverage = {
  total: 1,
  covered: 0,
  transcription_allowed: true,
  items: [
    {
      question_id: "q1",
      text_en: "Example",
      text_fa: "نمونه",
      by: null,
      covered: false,
      suggested_probes: [{ text_en: "Follow up", text_fa: "بعد" }],
    },
  ],
};
const consoleView = () => <LiveConsole liveId="live1" status="live" language="en" consented />;

it("refreshes manual question coverage without starting speech recognition", async () => {
  reply(coverage);
  reply({ version: 4 });
  reply({});
  reply({ ...coverage, covered: 1, items: [{ ...coverage.items[0], by: "detected", covered: true }] });
  renderUI(consoleView(), "en");
  const toggle = await screen.findByRole("checkbox", { name: /Example/ });
  expect(screen.getByText(/Follow up/)).toBeVisible();
  fireEvent.click(toggle);
  await waitFor(() => expect(toggle).toBeChecked());
  expect(screen.queryByText(/Follow up/)).toBeNull();
  expect(screen.getByText(live.detected)).toBeVisible();
  expect(transport.mock.calls.map(([, options]) => options?.method)).toEqual(["GET", "GET", "PATCH", "GET"]);
});

it("keeps the next manually typed transcript line while the previous line saves", async () => {
  reply(coverage);
  const pending = Promise.withResolvers<Response>();
  transport.mockReturnValueOnce(pending.promise);
  reply(coverage);
  renderUI(consoleView(), "en");
  const input = await screen.findByRole("textbox", { name: live.addLine });
  change(screen.getByRole("combobox", { name: live.speaker }), "interviewer");
  change(input, "First line");
  click(live.add);
  await waitFor(() => expect(transport).toHaveBeenCalledTimes(2));
  expect(body()).toMatchObject([{ text: "First line", source: "manual", speaker: "interviewer" }]);
  change(input, "Next line");
  await act(async () => pending.resolve(Response.json({})));
  expect(input).toHaveValue("Next line");
});

const draft: Scorecard = {
  items: criteria.map((item) => ({ ...item, rationale: "Concrete example", evidence: [] })),
  status: "draft",
  summary: "Initial response",
  notice: "rules",
  decision: null,
};
const scorecard = (card: Scorecard) => <ScorecardEditor liveId="live1" locale="en" card={card} />;

it("shows the fresh draft after processing and the stored decision after submission", () => {
  const page = (card: Scorecard) => (
    <NextIntlClientProvider locale="en" messages={MESSAGES.en} timeZone="Asia/Tehran">
      {scorecard(card)}
    </NextIntlClientProvider>
  );
  const { rerender } = render(page({ ...draft, status: "pending", items: [], summary: null }));
  expect(screen.getByText(live.scorecardPending)).toBeVisible();
  expect(screen.queryByRole("button")).toBeNull();
  rerender(page(draft));
  expect(screen.getByRole("combobox", { name: /Communication/ })).toHaveValue("2");
  expect(screen.getByRole("textbox")).toHaveValue("Initial response");
  expect(screen.getByText(live.scorecardRules)).toBeVisible();
  rerender(page({ ...draft, status: "submitted", decision: "hold", summary: "Reviewed" }));
  expect(screen.getByRole("textbox")).toHaveValue("Reviewed");
  expect(screen.getByRole("textbox")).toBeDisabled();
  expect(screen.getByText(live.decisions.hold)).toBeVisible();
  expect(screen.queryByText(live.scorecardDraftOnly)).toBeNull();
  expect(screen.queryByRole("button")).toBeNull();
  expect(transport).not.toHaveBeenCalled();
});

it("keeps a failed scorecard draft and submits a decision only after the final button", async () => {
  renderUI(scorecard(draft), "en");
  const summary = screen.getByRole("textbox");
  expect(summary).toHaveAttribute("maxlength", "6000");
  const [first, second, decision] = screen.getAllByRole("combobox");
  change(first!, "insufficient_evidence");
  change(second!, "3");
  change(summary, "Human summary");
  change(decision!, "advance");
  expect(transport).not.toHaveBeenCalled();
  reply({ title: "Unable to save", status: 503 }, 503);
  click(live.saveDraft);
  await waitFor(() => expect(toast).toHaveBeenCalledWith(expect.objectContaining({ tone: "danger" })));
  expect(summary).toHaveValue("Human summary");
  expect(body()).toMatchObject({
    summary: "Human summary",
    submit: false,
    items: [
      { score: "insufficient_evidence", edited: true },
      { score: 3, edited: true },
    ],
  });
  expect(body()).not.toHaveProperty("decision");
  await waitFor(() => expect(button(live.saveDraft)).toBeEnabled());
  reply({});
  click(live.saveDraft);
  await waitFor(() => expect(refresh).toHaveBeenCalledOnce());
  await waitFor(() => expect(button(live.submit)).toBeEnabled());
  const pending = Promise.withResolvers<Response>();
  transport.mockReturnValueOnce(pending.promise);
  click(live.submit);
  await waitFor(() => expect(transport).toHaveBeenCalledTimes(3));
  expect(first).toBeDisabled();
  expect(summary).toBeDisabled();
  expect(decision).toBeDisabled();
  expect(body()).toMatchObject({ decision: "advance", submit: true });
  await act(async () => pending.resolve(Response.json({})));
  await waitFor(() => expect(refresh).toHaveBeenCalledTimes(2));
  expect(toast).toHaveBeenCalledWith({ title: live.scorecardSubmitted, tone: "success" });
});
