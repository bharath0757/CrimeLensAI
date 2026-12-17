from unittest.mock import AsyncMock


def test_entity_brief_returns_linked_cases_centrality_anomalies_offsets_and_paths(
    client, admin_auth_headers, monkeypatch,
):
    from app.integrations.graph_integration import IntegratedGraphService

    monkeypatch.setattr(IntegratedGraphService, "_request", AsyncMock(return_value=None))

    resp = client.get(
        "/api/v1/entities/ent-DEMO-FIR-001-suresh_sharma/brief",
        headers=admin_auth_headers,
    )
    assert resp.status_code == 200
    brief = resp.json()
    assert brief["name"] == "Suresh Sharma"
    assert brief["case_id"] == "DEMO-FIR-001"
    assert brief["disposition"] == "INVESTIGATIVE_LEAD_NOT_FACT"
    assert brief["centrality"] is not None
    assert brief["centrality"]["combined_score"] > 0
    assert len(brief["relationships"]) >= 5
    assert len(brief["source_evidence"]) >= 1
    assert len(brief["shortest_paths"]) >= 1
    assert any(p["path_found"] for p in brief["shortest_paths"])


def test_entity_brief_enforces_case_access_and_masks_victim_pii(
    client, admin_auth_headers, investigator_auth_headers, monkeypatch,
):
    from app.integrations.graph_integration import IntegratedGraphService

    monkeypatch.setattr(IntegratedGraphService, "_request", AsyncMock(return_value=None))

    hidden_case = client.post(
        "/api/v1/cases",
        headers=admin_auth_headers,
        json={"title": "Restricted Brief Case", "description": "Admin only"},
    ).json()["id"]
    hidden_ent = client.post(
        f"/api/v1/cases/{hidden_case}/entities",
        headers=admin_auth_headers,
        json={"name": "Secret Suspect", "entity_type": "PERSON"},
    ).json()["id"]

    denied = client.get(f"/api/v1/entities/{hidden_ent}/brief", headers=investigator_auth_headers)
    assert denied.status_code == 403

    own_case = client.post(
        "/api/v1/cases",
        headers=investigator_auth_headers,
        json={"title": "Victim Brief Case", "description": "Victim privacy"},
    ).json()["id"]
    victim = client.post(
        f"/api/v1/cases/{own_case}/entities",
        headers=investigator_auth_headers,
        json={
            "name": "Protected Brief Complainant",
            "entity_type": "PERSON",
            "properties": {
                "privacy_classification": "VICTIM_PII",
                "occurrences": [{"document_id": "doc-v", "start_offset": 12, "end_offset": 38, "value": "Protected Brief Complainant"}],
            },
        },
    ).json()["id"]

    allowed = client.get(f"/api/v1/entities/{victim}/brief", headers=investigator_auth_headers)
    assert allowed.status_code == 200
    assert "Protected Brief Complainant" not in allowed.text
    assert allowed.json()["name"] == "[VICTIM DATA MASKED]"
    assert allowed.json()["is_masked"] is True
    assert allowed.json()["source_evidence"][0]["start_offset"] == 12
