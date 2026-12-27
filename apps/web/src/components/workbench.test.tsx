import { expect, it } from "vitest";
import { fireEvent, render, screen } from "@testing-library/react";
import { InterviewRehearsal } from "./workbench";

it("keeps individual STAR notes and pauses the timer", () => {
  render(
    <InterviewRehearsal
      fa={false}
      roles={[{ id: "1", title_en: "Sales", title_fa: "فروش", summary_fa: "", summary_en: "Pitch" }]}
    />,
  );
  fireEvent.change(screen.getByRole("textbox"), { target: { value: "Example" } });
  fireEvent.click(screen.getByText("Action"));
  expect((screen.getByRole("textbox") as HTMLTextAreaElement).value).toBe("");
  expect(screen.getByText("Save notes").getAttribute("href")).toContain("Example");
  fireEvent.click(screen.getByText("Start"));
  fireEvent.click(screen.getByText("Pause"));
  expect(screen.getByText("Start")).toBeTruthy();
});
