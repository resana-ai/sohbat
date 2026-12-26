import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { panelUrl } from "./panel-url";

beforeEach(() => {
  vi.stubEnv("ENVIRONMENT", "production");
  vi.stubEnv("WEB_URL", undefined);
  vi.stubEnv("SOHBAT_WEB_URL", undefined);
  vi.stubEnv("NEXT_PUBLIC_APP_URL", undefined);
});
afterEach(() => vi.unstubAllEnvs());

it("selects the current panel on every request, including promoted images", () => {
  expect(panelUrl("fa")).toBeNull();
  vi.stubEnv("NEXT_PUBLIC_APP_URL", "https://legacy.example.test/");
  expect(panelUrl("en")).toBe("https://legacy.example.test/en");
  vi.stubEnv("SOHBAT_WEB_URL", "https://helm.example.test/");
  expect(panelUrl("fa")).toBe("https://helm.example.test");
  vi.stubEnv("WEB_URL", "https://panel.example.test:8443");
  expect(panelUrl("en")).toBe("https://panel.example.test:8443/en");
  vi.stubEnv("WEB_URL", "https://alternate.example.test");
  expect(panelUrl("fa")).toBe("https://alternate.example.test");
});

it.each([
  "",
  "https://localhost:3800",
  "https://room.localhost",
  "https://127.0.0.1:3800",
  "https://[::1]",
  "https://0.0.0.0",
  "http://panel.example.test",
  "https://invalid:port",
  "https://user@panel.example.test",
  "https://panel.example.test/practice",
  "https://panel.example.test?item",
  "https://panel.example.test/#path",
  "https://one.example.test https://two.example.test",
])("hides a malformed production link without reviving a previous panel (%s)", (origin) => {
  vi.stubEnv("WEB_URL", origin);
  vi.stubEnv("NEXT_PUBLIC_APP_URL", "https://legacy.example.test");
  expect(panelUrl("en")).toBeNull();
});

it("offers local links exclusively in development", () => {
  vi.stubEnv("ENVIRONMENT", "development");
  expect(panelUrl("fa")).toBe("http://localhost:3800");
  vi.stubEnv("WEB_URL", "http://127.0.0.1:3801");
  expect(panelUrl("en")).toBe("http://127.0.0.1:3801/en");
  vi.stubEnv("ENVIRONMENT", "staging");
  expect(panelUrl("en")).toBeNull();
});
