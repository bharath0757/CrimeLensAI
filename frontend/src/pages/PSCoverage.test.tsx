import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { expect, test } from "vitest";
import { PSCoverage } from "./PSCoverage";

test("renders all 6 SIH26189 PS requirements with UI navigation links", () => {
  render(<MemoryRouter><PSCoverage /></MemoryRouter>);
  for (let i = 1; i <= 6; i += 1) {
    expect(screen.getByRole("region", { name: `Requirement ${i}` })).toBeVisible();
  }
  expect(screen.getByRole("link", { name: /Launch Demo Graph/i })).toHaveAttribute("href", "/network?caseId=DEMO-FIR-001");
});
