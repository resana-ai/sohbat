import { act, fireEvent, renderHook, screen, waitFor, within } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { renderUI, translator } from "@/test/intl";
import { ActionButton, ActionForm, SubmitButton, useDebounced, useFieldError } from "./action-form";
import { Pager, param } from "./pager";

vi.mock("@/i18n/navigation", () => ({ Link: "a" }));
vi.mock("next-intl/server", () => ({ getTranslations: async (ns: string) => translator(ns, "en") }));
const { toast } = vi.hoisted(() => ({ toast: vi.fn() }));
vi.mock("@resana/ui/toast", () => ({ toast }));
afterEach(() => {
  vi.useRealTimers();
  vi.clearAllMocks();
});

it("returns both links to practice history without losing template filters", async () => {
  const params = { role: "customer service", type: "mixed", cursor: "previous" };
  renderUI(<>{await Pager({ path: "/practice", params, next: "next+=", anchor: "history" })}</>, "en");
  const hrefs = screen.getAllByRole("link").map((link) => link.getAttribute("href"));
  expect(hrefs).toEqual([
    "/practice?role=customer+service&type=mixed#history",
    "/practice?role=customer+service&type=mixed&cursor=next%2B%3D#history",
  ]);
});

it("preserves duplicate values in a link and removes the opaque cursor from the first page", async () => {
  const params = { q: ["a+b", "other"], cursor: "old", ignored: undefined, state: "pending" };
  renderUI(<>{await Pager({ path: "/records", params, next: "next+=" })}</>, "en");
  const hrefs = screen.getAllByRole("link").map((link) => link.getAttribute("href"));
  expect(hrefs).toEqual([
    "/records?q=a%2Bb&q=other&state=pending",
    "/records?q=a%2Bb&q=other&state=pending&cursor=next%2B%3D",
  ]);
  expect(param(params, "q")).toBe("a+b");
  expect(param({ q: "" }, "q")).toBeUndefined();
  expect(param({}, "q")).toBeUndefined();
  expect(await Pager({ path: "/records", params: {} })).toBeNull();
});

it("keeps first and last page actions independently usable", async () => {
  const start = renderUI(<>{await Pager({ path: "/records", params: {}, next: "x" })}</>, "en");
  expect(screen.getByRole("link")).toHaveAttribute("href", "/records?cursor=x");
  start.unmount();
  renderUI(<>{await Pager({ path: "/records", params: { cursor: "x" } })}</>, "en");
  expect(screen.getByRole("link")).toHaveAttribute("href", "/records");
});

it("requires confirmation and preserves the operation key during a retry", async () => {
  const action = vi.fn(async (data: FormData) => ({ ok: true as const, message: String(data.get("id")) }));
  const first = { ok: false as const, error: { title: "Paused", status: 409 } };
  const calls: FormData[] = [];
  renderUI(
    <ActionButton
      fields={{ id: "row" }}
      confirm={{ title: "Proceed?", label: "Apply" }}
      action={async (data) => {
        calls.push(data);
        return calls.length === 1 ? first : action(data);
      }}
    >
      Review
    </ActionButton>,
    "en",
  );
  const open = screen.getByRole("button", { name: "Review" });
  fireEvent.click(open);
  const modal = await screen.findByRole("alertdialog");
  expect(calls).toHaveLength(0);
  const submit = () => within(modal).getByRole("button", { name: "Apply" });
  fireEvent.click(submit());
  await waitFor(() => expect(calls).toHaveLength(1));
  await waitFor(() => expect(submit()).toBeEnabled());
  fireEvent.click(submit());
  await waitFor(() => expect(screen.queryByRole("alertdialog")).toBeNull());
  expect(action).toHaveBeenCalledTimes(1);
  expect(calls[0]!.get("id")).toBe("row");
  expect(calls[0]!.get("_idem")).toBeTruthy();
  expect(calls[1]!.get("_idem")).toBe(calls[0]!.get("_idem"));
});

it("creates a fresh operation key for the next successful action", async () => {
  const keys: FormDataEntryValue[] = [];
  renderUI(
    <ActionButton
      action={async (data) => {
        keys.push(data.get("_idem")!);
        return { ok: true };
      }}
      success="Saved"
    >
      Apply
    </ActionButton>,
    "en",
  );
  const submit = screen.getByRole("button", { name: "Apply" });
  fireEvent.click(submit);
  await waitFor(() => expect(submit).toBeEnabled());
  fireEvent.click(submit);
  await waitFor(() => expect(new Set(keys).size).toBe(2));
});

it("keeps a field rejection local and includes controls associated from outside the form", async () => {
  const complete = vi.fn();
  const posts: FormData[] = [];
  function TitleError() {
    return <small>{useFieldError("title")}</small>;
  }
  renderUI(
    <>
      <ActionForm
        id="set-title"
        aria-label="Title editor"
        reset
        onSuccess={complete}
        action={async (data) => {
          posts.push(data);
          if (posts.length === 1)
            return {
              ok: false,
              error: {
                status: 422,
                title: "Fix the title",
                fields: { title: "Give more details" },
              },
            };
          return { ok: true, message: "Updated title" };
        }}
      >
        <input name="title" aria-label="Title" />
        <TitleError />
        <SubmitButton>Update</SubmitButton>
      </ActionForm>
      <input type="checkbox" name="record" value="s2" form="set-title" defaultChecked />
    </>,
    "en",
  );
  const field = screen.getByRole("textbox", { name: "Title" });
  const submit = screen.getByRole("button", { name: "Update" });
  fireEvent.change(field, { target: { value: "Small" } });
  fireEvent.click(submit);
  expect(await screen.findByText("Give more details")).toBeVisible();
  expect(screen.getByText("Fix the title")).toBeVisible();
  expect(field).toHaveValue("Small");
  expect(toast).not.toHaveBeenCalled();
  expect(complete).not.toHaveBeenCalled();
  await waitFor(() => expect(submit).toBeEnabled());
  fireEvent.change(field, { target: { value: "Technical interview" } });
  fireEvent.click(submit);
  await waitFor(() => expect(complete).toHaveBeenCalledOnce());
  expect(posts[1]!.get("record")).toBe("s2");
  expect(posts[1]!.get("title")).toBe("Technical interview");
  expect(toast).toHaveBeenCalledWith({ title: "Updated title", tone: "success" });
  await waitFor(() => expect(screen.queryByText("Give more details")).toBeNull());
  expect(field).toHaveValue("");
});

it("keeps only the latest text while typing a query", () => {
  vi.useFakeTimers();
  const hook = renderHook((query: string) => useDebounced(query), { initialProps: "" });
  hook.rerender("مصا");
  act(() => {
    vi.advanceTimersByTime(250);
  });
  hook.rerender("مصاحبه");
  act(() => {
    vi.advanceTimersByTime(250);
  });
  expect(hook.result.current).toBe("");
  act(() => {
    vi.advanceTimersByTime(50);
  });
  expect(hook.result.current).toBe("مصاحبه");
  hook.unmount();
});
