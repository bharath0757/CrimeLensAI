import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { expect, test, vi } from "vitest";
import { api } from "../lib/api";
import type { CaseRecord } from "../lib/contracts";
import { NetworkAnalysis } from "./NetworkAnalysis";

vi.mock("../contexts/ThemeContext", () => ({ useTheme: () => ({ theme: "dark" }) }));
vi.mock("react-force-graph-2d", () => ({ default: () => null }));

test("opens a case outside the first page and matches the alert to graph nodes and edges", async () => {
  vi.stubGlobal("ResizeObserver", class { observe() {} disconnect() {} });
  const target = { id: "case-105", case_number: "FIR-105", title: "Synthetic graph" } as CaseRecord;
  vi.spyOn(api.cases, "metadata").mockResolvedValue({ total: 105, items: [] });
  vi.spyOn(api.cases, "get").mockResolvedValue(target);
  vi.spyOn(api.dashboard, "anomalyFocus").mockResolvedValue({
    id: "alert-A", detector: "circular_flow", title: "Circular flow", severity: "HIGH", status: "NEW",
    explanation: "Transfers returned to the origin.", case_ids: [target.id], entity_ids: ["a","b"],
    edge_ids: ["ab"], created_at: "2026-01-01T00:00:00Z",
  });
  vi.spyOn(api.graph, "getCaseGraph").mockResolvedValue({
    nodes: ["a","b"].map(id => ({ id, label: id, type: "BANK_ACCOUNT" })),
    edges: [{ id: "ab", source: "a", target: "b", type: "TRANSFERRED_TO" }],
  });
  vi.spyOn(api.graph, "getCaseLinkage").mockResolvedValue({ case_id: target.id, linked_cases: [], source: "graph_service" });
  try {
    render(<MemoryRouter initialEntries={["/network?caseId=case-105&alertId=alert-A"]}><NetworkAnalysis /></MemoryRouter>);
    expect(await screen.findByText(/Linked nodes: 2 · Evidence edges: 1/)).toBeVisible();
    expect(api.cases.get).toHaveBeenCalledWith("case-105");
    expect(api.dashboard.anomalyFocus).toHaveBeenCalledWith("alert-A", expect.any(AbortSignal));
  } finally {
    vi.unstubAllGlobals();
  }
});
