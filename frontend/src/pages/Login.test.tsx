import { fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { expect, test, vi } from "vitest";
import { AuthProvider } from "../contexts/AuthContext";
import * as apiClient from "../lib/api";
import { Login } from "./Login";

test("displays clickable non-admin demo credentials on login page and fills inputs", () => {
  render(
    <AuthProvider>
      <MemoryRouter>
        <Login />
      </MemoryRouter>
    </AuthProvider>,
  );

  expect(screen.getByText(/Demo Credentials \(Click to Fill\)/i)).toBeVisible();
  expect(screen.queryByText("admin@crimelens.ai")).not.toBeInTheDocument();
  expect(screen.queryByRole("button", { name: /^Admin/i })).not.toBeInTheDocument();
  expect(screen.getByText("investigator@crimelens.ai")).toBeVisible();
  expect(screen.getByText("Investigator123!")).toBeVisible();
  expect(screen.getByText("analyst@crimelens.ai")).toBeVisible();
  expect(screen.getByText("Analyst123!")).toBeVisible();

  fireEvent.click(screen.getByRole("button", { name: /Investigator/i }));
  expect(screen.getByLabelText(/Username/i)).toHaveValue("investigator@crimelens.ai");
  expect(screen.getByLabelText(/Password/i)).toHaveValue("Investigator123!");
});


test("shows public investigator credentials without filling or submitting the sign-in form", () => {
  const site = vi.spyOn(apiClient, "isPublicDemoSite").mockReturnValue(true);
  try {
    render(
      <AuthProvider>
        <MemoryRouter>
          <Login />
        </MemoryRouter>
      </AuthProvider>,
    );

    expect(screen.getByRole("heading", { name: "Investigator demo access" })).toBeVisible();
    expect(screen.getByText(/please allow up to 2 minutes for the graphs to load/i)).toBeVisible();
    expect(screen.getByText("investigator@crimelens.ai")).toBeVisible();
    expect(screen.getByText("Investigator123!")).toBeVisible();
    expect(screen.queryByText("analyst@crimelens.ai")).not.toBeInTheDocument();
    expect(screen.getByLabelText("Username")).toHaveValue("");
    expect(screen.getByLabelText("Password")).toHaveValue("");
  } finally {
    site.mockRestore();
  }
});

test("limits the judge credentials to the public demo domain and its designated backend", () => {
  const domain = "crime-lens-ai-two.vercel.app";
  const backend = "https://crimelens-api-xdye.onrender.com";

  expect(apiClient.isPublicDemoSite(domain, backend)).toBe(true);
  expect(apiClient.isPublicDemoSite("officers.example.com", backend)).toBe(false);
  expect(apiClient.isPublicDemoSite(domain, "https://officers.example.com")).toBe(false);
});
