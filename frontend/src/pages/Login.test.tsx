import { fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { expect, test } from "vitest";
import { AuthProvider } from "../contexts/AuthContext";
import { Login } from "./Login";

test("displays clickable demo credentials on login page and fills inputs", () => {
  render(
    <AuthProvider>
      <MemoryRouter>
        <Login />
      </MemoryRouter>
    </AuthProvider>,
  );

  expect(screen.getByText(/Demo Credentials \(Click to Fill\)/i)).toBeVisible();
  expect(screen.getByText("admin@crimelens.ai")).toBeVisible();
  expect(screen.getByText("AdminSecret123!")).toBeVisible();
  expect(screen.getByText("investigator@crimelens.ai")).toBeVisible();
  expect(screen.getByText("Investigator123!")).toBeVisible();
  expect(screen.getByText("analyst@crimelens.ai")).toBeVisible();
  expect(screen.getByText("Analyst123!")).toBeVisible();

  fireEvent.click(screen.getByRole("button", { name: /Investigator/i }));
  expect(screen.getByLabelText(/Username/i)).toHaveValue("investigator@crimelens.ai");
  expect(screen.getByLabelText(/Password/i)).toHaveValue("Investigator123!");
});
