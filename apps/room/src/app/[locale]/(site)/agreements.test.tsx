import { fireEvent, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { MESSAGES, renderUI } from "@/test/intl";
import { ConsentPage } from "./c/[consentToken]/consent";
import { LiveConsent } from "./live/[liveId]/live-consent";

const request = vi.fn<typeof fetch>();
const notice = {
  company: "Cedar",
  title: "Analyst",
  language: "en",
  status: "pending",
  consent: "pending",
  notice: "The assistant takes notes.",
  what_is_recorded: { transcript: true, audio_kept: false, face: false, tone_or_emotion: false },
};
function reply(data: unknown, status = 200) {
  request.mockResolvedValueOnce(Response.json(data, { status }));
}
function offline() {
  reply({ code: "offline", type: "about:blank", title: "Outage", status: 503 }, 503);
}
function renderConsent(live: boolean, locale: "en" | "fa" = "en") {
  return renderUI(live ? <LiveConsent liveId="meeting" /> : <ConsentPage consentToken="meeting" />, locale);
}
function button(name: string) {
  return screen.getByRole("button", { name });
}
beforeEach(() => {
  request.mockReset();
  vi.stubGlobal("fetch", request);
});
afterEach(() => vi.unstubAllGlobals());

it.each([true, false])("reopens the consent form after a transient load error (scheduled %s)", async (live) => {
  offline();
  reply(notice);
  renderConsent(live);
  fireEvent.click(await screen.findByRole("button", { name: MESSAGES.en.invite.retry }));
  expect(await screen.findByText(notice.notice)).toBeVisible();
  expect(screen.queryByText(MESSAGES.en.invite.problem_other)).toBeNull();
  expect(request).toHaveBeenCalledTimes(2);
});

it.each([
  { lang: "en", live: true, granted: false },
  { lang: "fa", live: true, granted: true },
  { lang: "en", live: false, granted: true },
  { lang: "fa", live: false, granted: false },
] as const)(
  "saves and displays the current participant’s choice in $lang, scheduled $live, grant $granted",
  async ({ lang, live, granted }) => {
    const t = MESSAGES[lang].live;
    const status = granted ? "granted" : "declined";
    reply(notice);
    reply({ status });
    reply({ ...notice, status, consent: status });
    renderConsent(live, lang);
    await screen.findByText(notice.notice);
    for (const text of [t.r_face, t.r_tone, t.r_audio, t.r_transcript, t.r_decision])
      expect(screen.getByText(text)).toBeVisible();
    expect(request).toHaveBeenCalledTimes(1);
    const choice = granted ? t.agree : t.decline;
    fireEvent.click(button(choice));
    expect(await screen.findByText(granted ? t.agreed : t.declined)).toBeVisible();
    expect(button(choice)).toBeDisabled();
    const posted = request.mock.calls[1]!;
    expect(posted[0]).toBe(live ? "/api/v1/live-rooms/meeting/consent" : "/api/v1/consents/meeting");
    expect(JSON.parse(String(posted[1]?.body))).toEqual(live ? { granted } : { granted, otp_id: null, code: null });
    expect(request).toHaveBeenCalledTimes(3);
  },
);

it.each([true, false])(
  "reloads the server response after a decision fails without automatically replaying it (scheduled %s)",
  async (live) => {
    reply(notice);
    offline();
    reply(notice);
    renderConsent(live);
    await screen.findByText(notice.notice);
    fireEvent.click(button(MESSAGES.en.live.agree));
    fireEvent.click(await screen.findByRole("button", { name: MESSAGES.en.invite.retry }));
    await screen.findByText(notice.notice);
    expect(screen.queryByText(MESSAGES.en.live.agreed)).toBeNull();
    expect(request.mock.calls.map((row) => row[1]?.method ?? "GET")).toEqual(["GET", "POST", "GET"]);
  },
);

it.each([true, false])(
  "requires a fresh, complete code for each in-person decision when requested (grant %s)",
  async (granted) => {
    const { live, consent } = MESSAGES.en;
    const view = { ...notice, requires_otp: true };
    const status = granted ? "granted" : "declined";
    reply(view);
    reply({ otp_id: "current", destination: "••" });
    reply({ status });
    reply({ ...view, status });
    renderConsent(false);
    await screen.findByText(consent.otp);
    expect(button(live.agree)).toBeDisabled();
    expect(button(live.decline)).toBeDisabled();
    fireEvent.click(button(consent.sendCode));
    const group = await screen.findByRole("group", { name: consent.code });
    const code = within(group).getAllByRole("textbox")[0]!;
    fireEvent.change(code, { target: { value: "۱۲۳۴۵" } });
    expect(button(live.agree)).toBeDisabled();
    expect(button(live.decline)).toBeDisabled();
    fireEvent.change(code, { target: { value: "۱۲۳۴۵۶" } });
    expect(request).toHaveBeenCalledTimes(2);
    expect(button(live.agree)).toBeEnabled();
    expect(button(live.decline)).toBeEnabled();
    fireEvent.click(button(granted ? live.agree : live.decline));
    await screen.findByText(granted ? live.agreed : live.declined);
    expect(request.mock.calls[1]?.[0]).toBe("/api/v1/consents/meeting/otp");
    expect(JSON.parse(String(request.mock.calls[2]?.[1]?.body))).toEqual({
      granted,
      otp_id: "current",
      code: "123456",
    });
    expect(screen.queryByRole("group", { name: consent.code })).toBeNull();
    expect(button(live.agree)).toBeDisabled();
    expect(button(live.decline)).toBeDisabled();
  },
);

it("lets the participant request a replacement code after delivery fails", async () => {
  const view = { ...notice, requires_otp: true };
  reply(view);
  offline();
  reply(view);
  reply({ otp_id: "replacement", destination: "••" });
  renderConsent(false);
  fireEvent.click(await screen.findByRole("button", { name: MESSAGES.en.consent.sendCode }));
  fireEvent.click(await screen.findByRole("button", { name: MESSAGES.en.invite.retry }));
  fireEvent.click(await screen.findByRole("button", { name: MESSAGES.en.consent.sendCode }));
  expect(await screen.findByRole("group", { name: MESSAGES.en.consent.code })).toBeVisible();
  expect(request).toHaveBeenCalledTimes(4);
});
