import { expect, test } from "@playwright/test";
import en from "../src/i18n/messages/en.json" with { type: "json" };
import fa from "../src/i18n/messages/fa.json" with { type: "json" };

test("the candidate sees the AI disclosure, can leave and can open practice in their language", async ({
  page,
}, info) => {
  const english = info.project.name.endsWith("-en");
  const messages = english ? en : fa;
  const path = english ? "/en" : "/";
  await page.goto(path);
  await expect(page.locator("html")).toHaveAttribute("dir", english ? "ltr" : "rtl");
  await expect(page.getByTestId("ai-badge")).toHaveText(messages.shell.ai);
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(messages.home.title);
  await expect(page.getByText(messages.shell.stopAnytime)).toBeVisible();
  const practice = page.getByRole("link", { name: messages.home.practiceCta });
  if (process.env.ROOM_PANEL_UNAVAILABLE === "1") {
    await expect(practice).toHaveCount(0);
    await expect(page.getByText(messages.home.panelUnavailable)).toBeVisible();
  } else {
    const target = new URL(
      process.env.WEB_URL ?? process.env.SOHBAT_WEB_URL ?? process.env.NEXT_PUBLIC_APP_URL ?? "http://localhost:3800",
    );
    await expect(practice).toBeVisible();
    await expect(practice).toHaveAttribute("referrerpolicy", "no-referrer");
    expect(await practice.evaluate((link: HTMLAnchorElement) => link.href)).toBe(new URL(path, target).href);
  }
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth)).toBe(
    true,
  );
});
