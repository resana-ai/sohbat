import { expect, it } from "vitest";
import { nextPracticeDate } from "./time";

it("uses Tehran midnight for the earliest interview date, including New Year", () => {
  expect(nextPracticeDate(new Date("2026-11-01T20:29:59Z"))).toBe("2026-11-02");
  expect(nextPracticeDate(new Date("2026-11-01T20:30:00Z"))).toBe("2026-11-03");
  expect(nextPracticeDate(new Date("2026-12-30T21:00:00Z"))).toBe("2027-01-01");
});
