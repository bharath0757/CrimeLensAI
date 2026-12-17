from unittest.mock import AsyncMock

from app.api.v1.endpoints import ingestion


def test_demo_suspect_has_all_eight_sources_in_one_graph(client, admin_auth_headers, monkeypatch):
    from app.integrations.graph_integration import IntegratedGraphService

    monkeypatch.setattr(IntegratedGraphService, "_request", AsyncMock(return_value=None))

    graph_resp = client.get("/api/v1/cases/DEMO-FIR-001/graph", headers=admin_auth_headers)
    assert graph_resp.status_code == 200
    graph = graph_resp.json()

    node_types = {node["type"] for node in graph["nodes"]}
    edge_types = {edge["type"] for edge in graph["edges"]}

    assert {"PERSON", "PHONE_NUMBER", "VEHICLE", "UPI_ID", "LOCATION", "SOCIAL_HANDLE", "CRIMINAL_RECORD", "INTELLIGENCE_REPORT", "ORGANIZATION"}.issubset(node_types)
    assert {"CALLED", "TRANSFERRED_TO", "PRIOR_OFFENCE_IN", "SEEN_AT", "OPERATES_HANDLE", "MENTIONS", "FOLLOWS", "LINKED_BY_INTEL", "REPORTED_BY"}.issubset(edge_types)


def test_multisource_structured_ingestion_endpoints_and_audit(client, investigator_auth_headers, monkeypatch):
    case_resp = client.post(
        "/api/v1/cases",
        headers=investigator_auth_headers,
        json={"title": "Multisource Intake Test", "description": "All 4 new sources"},
    )
    assert case_resp.status_code == 201
    case_id = case_resp.json()["id"]

    samples = {
        "criminal_history": {
            "kind": "criminal_history",
            "input_rows": 1,
            "records": [{
                "record_id": "CR-T1",
                "row_number": 2,
                "source": "Suresh Sharma",
                "target": "CR-T1: Fraud (IPC 420)",
                "source_type": "PERSON",
                "target_type": "CRIMINAL_RECORD",
                "timestamp": "2024-01-10T00:00:00+00:00",
                "relationship_type": "PRIOR_OFFENCE_IN",
                "description": "Prior fraud case",
                "auxiliary_entities": [{"entity_type": "PHONE_NUMBER", "value": "9000990189", "column": "phone"}],
            }],
        },
        "surveillance": {
            "kind": "surveillance",
            "input_rows": 1,
            "records": [{
                "record_id": "SURV-T1",
                "row_number": 2,
                "source": "Suresh Sharma",
                "target": "Charbagh Lucknow",
                "source_type": "PERSON",
                "target_type": "LOCATION",
                "timestamp": "2026-01-15T18:30:00+00:00",
                "relationship_type": "SEEN_AT",
                "description": "Spotted near station",
                "auxiliary_entities": [{"entity_type": "VEHICLE", "value": "UP32AB2618", "column": "vehicle"}],
            }],
        },
        "social_media": {
            "kind": "social_media",
            "input_rows": 1,
            "records": [{
                "record_id": "SM-T1",
                "row_number": 2,
                "source": "@suresh_ops",
                "target": "@mule_ops",
                "source_type": "SOCIAL_HANDLE",
                "target_type": "SOCIAL_HANDLE",
                "timestamp": "2026-01-15T19:00:00+00:00",
                "relationship_type": "FOLLOWS",
                "description": "Telegram follow",
                "auxiliary_entities": [{"entity_type": "PERSON", "value": "Suresh Sharma", "column": "author_name"}],
            }],
        },
        "intelligence": {
            "kind": "intelligence",
            "input_rows": 1,
            "records": [{
                "record_id": "INT-T1",
                "row_number": 2,
                "source": "Suresh Sharma",
                "target": "INT-T1: Cyber Cell (HIGH)",
                "source_type": "PERSON",
                "target_type": "INTELLIGENCE_REPORT",
                "timestamp": "2026-01-16T08:00:00+00:00",
                "relationship_type": "LINKED_BY_INTEL",
                "description": "Cyber cell report",
                "auxiliary_entities": [{"entity_type": "ORGANIZATION", "value": "Cyber Cell", "column": "agency"}],
            }],
        },
    }

    for kind, validated in samples.items():
        monkeypatch.setattr(ingestion, "validate_evidence", AsyncMock(return_value=validated))
        resp = client.post(
            f"/api/v1/cases/{case_id}/ingestion/csv?kind={kind}",
            headers=investigator_auth_headers,
            files={"file": (f"{kind}.csv", f"header\n{kind}-row\n".encode(), "text/csv")},
        )
        assert resp.status_code == 202
        body = resp.json()
        assert body["kind"] == kind
        assert body["inserted_records"] == 1
        assert body["status"] == "COMPLETED"

    graph_resp = client.get(f"/api/v1/cases/{case_id}/graph", headers=investigator_auth_headers)
    assert graph_resp.status_code == 200
    edge_types = {edge["type"] for edge in graph_resp.json()["edges"]}
    assert {"PRIOR_OFFENCE_IN", "SEEN_AT", "FOLLOWS", "OPERATES_HANDLE", "LINKED_BY_INTEL", "REPORTED_BY"}.issubset(edge_types)
