import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { MESSAGES, renderUI } from "@/test/intl";
import { loadPrefs, loadSession, savePrefs, saveSession } from "@/lib/api";
import type { RoomView } from "@/lib/room-types";
import { Invitation } from "./invitation";
import { Done } from "./done/done";

const router = { push: vi.fn(), replace: vi.fn() };
vi.mock("@/i18n/navigation", () => ({ useRouter: () => router }));
const t = MESSAGES.en.invite;
const room: RoomView = {
  kind: "invitation",
  status: "opened",
  title: "Customer support",
  company: "Cedar",
  language: "en",
  duration_min: 20,
  questions: 3,
  competencies: ["Listening", "Communication"],
  disclosure: { en: "AI interviews the participant.", fa: "گفت‌وگو با هوش مصنوعی" },
  ai_badge: { en: "Assistant", fa: "دستیار" },
  modes: ["voice", "text", "async"],
  accommodations: ["text_mode", "captions"],
  alt_path: { available: true, contact: "Hiring team" },
  deadline: "2027-07-14T11:00:00Z",
  paused: false,
  recording: { retention_days: 30, default: false },
  preview: false,
  requires_claim: false,
  requires_otp: false,
  session_id: null,
  consents: { disclosure_confirmed: false, recording: false },
  tavan: false,
};
const pending = {
  session_id: "draft",
  session_token: "private-local",
  mode: "text",
  transport: "text",
  resumed: false,
  recording: false,
};
const request = vi.fn<typeof fetch>();

function reply(body: unknown, status = 200) {
  request.mockResolvedValueOnce(Response.json(body, { status }));
}
function error(status = 503, code = "offline") {
  reply({ status, code, type: "about:blank", title: "Try once more", trace_id: "local" }, status);
}
function payload() {
  const args = request.mock.calls.at(-1);
  if (!args) throw new Error("Expected outgoing application request");
  return { path: args[0], json: args[1]?.body ? JSON.parse(String(args[1].body)) : null };
}
function link() {
  return renderUI(<Invitation token="current" />, "en");
}
function button(name: string) {
  return screen.getByRole("button", { name });
}
beforeEach(() => {
  request.mockReset();
  vi.stubGlobal("fetch", request);
});
afterEach(() => {
  vi.unstubAllGlobals();
  vi.clearAllMocks();
  sessionStorage.clear();
});

it.each(["fa", "en"] as const)(
  "requires disclosure, offers separate recording consent and remembers text mode in %s",
  async (lang) => {
    const user = userEvent.setup();
    const copy = MESSAGES[lang].invite;
    reply(room);
    reply({});
    reply({});
    renderUI(<Invitation token="current" />, lang);
    expect(await screen.findByTestId("disclosure")).toHaveTextContent(room.disclosure[lang]);
    expect(screen.getByText(copy.notFace)).toBeVisible();
    expect(screen.getByText(copy.notTone)).toBeVisible();
    expect(screen.getByText(copy.notDecision)).toBeVisible();
    const next = screen.getByTestId("continue");
    expect(next).toBeDisabled();
    expect(screen.getByTestId("consent-recording")).not.toBeChecked();
    await user.click(screen.getByTestId("consent-ai"));
    await user.click(screen.getByRole("checkbox", { name: copy.accom_text_mode }));
    await user.click(screen.getByRole("checkbox", { name: copy.accom_captions }));
    await user.click(screen.getByRole("checkbox", { name: copy.accom_captions }));
    expect(request).toHaveBeenCalledTimes(1);
    await user.click(next);
    await waitFor(() => expect(router.push).toHaveBeenCalledWith("/r/current/check"));
    expect(request.mock.calls[1]?.[0]).toBe("/api/v1/room/current/consents");
    expect(JSON.parse(String(request.mock.calls[1]?.[1]?.body))).toEqual({ ai_disclosure: true, recording: false });
    expect(payload()).toEqual({ path: "/api/v1/room/current/accommodations", json: { types: ["text_mode"] } });
    expect(loadPrefs("current")).toEqual({ textMode: true, accommodations: ["text_mode"] });
  },
);

it("retains a returning candidate's decision to use text without submitting consent again", async () => {
  savePrefs("current", { textMode: true, accommodations: ["text_mode"] });
  reply({ ...room, consents: { disclosure_confirmed: true, recording: false } });
  link();
  await screen.findByText(t.resumeNote);
  expect(screen.queryByTestId("consent-recording")).toBeNull();
  fireEvent.click(screen.getByTestId("continue"));
  await waitFor(() => expect(router.push).toHaveBeenCalledWith("/r/current/check"));
  expect(loadPrefs("current").textMode).toBe(true);
  expect(request).toHaveBeenCalledTimes(1);
});

it("retries accommodations without posting a second grant or silently changing a saved choice", async () => {
  const user = userEvent.setup();
  reply(room);
  reply({});
  error();
  reply({});
  link();
  await user.click(await screen.findByTestId("consent-ai"));
  await user.click(screen.getByTestId("consent-recording"));
  await user.click(screen.getByRole("checkbox", { name: t.accom_captions }));
  await user.click(screen.getByTestId("continue"));
  expect(await screen.findByText("Try once more")).toBeVisible();
  expect(router.push).not.toHaveBeenCalled();
  expect(screen.getByTestId("consent-recording")).toBeDisabled();
  expect(screen.getByTestId("consent-ai")).toBeDisabled();
  await user.click(screen.getByTestId("continue"));
  await waitFor(() => expect(router.push).toHaveBeenCalledTimes(1));
  expect(request.mock.calls.map(([url]) => url)).toEqual([
    "/api/v1/room/current",
    "/api/v1/room/current/consents",
    "/api/v1/room/current/accommodations",
    "/api/v1/room/current/accommodations",
  ]);
  expect(loadPrefs("current")).toEqual({ textMode: false, accommodations: ["captions"] });
});

it("prevents a second choice while saving and permits correction when the first request fails", async () => {
  const result = Promise.withResolvers<Response>();
  reply(room);
  request.mockReturnValueOnce(result.promise);
  link();
  fireEvent.click(await screen.findByTestId("consent-ai"));
  fireEvent.click(screen.getByTestId("continue"));
  expect(screen.getByTestId("continue")).toBeDisabled();
  expect(screen.getByTestId("consent-recording")).toBeDisabled();
  expect(screen.getByRole("checkbox", { name: t.accom_text_mode })).toBeDisabled();
  result.resolve(Response.json({ code: "retry", status: 503, title: "Try once more" }, { status: 503 }));
  await screen.findByText("Try once more");
  expect(screen.getByTestId("consent-recording")).toBeEnabled();
  expect(router.push).not.toHaveBeenCalled();
});

it("can ask for a human without agreeing to AI, preserving the note after a failed request", async () => {
  const user = userEvent.setup();
  reply(room);
  error();
  reply({ contact: null });
  link();
  await user.click(await screen.findByTestId("alt-open"));
  const [contact, note] = screen.getAllByRole("textbox");
  await user.type(contact!, "In the app");
  await user.type(note!, "After noon");
  await user.click(button(t.altSend));
  await screen.findByText("Try once more");
  expect(note).toHaveValue("After noon");
  await user.click(button(t.altSend));
  await screen.findByText(t.altDone);
  expect(screen.getByText(/Hiring team/)).toBeVisible();
  expect(payload()).toEqual({
    path: "/api/v1/room/current/alternative-request",
    json: { preferred_contact: "In the app", note: "After noon" },
  });
  expect(request.mock.calls.map(([url]) => url)).not.toContain("/api/v1/room/current/consents");
  expect(router.push).not.toHaveBeenCalled();
});

it("explains a paused interview and hides start controls", async () => {
  reply({ ...room, paused: true });
  link();
  expect(await screen.findByText(t.pausedTitle)).toBeVisible();
  expect(screen.getByText(/Hiring team/)).toBeVisible();
  expect(screen.queryByTestId("continue")).toBeNull();
  expect(request).toHaveBeenCalledTimes(1);
});

it("offers a retry on an outage but a specific next step for an expired invitation", async () => {
  error();
  error(410, "invitation-expired");
  link();
  fireEvent.click(await screen.findByRole("button", { name: t.retry }));
  await screen.findByText(t["problem_invitation-expired"]);
  expect(screen.getByText(t["problem_invitation-expiredBody"])).toBeVisible();
  expect(screen.queryByRole("button", { name: t.retry })).toBeNull();
});

it("offers a completed invitation's own next steps without reopening it", async () => {
  reply({ ...room, status: "completed" });
  link();
  fireEvent.click(await screen.findByRole("button", { name: t.doneCta }));
  expect(router.push).toHaveBeenCalledWith("/r/current/done");
  expect(request).toHaveBeenCalledTimes(1);
});

it.each([true, false])("explains practice and optional recording in preview %s", async (preview) => {
  reply({
    ...room,
    kind: "practice",
    preview,
    alt_path: { available: false, contact: null },
    company: "",
    language: "fa",
    deadline: null,
  });
  link();
  expect(await screen.findByText(preview ? t.previewNote : t.practiceNote)).toBeVisible();
  expect(screen.getByText(t.consentRecordingPracticeHint)).toBeVisible();
  expect(screen.queryByTestId("alt-open")).toBeNull();
  if (preview) expect(screen.queryByRole("button", { name: t.withdraw })).toBeNull();
});

it.each(["123456", "۱۲۳۴۵۶"])(
  "confirms the full last entry on a public link, including localized digits (%s)",
  async (digits) => {
    const user = userEvent.setup();
    reply({ ...room, requires_claim: true, requires_otp: true, kind: "public_link" });
    reply({ otp_id: "verify", destination: "••" });
    reply({ invitation_token: "mine" });
    link();
    await screen.findByText(t.claimTitle);
    expect(button(t.sendCode)).toBeDisabled();
    const [name, phone, email] = screen.getAllByRole("textbox");
    await user.type(name!, "Mina");
    await user.type(phone!, "1234");
    await user.clear(phone!);
    await user.type(email!, "mina@example.test");
    await user.click(button(t.sendCode));
    const code = await screen.findByRole("group", { name: t.code });
    expect(email).toBeDisabled();
    const first = within(code).getAllByRole("textbox")[0]!;
    if (digits === "123456") await user.type(first, digits);
    else fireEvent.change(first, { target: { value: digits } });
    await waitFor(() => expect(router.replace).toHaveBeenCalledWith("/r/mine"));
    expect(payload()).toEqual({
      path: "/api/v1/room/current/claim",
      json: {
        name: "Mina",
        phone: null,
        email: "mina@example.test",
        otp_id: "verify",
        code: "123456",
      },
    });
    expect(request).toHaveBeenCalledTimes(3);
  },
);

it("does not continue a new public invitation after a failed claim", async () => {
  reply({ ...room, requires_claim: true, requires_otp: false, kind: "public_link" });
  error();
  reply({ invitation_token: "new" });
  link();
  await screen.findByText(t.claimTitle);
  const [name, phone] = screen.getAllByRole("textbox");
  fireEvent.change(name!, { target: { value: "Amir" } });
  fireEvent.change(phone!, { target: { value: "1234" } });
  fireEvent.click(button(t.claimGo));
  await screen.findByText("Try once more");
  expect(router.replace).not.toHaveBeenCalled();
  fireEvent.click(button(t.claimGo));
  await waitFor(() => expect(router.replace).toHaveBeenCalledWith("/r/new"));
});

it("withdrawal before the interview clears only this tab's saved invitation after success", async () => {
  const user = userEvent.setup();
  const labels = t;
  saveSession("current", pending);
  saveSession("other", pending);
  savePrefs("current", { textMode: true, accommodations: ["text_mode"] });
  reply({ ...room });
  error();
  reply({});
  link();
  await screen.findByTestId("disclosure");
  const initial = request.mock.calls.length;
  await user.click(button(labels.withdraw));
  await user.click(button(labels.withdrawNo));
  expect(request).toHaveBeenCalledTimes(initial);
  await user.click(button(labels.withdraw));
  await user.click(button(labels.withdrawYes));
  expect(await within(await screen.findByRole("alertdialog")).findByText("Try once more")).toBeVisible();
  expect(loadSession("current")).toEqual(pending);
  await user.click(button(labels.withdrawYes));
  await screen.findByText(labels.withdrawn);
  expect(screen.queryByText("Try once more")).toBeNull();
  expect(loadSession("current")).toBeNull();
  expect(loadPrefs("current").textMode).toBe(false);
  expect(loadSession("other")).toEqual(pending);
  expect(payload().path).toBe("/api/v1/room/current/withdraw");
});

const complete = { ...room, session_id: "draft", status: "completed" };
const panel = "https://interviews.example.test/en";

it("offers private feedback in practice even if optional status details are offline", async () => {
  saveSession("current", pending);
  reply({ ...complete, kind: "practice" });
  error();
  renderUI(<Done token="current" panel={panel} />, "en");
  const next = await screen.findByRole("link", { name: MESSAGES.en.done.practiceCta });
  expect(next.getAttribute("href")).toMatch(/\/en\/practice$/);
  expect(screen.queryByText(MESSAGES.en.done.rightsTitle)).toBeNull();
  expect(request).toHaveBeenCalledTimes(2);
});

it.each(["en", "fa"] as const)("links completed interview rights only to the private panel in %s", async (locale) => {
  saveSession("current", pending);
  reply(complete);
  reply({ session_id: "draft", status: "partial" });
  const copy = MESSAGES[locale].done;
  const base = locale === "en" ? panel : "https://interviews.example.test";
  renderUI(<Done token="current" panel={base} />, locale);
  expect(await screen.findByText(copy.partial)).toBeVisible();
  const rights = screen.getByRole("link", { name: copy.interviewsCta });
  expect(rights).toHaveAttribute("href", base + "/me/interviews");
  expect(rights).toHaveAttribute("referrerpolicy", "no-referrer");
  expect(rights).toHaveAttribute("rel", "noreferrer");
  expect(screen.queryByRole("alertdialog")).toBeNull();
  expect(loadSession("current")).toEqual(pending);
  expect(request).toHaveBeenCalledTimes(2);
  expect(request.mock.calls.every(([, init]) => !init?.method || init.method === "GET")).toBe(true);
});

it.each(["opened", "in_progress", "link", "waiting", "interrupted"])(
  "returns to the same unfinished invitation from %s",
  async (status) => {
    saveSession("current", pending);
    reply({ ...room, status, requires_claim: status === "link" });
    renderUI(<Done token="current" panel={panel} />, "en");
    await userEvent.click(await screen.findByRole("button", { name: MESSAGES.en.done.return }));
    expect(router.replace).toHaveBeenCalledWith("/r/current");
    expect(screen.queryByText(MESSAGES.en.done.lead)).toBeNull();
    expect(screen.queryByRole("link")).toBeNull();
    expect(request).toHaveBeenCalledTimes(1);
  },
);

it.each([404, 410])("shows no receipt or session details after an inaccessible room (%i)", async (status) => {
  saveSession("current", pending);
  const code = status === 404 ? "invitation-not-found" : "invitation-expired";
  error(status, code.replaceAll("-", "_"));
  renderUI(<Done token="current" panel={panel} />, "en");
  expect(await screen.findByText(t[`problem_${code}`])).toBeVisible();
  expect(screen.queryByText(MESSAGES.en.done.title)).toBeNull();
  expect(screen.queryByRole("link")).toBeNull();
  expect(request).toHaveBeenCalledTimes(1);
});

it("recovers from a failed room lookup and ignores a different saved session", async () => {
  saveSession("current", { ...pending, session_id: "another" });
  error();
  reply(complete);
  renderUI(<Done token="current" panel={null} />, "en");
  await userEvent.click(await screen.findByRole("button", { name: t.retry }));
  expect(await screen.findByText(MESSAGES.en.done.lead)).toBeVisible();
  expect(screen.queryByRole("link")).toBeNull();
  expect(screen.queryByText(MESSAGES.en.done.partial)).toBeNull();
  expect(request).toHaveBeenCalledTimes(2);
});

it.each(["withdrawn", "completed"])("does not confirm removed data (%s)", async (status) => {
  reply({ ...room, status });
  renderUI(<Done token="current" panel={panel} />, "en");
  expect(
    await screen.findByText(status === "withdrawn" ? t["problem_invitation-revoked"] : MESSAGES.en.done.unavailable),
  ).toBeVisible();
  expect(screen.queryByText(MESSAGES.en.done.lead)).toBeNull();
  expect(screen.queryByRole("link")).toBeNull();
});

it("keeps partial practice guidance available without a panel URL", async () => {
  reply({ ...complete, status: "partial", kind: "practice" });
  renderUI(<Done token="current" panel={null} />, "fa");
  expect(await screen.findByText(MESSAGES.fa.done.practiceFallback)).toBeVisible();
  expect(screen.getByText(MESSAGES.fa.done.partial)).toBeVisible();
  expect(screen.queryByRole("link")).toBeNull();
});
