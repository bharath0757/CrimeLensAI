"""Authenticated dashboard views of the same case-scoped aggregate snapshot."""

import asyncio
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query

from app.api.deps import get_case_repository, get_current_user
from app.core.access import require_case_access
from app.core.config import settings
from app.repositories.case_repo import CaseRepositoryInterface
from app.schemas.dashboard import (
    AnomalyScanRequest,
    ConnectionAlert,
    ConnectionAlertPage,
    DashboardMetrics,
    DashboardOverview,
    DashboardStatisticsResponse,
    DashboardSummaryResponse,
)
from app.schemas.graph import AnomalyAlert, DashboardAnomaliesResponse
from app.schemas.user import UserResponse
from app.services.alerts import AlertService, get_alert_service
from app.services.anomalies import AnomalyService, get_anomaly_service
from app.services.anomaly_scan import scan
from app.services.dashboard import DashboardService, get_dashboard_service

router = APIRouter()
User = Annotated[UserResponse, Depends(get_current_user)]
Service = Annotated[DashboardService, Depends(get_dashboard_service)]
Alerts = Annotated[AlertService, Depends(get_alert_service)]
Anomalies = Annotated[AnomalyService, Depends(get_anomaly_service)]


async def snapshot(user: User, service: Service) -> DashboardOverview:
    return await service.overview(user)


Snapshot = Annotated[DashboardOverview, Depends(snapshot)]


@router.get("/overview", response_model=DashboardOverview)
async def overview(data: Snapshot):
    return data


@router.get("/stats", response_model=DashboardMetrics)
async def stats(data: Snapshot):
    return data.metrics


@router.get("/summary", response_model=DashboardSummaryResponse)
async def summary(data: Snapshot):
    return data.summary


@router.get("/statistics", response_model=DashboardStatisticsResponse)
async def statistics(data: Snapshot):
    return data.statistics


@router.post("/anomaly-scans")
async def scan_anomalies(payload: AnomalyScanRequest, user: User,
                         cases: Annotated[CaseRepositoryInterface, Depends(get_case_repository)]):
    for case_id in sorted(set(payload.case_ids)):
        case = await require_case_access(case_id, user, cases, write=True)
        if "synthetic" not in case.tags:
            raise HTTPException(422, "Select cases tagged synthetic.")
    if settings.DATA_BACKEND != "postgres":
        raise HTTPException(503, "Anomaly scans require the seeded PostgreSQL evidence store.")
    return await asyncio.to_thread(scan, payload.case_ids, user.id)


@router.get("/alerts", response_model=ConnectionAlertPage)
async def alerts(user: User, service: Alerts, offset: int = Query(0, ge=0), limit: int = Query(20, ge=1, le=100)):
    return await service.list(user, offset, limit)


@router.get("/alerts/{alert_id}/graph-focus", response_model=ConnectionAlert)
async def anomaly_focus(alert_id: str, user: User, service: Alerts):
    return await service.graph_focus(alert_id, user)


@router.post("/alerts/{alert_id}/acknowledge", response_model=ConnectionAlert)
async def acknowledge(alert_id: str, user: User, service: Alerts):
    return await service.acknowledge(alert_id, user)


@router.get("/anomalies", response_model=DashboardAnomaliesResponse)
async def dashboard_anomalies(
    user: User,
    service: Anomalies,
    offset: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
):
    items = await service.list_for_user(user, limit=200)
    return DashboardAnomaliesResponse(
        total=len(items),
        unread=sum(1 for item in items if item.status == "NEW"),
        items=items[offset : offset + limit],
    )


@router.post("/anomalies/{anomaly_id}/acknowledge", response_model=AnomalyAlert)
async def acknowledge_dashboard_anomaly(anomaly_id: str, user: User, service: Anomalies):
    return await service.acknowledge(anomaly_id, user)
