import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, it } from "vitest";
import { CorrectionHistory, SourceTimestamp } from "./transcript-evidence";

afterEach(cleanup);

it.each(["en", "fa"])(
  "opens the matching timestamp for keyboard review and shows attribution in %s",
  async (locale) => {
    const user = userEvent.setup();
    const edits = [
      { segment_id: "answer", at: "2026-12-26T10:01:00Z", corrected_by: "usr_reviewer", reason: "Missing sentence" },
    ];
    render(
      <>
        <SourceTimestamp segmentId="answer" range="01:20–01:36" locale={locale} />
        <SourceTimestamp segmentId={null} range="00:05–00:11" locale={locale} />
        <details>
          <summary>Show transcript</summary>
          <div id="unrelated" tabIndex={-1}>
            First answer
          </div>
          <div id="segment-answer" tabIndex={-1}>
            Corrected answer
            <CorrectionHistory locale={locale} edits={edits} />
          </div>
        </details>
      </>,
    );
    expect(screen.getAllByRole("link")).toHaveLength(1);
    expect(screen.getByRole("link")).toHaveAccessibleName(/01:20/);
    await user.tab();
    await user.keyboard("{Enter}");
    expect(screen.getByText("Corrected answer")).toHaveFocus();
    expect(screen.getByText("usr_reviewer")).toBeVisible();
    expect(screen.getByText("Missing sentence")).toBeVisible();
    expect(document.querySelector("time")).toHaveAttribute("datetime", edits[0]!.at);
  },
);
