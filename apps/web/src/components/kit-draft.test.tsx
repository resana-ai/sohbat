import { cleanup, fireEvent, screen, waitFor, within } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { KitBuilder } from "@/app/[locale]/(site)/org/kits/[id]/kit-builder";
import { blankCompetency, blankQuestion, type KitView } from "@/lib/kit";
import { compareKitDrafts, kitPath } from "@/lib/kit-draft";
import { MESSAGES, renderUI } from "@/test/intl";

const calls = vi.hoisted(() => ({ saveKit: vi.fn(), readKit: vi.fn(), publishKit: vi.fn(), draftFromAd: vi.fn() }));
vi.mock("@/app/[locale]/(site)/org/kits/actions", () => calls);
vi.mock("@resana/ui/toast", () => ({ toast: vi.fn() }));

const kit: KitView = {
  id: "kit_demo",
  status: "draft",
  version: 3,
  current_version_id: null,
  language: "en",
  duration_min: 15,
  title: "Support",
  doc: { language: "en", duration_min: 15, modes: ["text"], questions: [], competencies: [] },
  publish_problems: [],
  lint: { status: "clear", warnings: [], blocking: [] },
};
it.each(["fa", "en"] as const)(
  "lets readers select and inspect published text without disabled fields in %s",
  (locale) => {
    const title = "گفت‌وگوی ارزیابی " + "long".repeat(40);
    const competency = { ...blankCompetency(), name_fa: "همکاری", name_en: "Collaboration across teams" };
    const question = {
      ...blankQuestion(competency.id),
      text_en: "How do you work with other teams?",
      probes: [{ id: "follow-up", text_en: "Give a detailed example", text_fa: "" }],
    };
    const published = {
      ...kit,
      title,
      status: "published",
      doc: { ...kit.doc, competencies: [competency], questions: [question] },
    };
    renderUI(<KitBuilder kit={published} readOnly />, locale);
    expect(screen.getByText(title).tagName).toBe("DD");
    expect(screen.getByText(question.text_en)).toBeVisible();
    expect(screen.getByText("Give a detailed example")).toBeVisible();
    expect(screen.queryByRole("textbox")).toBeNull();
    expect(screen.queryByRole("combobox")).toBeNull();
    expect(document.querySelector("#kit-review")).toBeNull();
    expect(calls.saveKit).not.toHaveBeenCalled();
    expect(calls.publishKit).not.toHaveBeenCalled();
  },
);

const newer = { ...kit, version: 4, title: "Customer support" };
const denied = { ok: false, error: { status: 412, title: "Version changed" } };
const button = (name: string) => screen.getByRole("button", { name });
const click = (name: string) => fireEvent.click(button(name));
const edit = (field: HTMLElement, value: string) => fireEvent.change(field, { target: { value } });
const en = MESSAGES.en.kits;
const settled = () =>
  waitFor(() => expect(document.querySelector("#kit-review [aria-busy]")).toHaveAttribute("aria-busy", "false"), {
    timeout: 4500,
  });

afterEach(() => {
  cleanup();
  vi.resetAllMocks();
});

it.each(["fa", "en"] as const)(
  "keeps the %s draft after a failed save and checks only a saved revision",
  async (lang) => {
    const t = MESSAGES[lang].kits;
    calls.saveKit
      .mockResolvedValueOnce({ ok: false, error: { status: 422, title: "Review your fields" } })
      .mockResolvedValueOnce({ ok: true, data: newer });
    renderUI(<KitBuilder kit={kit} readOnly={false} />, lang);
    edit(screen.getByDisplayValue(kit.title), newer.title);
    click(t.saveAndCheck);
    expect(await screen.findByText("Review your fields")).toBeVisible();
    expect(screen.getByDisplayValue(newer.title)).toBeInTheDocument();
    expect(button(t.publish)).toBeDisabled();
    expect(screen.queryByText(t.lintStatus.clear)).toBeNull();
    expect(calls.readKit).not.toHaveBeenCalled();
    await settled();
    expect(button(t.saveAndCheck)).toBeEnabled();
    click(t.saveAndCheck);
    await screen.findByText(t.lintStatus.clear);
    await settled();
    expect(button(t.publish)).toBeEnabled();
    expect(calls.saveKit).toHaveBeenLastCalledWith(kit.id, 3, newer.title, kit.doc);
  },
);

it("merges independent edits locally and requires a separate fresh save", async () => {
  calls.saveKit.mockResolvedValueOnce(denied).mockResolvedValueOnce({
    ok: true,
    data: { ...newer, doc: { ...newer.doc, duration_min: 20 }, version: 5 },
  });
  calls.readKit.mockResolvedValueOnce(newer);
  renderUI(<KitBuilder kit={kit} readOnly={false} />, "en");
  edit(screen.getByDisplayValue("15"), "20");
  click(en.saveAndCheck);
  await screen.findByText(en.compareTitle);
  await settled();
  click(en.combine);
  expect(screen.getByDisplayValue(newer.title)).toBeInTheDocument();
  expect(screen.getByDisplayValue("20")).toBeInTheDocument();
  expect(calls.saveKit).toHaveBeenCalledTimes(1);
  expect(button(en.publish)).toBeDisabled();
  click(en.saveAndCheck);
  await screen.findByText(en.lintStatus.clear);
  expect(calls.saveKit).toHaveBeenLastCalledWith(kit.id, 4, newer.title, { ...kit.doc, duration_min: 20 });
});

it("can recover from a failed refresh and undo loading someone else's version", async () => {
  calls.saveKit.mockResolvedValueOnce(denied);
  calls.readKit.mockResolvedValueOnce(null).mockResolvedValueOnce(newer);
  renderUI(<KitBuilder kit={kit} readOnly={false} />, "en");
  edit(screen.getByDisplayValue(kit.title), "My notes");
  click(en.saveAndCheck);
  await screen.findByText(en.recoverFailed);
  await settled();
  click(en.retryLatest);
  await screen.findByText(en.overlap);
  await settled();
  expect(button(en.keepMine)).toBeVisible();
  click(en.useTheirs);
  expect(screen.getByDisplayValue(newer.title)).toBeInTheDocument();
  click(en.restoreLocal);
  expect(screen.getByDisplayValue("My notes")).toBeInTheDocument();
  expect(calls.saveKit).toHaveBeenCalledTimes(1);
  expect(calls.publishKit).not.toHaveBeenCalled();
});

it("requires confirmation with the reviewed version and preserves an intervening edit", async () => {
  calls.publishKit.mockResolvedValueOnce(denied);
  calls.readKit.mockResolvedValueOnce(newer);
  renderUI(<KitBuilder kit={kit} readOnly={false} />, "en");
  click(en.publish);
  const dialog = await screen.findByRole("alertdialog");
  expect(calls.publishKit).not.toHaveBeenCalled();
  fireEvent.click(within(dialog).getByRole("button", { name: en.publish }));
  await screen.findByText(en.compareTitle);
  expect(calls.publishKit).toHaveBeenCalledWith(kit.id, 3, expect.stringMatching(/^[a-f0-9-]{36}$/i));
  click(en.useTheirs);
  expect(screen.getByDisplayValue(newer.title)).toBeInTheDocument();
  expect(calls.publishKit).toHaveBeenCalledTimes(1);
});

it("previews a suggested question without replacing anything, allows explicit adoption and undo", async () => {
  const skill = blankCompetency();
  const question = { ...blankQuestion(skill.id), text_en: "Explain the next step." };
  const draft = { ...kit.doc, competencies: [skill], questions: [question] };
  calls.draftFromAd.mockResolvedValueOnce({ ok: true, data: { draft, lint: kit.lint, notice: "rules" } });
  renderUI(<KitBuilder kit={kit} readOnly={false} />, "en");
  edit(screen.getByLabelText(en.adText), "Hiring experienced support staff who can resolve billing questions");
  click(en.draftFromAd);
  await screen.findByText(question.text_en);
  expect(screen.queryByDisplayValue(question.text_en)).toBeNull();
  expect(screen.getByText(en.draftRules)).toBeVisible();
  await settled();
  click(en.applyDraft);
  await waitFor(() => expect(screen.getByDisplayValue(question.text_en)).toBeInTheDocument());
  click(en.restoreLocal);
  expect(screen.queryByDisplayValue(question.text_en)).toBeNull();
  expect(calls.saveKit).not.toHaveBeenCalled();
});

it("keeps question and competency IDs together when both drafts change the guide", () => {
  const skill = blankCompetency();
  const mine = { ...kit, doc: { ...kit.doc, competencies: [skill], questions: [blankQuestion(skill.id)] } };
  const other = { ...newer, doc: { ...kit.doc, competencies: [blankCompetency()] } };
  const result = compareKitDrafts(kit, mine, other);
  expect(result.conflicts).toEqual(["guide"]);
  expect(result.merged.doc).toEqual(mine.doc);
  expect(result.merged.title).toEqual(newer.title);
});

it("keeps a kit reference inside a single path component", () => {
  expect(kitPath("kit:1")).toBe("/v1/kits/kit%3A1");
  for (const value of ["", null, "abc/other", "../", "kit?part", "%2f", "kit#q"])
    expect(() => kitPath(value)).toThrow();
});
