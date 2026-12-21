import asyncio
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient

from app.api.deps import get_case_repository, get_current_user
from app.api.v1.endpoints import dashboard
from app.main import app
from app.repositories.case_repo import InMemoryCaseRepository
from app.schemas.case import CaseCreate
from tests.test_alerts_dashboard import user


@pytest.mark.parametrize(
    ("role", "owner", "tags", "expected"),
    [
        ("ANALYST", "officer", ["synthetic"], 403),
        ("INVESTIGATOR", "another", ["synthetic"], 403),
        ("INVESTIGATOR", "officer", [], 422),
        ("INVESTIGATOR", "officer", ["synthetic"], 200),
    ],
)
def test_scan_http_access(monkeypatch, role, owner, tags, expected):
    cases = InMemoryCaseRepository()
    case = asyncio.run(
        cases.create(CaseCreate(title="Synthetic case", description="Synthetic narrative", tags=tags), owner)
    )
    monkeypatch.setitem(app.dependency_overrides, get_current_user, lambda: user(role))
    monkeypatch.setitem(app.dependency_overrides, get_case_repository, lambda: cases)
    monkeypatch.setattr(dashboard.settings, "DATA_BACKEND", "postgres")
    worker = Mock(return_value={"findings": 3})
    monkeypatch.setattr(dashboard, "scan", worker)
    result = TestClient(app).post("/api/v1/dashboard/anomaly-scans", json={"case_ids": [case.id]})
    assert result.status_code == expected
    if expected == 200:
        worker.assert_called_once_with([case.id], "officer")
    else:
        worker.assert_not_called()
