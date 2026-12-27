import { fireEvent, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { renderUI, MESSAGES } from "@/test/intl";
import { KitSelector } from "./kit-selector";

const kit = {
  id: "kv_2",
  kit_id: "kit_1",
  version: 2,
  title: "Evening",
  role_fa: "پشتیبانی",
  role_en: "Support",
  language: "en" as const,
  duration_min: 20,
  published_at: "2026-10-02T06:00:00Z",
  status: "published" as const,
};
const initial = { items: [{ ...kit, id: "kv_recent", title: "Other" }], next_cursor: "older", total: 13 };
afterEach(() => vi.unstubAllGlobals());

for (const locale of ["fa", "en"] as const)
  it("pages and submits the chosen snapshot in " + locale, async () => {
    const t = MESSAGES[locale].kitSelection;
    const fetch = vi.fn().mockImplementation(async () => Response.json({ items: [kit], next_cursor: null, total: 13 }));
    vi.stubGlobal("fetch", fetch);
    renderUI(
      <form>
        <KitSelector initial={initial} />
      </form>,
      locale,
    );
    const field = screen.getByRole("combobox");
    const form = () => new FormData(document.querySelector("form")!);
    expect(form().has("kit_id")).toBe(false);
    fireEvent.click(screen.getByRole("button", { name: t.next }));
    await screen.findByRole("option", { name: /Evening/ });
    expect(fetch.mock.calls[0]![0]).toContain("cursor=older");
    fireEvent.change(field, { target: { value: "kv_2" } });
    expect(form().get("kit_id")).toBe("kit_1");
    expect(form().get("kit_version_id")).toBe("kv_2");
    fireEvent.change(screen.getByRole("searchbox"), { target: { value: "support" } });
    fireEvent.change(screen.getByRole("textbox"), { target: { value: "۲" } });
    expect(form().has("kit_id")).toBe(false);
    await waitFor(() => expect(fetch).toHaveBeenCalledTimes(2));
    expect(fetch.mock.calls[1]![0]).toContain("q=support&version=2");
    expect(fetch.mock.calls[1]![0]).not.toContain("cursor=older");
    fetch.mockResolvedValueOnce(Response.json({ items: [{ ...kit, status: "retired" }], total: 1, next_cursor: null }));
    fireEvent.click(screen.getByRole("button", { name: t.retired }));
    await waitFor(() => expect(screen.getByRole("option", { name: /Evening/ })).toBeDisabled());
    expect(form().has("kit_id")).toBe(false);
    expect(field).toBeInvalid();
  });

it("clears stale results on failure and allows retry", async () => {
  const fetch = vi
    .fn()
    .mockResolvedValueOnce(new Response(null, { status: 503 }))
    .mockResolvedValueOnce(Response.json(initial));
  vi.stubGlobal("fetch", fetch);
  renderUI(<KitSelector initial={initial} />, "en");
  fireEvent.click(screen.getByRole("button", { name: "Next" }));
  fireEvent.click(await screen.findByRole("button", { name: "Try again" }, { timeout: 4000 }));
  await screen.findByRole("option", { name: /Other/ });
});
