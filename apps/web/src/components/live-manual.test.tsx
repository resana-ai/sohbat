import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { NextIntlClientProvider } from "next-intl";
import { afterEach, expect, it, vi } from "vitest";
import { ScorecardEditor } from "@/app/[locale]/(site)/org/live/[id]/scorecard-editor";
import messages from "@/i18n/messages/en.json";
import { LiveConsole } from "@/app/[locale]/(site)/org/live/[id]/live-console";

const add = vi.hoisted(() => vi.fn());
const coverage = vi.hoisted(() => vi.fn());
vi.mock("@/app/[locale]/(site)/org/live/actions", () => ({
  addSegments: add,
  getCoverage: coverage,
  markCovered: vi.fn(),
}));
vi.mock("@resana/ui/toast", () => ({ toast: vi.fn() }));

const view = (granted: boolean) => (
  <NextIntlClientProvider locale="en" messages={messages} timeZone="Asia/Tehran">
    <LiveConsole liveId="live_1" status="live" consented={granted} language="en" />
  </NextIntlClientProvider>
);

afterEach(() => {
  cleanup();
  vi.useRealTimers();
  vi.unstubAllGlobals();
  vi.clearAllMocks();
});

it("keeps a failed manual note, retries once and never requests speech after decline", async () => {
  const user = userEvent.setup();
  const speech = vi.fn();
  vi.stubGlobal("SpeechRecognition", speech);
  coverage.mockResolvedValue({ transcription_allowed: false, items: [], covered: 0, total: 0 });
  add.mockResolvedValueOnce({ ok: false, error: { title: "Retry" } }).mockResolvedValueOnce({ ok: true });
  render(view(false));
  expect(screen.getByText(messages.live.manualOnly)).toBeVisible();
  expect(screen.queryByText(messages.live.listen)).toBeNull();
  expect(screen.queryByLabelText(messages.live.addLine)).toBeNull();
  const input = screen.getByLabelText(messages.live.quickNote);
  await user.type(input, "Follow up");
  await user.click(screen.getByRole("button", { name: messages.live.addNote }));
  expect(input).toHaveValue("Follow up");
  await user.click(screen.getByRole("button", { name: messages.live.addNote }));
  await waitFor(() => expect(input).toHaveValue(""));
  expect(add).toHaveBeenCalledTimes(2);
  expect(add).toHaveBeenLastCalledWith("live_1", [
    {
      kind: "note",
      text: "Follow up",
      speaker: "interviewer",
      source: "manual",
      start_ms: expect.any(Number),
    },
  ]);
  expect(speech).not.toHaveBeenCalled();
});

it("stops recognition and detaches result callbacks when consent is withdrawn", async () => {
  const user = userEvent.setup();
  const start = vi.fn();
  const stop = vi.fn();
  vi.stubGlobal(
    "SpeechRecognition",
    class {
      start = start;
      stop = stop;
    },
  );
  coverage.mockResolvedValue({ transcription_allowed: true, items: [], covered: 0, total: 0 });
  const mounted = render(view(true));
  await user.click(await screen.findByText(messages.live.listen));
  expect(start).toHaveBeenCalledTimes(1);
  mounted.rerender(view(false));
  expect(stop).toHaveBeenCalledTimes(1);
  expect(screen.queryByText(messages.live.listen)).toBeNull();
  expect(screen.getByLabelText(messages.live.quickNote)).toBeVisible();
});

it("ignores a delayed coverage response after withdrawal and requires a fresh start after renewal", async () => {
  vi.useFakeTimers();
  const pending = Promise.withResolvers<unknown>();
  const start = vi.fn();
  const stop = vi.fn();
  vi.stubGlobal(
    "SpeechRecognition",
    class {
      start = start;
      stop = stop;
    },
  );
  const granted = { transcription_allowed: true, items: [], covered: 0, total: 0 };
  coverage
    .mockResolvedValueOnce(granted)
    .mockReturnValueOnce(pending.promise)
    .mockResolvedValueOnce({ ...granted, transcription_allowed: false })
    .mockResolvedValue(granted);
  render(view(true));
  await act(async () => vi.advanceTimersByTimeAsync(0));
  fireEvent.click(screen.getByText(messages.live.listen));
  await act(async () => vi.advanceTimersByTimeAsync(10_000));
  expect(coverage).toHaveBeenCalledTimes(3);
  expect(stop).toHaveBeenCalledOnce();
  expect(screen.queryByLabelText(messages.live.addLine)).toBeNull();
  await act(async () => pending.resolve(granted));
  expect(screen.queryByLabelText(messages.live.addLine)).toBeNull();
  await act(async () => vi.advanceTimersByTimeAsync(5_000));
  expect(screen.getByText(messages.live.listen)).toBeVisible();
  expect(start).toHaveBeenCalledOnce();
  expect(add).not.toHaveBeenCalled();
});

it("does not reassign captured speech when switching the speaker or accept results after stop", async () => {
  const user = userEvent.setup();
  const start = vi.fn();
  vi.stubGlobal(
    "SpeechRecognition",
    class {
      start = start;
      stop() {}
    },
  );
  coverage.mockResolvedValue({ transcription_allowed: true, items: [], covered: 0, total: 0 });
  add.mockResolvedValue({ ok: true });
  render(view(true));
  await user.click(await screen.findByText(messages.live.listen));
  const selector = screen.getByRole("combobox", { name: messages.live.speaker });
  expect(selector).toBeDisabled();
  const sendResult = (start.mock.contexts[0] as { onresult: (ev: unknown) => void }).onresult;
  const event = { resultIndex: 0, results: [{ isFinal: true, 0: { transcript: " Synthetic line " } }] };
  await act(async () => sendResult(event));
  expect(add).toHaveBeenCalledWith("live_1", [
    {
      source: "browser_asr",
      text: "Synthetic line",
      kind: "answer",
      speaker: "candidate",
      start_ms: expect.any(Number),
    },
  ]);
  await user.click(screen.getByText(messages.live.stopListening));
  expect(selector).toBeEnabled();
  await user.selectOptions(selector, "interviewer");
  await act(async () => sendResult(event));
  expect(add).toHaveBeenCalledOnce();
});

it("shows the exact-words badge only for verified scorecard evidence", () => {
  const evidence = [
    { quote: "The answer", start_ms: 80_000, end_ms: 96_000, verified: true },
    { quote: "Unverified", start_ms: 130_000, verified: false },
    { quote: "Legacy note", start_ms: 140_000 },
  ];
  const items = [
    { competency_id: "c1", name_fa: "شایستگی", name_en: "Communication", score: 3, rationale: "", evidence },
  ];
  render(
    <NextIntlClientProvider locale="en" messages={messages} timeZone="Asia/Tehran">
      <ScorecardEditor
        liveId="live_1"
        locale="en"
        card={{ status: "draft", summary: null, notice: null, decision: null, items }}
      />
    </NextIntlClientProvider>,
  );
  expect(screen.getByText(messages.live.verified).closest("li")).toHaveTextContent("The answer");
  expect(screen.getByText("1:20 – 1:36")).toBeVisible();
  expect(screen.getByText("2:10")).toBeVisible();
});

it("shows each question count once and labels the progress bar", async () => {
  coverage.mockResolvedValue({ transcription_allowed: false, items: [], covered: 1, total: 3 });
  render(view(false));
  expect(await screen.findByRole("progressbar", { name: messages.live.coverage })).toBeVisible();
  expect(screen.getByText("1 / 3")).toBeVisible();
  expect(screen.getAllByText(messages.live.coverage)).toHaveLength(1);
});
