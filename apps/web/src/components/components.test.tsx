import { screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { renderUI } from "@/test/intl";
import { ScorePips } from "./score-pips";
import { Status } from "./status";

describe("the status badge", () => {
  it("says the status in the person's language and shows an unknown one as it is", () => {
    renderUI(<Status value="in_progress" />, "en");
    expect(screen.getByText(/progress/i)).toBeInTheDocument();
    renderUI(<Status value="something_new" />, "en");
    expect(screen.getByText("something_new")).toBeInTheDocument();
  });
  it("is Persian by default", () => {
    renderUI(<Status value="completed" />, "fa");
    expect(document.body.textContent).toMatch(/[\u0600-\u06FF]/);
  });
});

describe("score pips", () => {
  it("shows a 1 to 4 score and says it for screen readers", () => {
    renderUI(<ScorePips score={3} label="Ownership" />, "en");
    expect(screen.getByRole("img", { name: "Ownership: 3" })).toBeInTheDocument();
  });
  it("shows 'not enough evidence' as a dash, never a zero or a low score", () => {
    renderUI(<ScorePips score="insufficient_evidence" label="Writing" />, "en");
    expect(screen.getByRole("img", { name: "Writing: —" })).toBeInTheDocument();
    renderUI(<ScorePips score={null} label="Other" />, "en");
    expect(screen.getByRole("img", { name: "Other: —" })).toBeInTheDocument();
  });
});
