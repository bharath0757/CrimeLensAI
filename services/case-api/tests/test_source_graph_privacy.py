import asyncio
import hashlib
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from fastapi import HTTPException

from app.api.v1.endpoints import graph, ingestion
from app.schemas.entity import EntityResponse, UnmaskRequest
from app.schemas.graph import GraphNode, GraphResponse, GraphStats
from app.schemas.user import UserRole


def run(awaitable):
    return asyncio.run(awaitable)


def actor(role=UserRole.INVESTIGATOR):
    return SimpleNamespace(id="reviewer", role=role)


def cases():
    return SimpleNamespace(get_by_id=AsyncMock(return_value=SimpleNamespace(
        owner_id="reviewer", assigned_investigator_ids=[],
    )))


@pytest.fixture
def source(monkeypatch):
    body = '{"person":"Fictional Person","note":"test record"}'
    get = AsyncMock(return_value=(body, hashlib.sha256(body.encode()).hexdigest()))
    audit = AsyncMock()
    monkeypatch.setattr(ingestion.structured_ingestion, "get_source", get)
    monkeypatch.setattr(ingestion, "record_security_event", audit)
    return body, get, audit


def test_default_download_masks_entire_protected_batch_across_pages(source):
    body, _, audit = source
    ordinary = SimpleNamespace(properties={})
    victim = SimpleNamespace(properties={"subject_role": "COMPLAINANT"})
    entities = SimpleNamespace(list_by_case=AsyncMock(side_effect=[([ordinary]*200, 201), ([victim], 201)]))
    result = run(ingestion.ingestion_source("case", "batch", actor(UserRole.ANALYST), cases(), entities))
    assert body.encode() != result.body and b"Fictional Person" not in result.body
    assert result.headers["X-Evidence-Redacted"] == "true"
    assert result.headers["X-Content-SHA256"] == hashlib.sha256(result.body).hexdigest()
    assert result.headers["Cache-Control"] == "no-store"
    assert audit.await_args.kwargs["payload"] == {"redacted": True}


def test_unprotected_download_keeps_original_bytes_and_logs_access(source):
    body, _, audit = source
    entities = SimpleNamespace(list_by_case=AsyncMock(return_value=([], 0)))
    result = run(ingestion.ingestion_source("case", "batch", actor(), cases(), entities))
    assert result.body == body.encode()
    assert result.headers["X-Evidence-Redacted"] == "false"
    assert audit.await_args.kwargs["action"] == "STRUCTURED_SOURCE_READ"


def test_original_requires_role_case_access_and_meaningful_reason(source):
    _, get, _ = source
    request = UnmaskRequest(reason="Review fictional source attribution")
    unauthorized = SimpleNamespace(id="other", role=UserRole.INVESTIGATOR)
    for user, reason, expected in [
        (actor(UserRole.ANALYST), request, 403), (unauthorized, request, 403),
        (actor(), UnmaskRequest(reason=" " * 12), 422),
    ]:
        with pytest.raises(HTTPException) as exc:
            run(ingestion.unmask_ingestion_source("case", "batch", reason, user, cases()))
        assert exc.value.status_code == expected
    get.assert_not_awaited()


def test_original_disclosure_requires_successful_audit(source):
    body, _, audit = source
    request = UnmaskRequest(reason="Review fictional source attribution")
    result = run(ingestion.unmask_ingestion_source("case", "batch", request, actor(), cases()))
    assert result.body == body.encode()
    audit.assert_awaited_once_with(actor="reviewer", action="VICTIM_PII_UNMASKED",
                                   resource_type="INGESTION_BATCH", record_id="batch",
                                   case_id="case", payload={"reason":request.reason})
    audit.side_effect = RuntimeError("audit unavailable")
    with pytest.raises(RuntimeError, match="audit unavailable"):
        run(ingestion.unmask_ingestion_source("case", "batch", request, actor(), cases()))


def test_graph_and_stats_mask_both_hub_name_forms_without_mutating_service_result():
    secret = "Fictional Person"
    victim = EntityResponse.model_construct(id="v", name=secret, properties={"is_victim":True})
    public = SimpleNamespace(id="p", properties={})
    entities = SimpleNamespace(get_by_id=AsyncMock(side_effect={"v":victim, "p":public, "missing":None}.get))
    stats = GraphStats(top_connected_entities=[
        {"id":"v", "name":secret, "entity_name":secret, "degree":3},
        {"entity_id":"missing", "entity_name":secret, "degree":2},
        {"id":"p", "name":"Public fixture", "degree":1},
    ])
    topology = GraphResponse(case_id="case", nodes=[GraphNode(id="v", type="PERSON", label=secret)],
                             edges=[], stats=stats)
    service = SimpleNamespace(get_case_graph=AsyncMock(return_value=topology),
                              get_graph_stats=AsyncMock(return_value=stats))
    result = run(graph.get_case_graph("case", actor(), cases(), entities, service))
    standalone = run(graph.get_graph_stats("case", actor(), cases(), entities, service))
    assert result.stats == standalone
    assert secret not in result.model_dump_json()
    assert result.stats.top_connected_entities[-1]["name"] == "Public fixture"
    assert result.stats.top_connected_entities[0]["degree"] == 3
    assert topology.nodes[0].label == secret and stats.top_connected_entities[0]["name"] == secret
