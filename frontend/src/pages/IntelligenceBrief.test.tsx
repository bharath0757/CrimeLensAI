import { render, screen } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { beforeEach, expect, test, vi } from "vitest";
import { api } from "../lib/api";
import { IntelligenceBrief } from "./IntelligenceBrief";

beforeEach(() => {
  vi.spyOn(api.cases, "metadata").mockResolvedValue({
    total: 1,
    items: [{ id: "DEMO-FIR-001", case_number: "DEMO-FIR-001", title: "Courier Phishing", description: "", status: "OPEN", entity_count: 5, document_count: 1 }],
  });
  vi.spyOn(api.entities, "listByCase").mockResolvedValue({
    total: 2,
    items: [
      { id: "ent-1", name: "Suresh Sharma", entity_type: "PERSON", confidence_score: 0.98, review_status: "CONFIRMED" },
      { id: "ent-2", name: "9000990189", entity_type: "PHONE_NUMBER", confidence_score: 0.99, review_status: "CONFIRMED" },
    ],
  });
  vi.spyOn(api.entities, "getBrief").mockResolvedValue({
    entity_id: "ent-1",
    case_id: "DEMO-FIR-001",
    name: "Suresh Sharma",
    entity_type: "PERSON",
    description: "Primary suspect",
    confidence_score: 0.98,
    review_status: "CONFIRMED",
    is_masked: false,
    centrality: {
      rank: 1,
      entity_id: "ent-1",
      name: "Suresh Sharma",
      entity_type: "PERSON",
      centrality: { degree: 0.85, betweenness: 0.62, pagerank: 0.31 },
      combined_score: 0.88,
      community_id: 1,
      community_label: "Cluster 1",
      linked_cases_count: 2,
      bridge_clusters_count: 2,
      explanation: "Ranks #1 in network influence: bridges 2 clusters, links to 2 cases.",
      disposition: "INVESTIGATIVE_LEAD_NOT_FACT",
    },
    linked_cases: [{
      case_id: "DEMO-FIR-002",
      case_number: "DEMO-FIR-002",
      title: "Marketplace Fraud",
      link_strength: 0.89,
      explanation: "Shares phone 9000990189",
    }],
    relationships: [{
      id: "rel-1",
      direction: "OUTGOING",
      relationship_type: "SEEN_AT",
      peer_id: "ent-loc",
      peer_name: "Charbagh Bus Stand",
      peer_type: "LOCATION",
      description: "Surveillance sighting",
      confidence_score: 0.95,
    }],
    active_anomalies: [{
      id: "anom-1",
      detector: "CDR_CALL_BURST",
      category: "CDR",
      severity: "HIGH",
      confidence: 0.87,
      ml_outlier_score: 0.79,
      title: "Call Burst Detected",
      reason: "Placed 6 calls within 60 minutes.",
      case_ids: ["DEMO-FIR-001"],
      entity_ids: ["ent-1"],
      edge_ids: [],
      evidence_refs: [],
      disposition: "INVESTIGATIVE_LEAD_NOT_FACT",
      status: "NEW",
      created_at: "2026-01-15T00:00:00Z",
    }],
    source_evidence: [{
      document_id: "doc-fir-1",
      source_field: "fir_text",
      start_offset: 104,
      end_offset: 117,
      source_sha256: "a".repeat(64),
      value: "Suresh Sharma",
    }],
    shortest_paths: [{
      target_entity_id: "ent-2",
      target_name: "9000990189",
      target_type: "PHONE_NUMBER",
      path_found: true,
      hop_count: 1,
      steps: [{ source_label: "Suresh Sharma", relationship_type: "USED_PHONE", target_label: "9000990189" }],
      summary: "Suresh Sharma -> 9000990189",
    }],
    disposition: "INVESTIGATIVE_LEAD_NOT_FACT",
    disclaimer: "Investigative leads only.",
  });
});

test("renders Intelligence Brief sections with offsets, anomalies, centrality, and shortest paths", async () => {
  render(
    <MemoryRouter initialEntries={["/entities/ent-1/brief?caseId=DEMO-FIR-001"]}>
      <Routes>
        <Route path="/entities/:entityId/brief" element={<IntelligenceBrief />} />
      </Routes>
    </MemoryRouter>,
  );

  expect(await screen.findByRole("heading", { name: "Suresh Sharma" })).toBeVisible();
  expect(screen.getByText("#1")).toBeVisible();
  expect(screen.getByText("Call Burst Detected")).toBeVisible();
  expect(screen.getByText("104–117")).toBeVisible();
  expect(screen.getByText("Suresh Sharma -> 9000990189")).toBeVisible();
  expect(screen.getByText(/DEMO-FIR-002 — Marketplace Fraud/)).toBeVisible();
});
