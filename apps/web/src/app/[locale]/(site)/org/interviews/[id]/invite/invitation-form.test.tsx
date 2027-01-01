import { fireEvent, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { renderUI } from "@/test/intl";
import type { FormAction } from "@/lib/action-result";
import { InvitationForm, type InviteReceipt } from "./invitation-form";

vi.mock("next/navigation", () => ({ unstable_rethrow: vi.fn() }));
afterEach(() => vi.restoreAllMocks());
const first = "https://room.example.test/r/first-example";
const last = "https://room.example.test/r/last-example";
const submitted: InviteReceipt = {
  items: [
    { csv_row: 2, link: first, status: "sent" },
    { csv_row: 5, link: last, status: "sent" },
  ],
  skipped: [{ reason: "duplicate", csv_row: 4 }],
  row_errors: [{ row: 3, reason: "missing-name" }],
};

function view(action: FormAction<InviteReceipt>, locale: "fa" | "en" = "en", bulk = true) {
  const page = renderUI(
    <InvitationForm action={action} bulk={bulk}>
      <textarea aria-label="Input" name="csv" defaultValue="Candidate list" />
      <button type="submit">Invite</button>
    </InvitationForm>,
    locale,
  );
  fireEvent.click(screen.getByText("Invite"));
  return page;
}

it.each(["fa", "en"] as const)(
  "copies only the selected recipient and never renders private links (%s)",
  async (locale) => {
    const writeText = vi.fn().mockRejectedValueOnce(new Error("clipboard denied")).mockResolvedValue(undefined);
    Object.defineProperty(navigator, "clipboard", { configurable: true, value: { writeText } });
    const { container } = view(async () => ({ ok: true, data: submitted }), locale);
    await screen.findByRole("status");
    expect(screen.getByText("Invite")).toBeDisabled();
    expect(screen.getByRole("textbox")).toHaveValue("Candidate list");
    expect(container.innerHTML).not.toContain("room.example.test");
    const copies = screen.getAllByRole("button", { name: /Copy private|کپی پیوند/ });
    expect(copies).toHaveLength(2);
    expect(writeText).not.toHaveBeenCalled();
    fireEvent.click(copies[1]!);
    await screen.findByRole("alert");
    fireEvent.click(copies[1]!);
    await waitFor(() => expect(screen.queryByRole("alert")).toBeNull());
    expect(writeText.mock.calls).toEqual([[last], [last]]);
    fireEvent.click(screen.getByRole("button", { name: /Dismiss|بستن/ }));
    await waitFor(() => expect(screen.getByRole("textbox")).toHaveFocus());
    expect(screen.queryByRole("status")).toBeNull();
    expect(screen.getByText("Invite")).toBeEnabled();
  },
);

it("retains a refused or interrupted invitation and uses one receipt until input changes", async () => {
  const calls: FormData[] = [];
  const action: FormAction<InviteReceipt> = async (form) => {
    calls.push(form);
    if (calls.length === 1) throw new Error("transport interrupted");
    if (calls.length === 2) return { ok: false, error: { status: 422, title: "Review contact" } };
    return { ok: true, data: { items: [{ status: "sent", link: first }], skipped: [] } };
  };
  view(action, "en", false);
  expect(await screen.findByRole("alert")).toHaveTextContent("Retry without changing");
  await waitFor(() => expect(screen.getByText("Invite")).toBeEnabled());
  fireEvent.click(screen.getByText("Invite"));
  await screen.findByText("Review contact");
  await waitFor(() => expect(screen.getByText("Invite")).toBeEnabled());
  fireEvent.input(screen.getByRole("textbox"), { target: { value: "Updated contact" } });
  fireEvent.click(screen.getByText("Invite"));
  await screen.findByRole("status");
  expect(calls.map((values) => values.get("csv"))).toEqual(["Candidate list", "Candidate list", "Updated contact"]);
  expect(calls[0]!.get("_idem")).toBeTruthy();
  expect(calls[1]!.get("_idem")).toEqual(calls[0]!.get("_idem"));
  expect(calls[2]!.get("_idem")).not.toEqual(calls[1]!.get("_idem"));
  expect(screen.getByRole("textbox")).toHaveValue("Candidate list");
  expect(screen.getByRole("button", { name: "Copy private invitation" })).toBeVisible();
  fireEvent(window, new Event("pagehide"));
  expect(screen.queryByRole("status")).toBeNull();
});

it("uses the original key if a successful response omitted the receipt", async () => {
  const calls: FormData[] = [];
  view(async (form) => {
    calls.push(form);
    if (calls.length === 1) return { ok: true };
    return { ok: true, data: submitted };
  });
  expect(await screen.findByRole("alert")).toHaveTextContent("No receipt was returned");
  await waitFor(() => expect(screen.getByText("Invite")).toBeEnabled());
  expect(screen.getByRole("textbox")).toHaveValue("Candidate list");
  fireEvent.click(screen.getByText("Invite"));
  await screen.findByRole("status");
  expect(calls).toHaveLength(2);
  expect(calls[0]!.get("_idem")).toBeTruthy();
  expect(calls[1]!.get("_idem")).toEqual(calls[0]!.get("_idem"));
});

it("distinguishes queued, sent and rejected contacts and hides unmapped legacy links", async () => {
  view(async () => ({
    ok: true,
    data: {
      items: [{ status: "created" }, { status: "sent" }, { status: "sent", link: first }],
      skipped: [{ csv_row: 5, reason: "phone-required" }],
    },
  }));
  expect(await screen.findByRole("status")).toHaveTextContent("1 sent · 1 awaiting delivery · 1 skipped");
  expect(screen.getByText(/No source row/)).toBeVisible();
  expect(screen.getByText(/CSV row 5/)).toHaveTextContent("valid mobile number");
  expect(screen.queryByRole("button", { name: /Copy/ })).toBeNull();
});
