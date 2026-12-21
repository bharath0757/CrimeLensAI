import asyncio
from datetime import UTC, datetime
from unittest.mock import AsyncMock

import httpx
import pytest
from fastapi import HTTPException

from app.repositories.case_repo import InMemoryCaseRepository
from app.repositories.entity_repo import InMemoryEntityRepository
from app.repositories.relationship_repo import InMemoryRelationshipRepository
from app.schemas.case import CaseCreate
from app.schemas.entity import EntityCreate, EntityType
from app.schemas.user import UserResponse
from app.services.anomalies import AnomalyService


def _user(role: str = "INVESTIGATOR") -> UserResponse:
    return UserResponse(
        id="officer",
        email="officer@test.example",
        full_name="Test Officer",
        role=role,
        created_at=datetime.now(UTC),
        updated_at=datetime.now(UTC),
    )


def test_anomaly_service_scopes_cases_masks_victims_and_audits_ack():
    async def exercise() -> None:
        cases = InMemoryCaseRepository()
        cases._cases.clear()
        ents = InMemoryEntityRepository()
        ents._entities.clear()
        rels = InMemoryRelationshipRepository()

        c1 = await cases.create(CaseCreate(title="Visible Anomaly Case", description="test"), "officer")
        c2 = await cases.create(CaseCreate(title="Restricted Anomaly Case", description="test"), "other-officer")
        victim = await ents.create(c1.id, EntityCreate(
            name="Protected Victim",
            entity_type=EntityType.PERSON,
            properties={"privacy_classification": "VICTIM_PII"},
        ))

        calls: list[str] = []

        def handle(request: httpx.Request) -> httpx.Response:
            calls.append(f"{request.method}:{request.url.path}")
            if request.method == "POST":
                return httpx.Response(200, json={"anomaly": {"id": "anom-vis", "status": "ACKNOWLEDGED"}})
            return httpx.Response(200, json={"anomalies": [
                {
                    "id": "anom-vis",
                    "detector": "CDR_CALL_BURST",
                    "category": "CDR",
                    "severity": "HIGH",
                    "confidence": 0.9,
                    "ml_outlier_score": 0.78,
                    "title": "Call burst involving Protected Victim",
                    "reason": "Protected Victim linked to 6 burst calls.",
                    "case_ids": [c1.id],
                    "entity_ids": [victim.id],
                    "edge_ids": [],
                    "evidence_refs": [],
                    "disposition": "INVESTIGATIVE_LEAD_NOT_FACT",
                    "status": "NEW",
                    "created_at": "2026-09-04T12:00:00Z",
                },
                {
                    "id": "anom-hid",
                    "detector": "TXN_CIRCULAR_FLOW",
                    "category": "TRANSACTION",
                    "severity": "CRITICAL",
                    "confidence": 0.95,
                    "title": "Secret circular flow",
                    "reason": "Must stay hidden",
                    "case_ids": [c1.id, c2.id],
                    "entity_ids": [],
                    "edge_ids": [],
                    "evidence_refs": [],
                    "disposition": "INVESTIGATIVE_LEAD_NOT_FACT",
                    "status": "NEW",
                    "created_at": "2026-09-04T12:00:00Z",
                },
            ]})

        audit = AsyncMock()
        svc = AnomalyService(cases=cases, entities=ents, relationships=rels, transport=httpx.MockTransport(handle), audit=audit)

        items = await svc.list_for_user(_user())
        assert [i.id for i in items] == ["anom-vis"]
        assert "Protected Victim" not in items[0].title
        assert "Protected Victim" not in items[0].reason
        assert items[0].entity_labels == ["[VICTIM DATA MASKED]"]

        with pytest.raises(HTTPException) as analyst_err:
            await svc.acknowledge("anom-vis", _user("ANALYST"))
        assert analyst_err.value.status_code == 403

        with pytest.raises(HTTPException) as hidden_err:
            await svc.acknowledge("anom-hid", _user())
        assert hidden_err.value.status_code == 404

        ack = await svc.acknowledge("anom-vis", _user())
        assert ack.status == "ACKNOWLEDGED"
        assert [c.args[2] for c in audit.await_args_list] == ["ANOMALY_ACK_REQUESTED", "ANOMALY_ACKNOWLEDGED"]

    asyncio.run(exercise())


def test_anomaly_endpoints_require_case_access(client, admin_auth_headers, investigator_auth_headers):
    from app.services.anomalies import get_anomaly_service

    resp = client.post("/api/v1/cases", headers=admin_auth_headers, json={"title": "Private Anomaly Case", "description": "test"})
    assert resp.status_code == 201
    hidden_id = resp.json()["id"]

    denied = client.get(f"/api/v1/cases/{hidden_id}/anomalies", headers=investigator_auth_headers)
    assert denied.status_code == 403

    mock_svc = AsyncMock()
    mock_svc.list_for_user.return_value = []
    from app.main import app
    app.dependency_overrides[get_anomaly_service] = lambda: mock_svc
    try:
        dash = client.get("/api/v1/dashboard/anomalies", headers=investigator_auth_headers)
        assert dash.status_code == 200
        assert dash.json()["total"] == 0
    finally:
        app.dependency_overrides.pop(get_anomaly_service, None)
