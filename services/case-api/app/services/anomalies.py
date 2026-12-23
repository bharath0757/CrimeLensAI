"""Case-scoped anomaly detection alerts with victim masking and persistent acknowledgement."""

from __future__ import annotations

import asyncio
import json
import uuid
from collections import defaultdict
from datetime import UTC, datetime, timedelta
from urllib.parse import quote
from uuid import NAMESPACE_URL, uuid4, uuid5

import httpx
from fastapi import HTTPException
from sqlalchemy import text

from app.core.config import settings
from app.core.entity_identity import normalized_entity_value
from app.integrations.graph_integration import GRAPH_ENTITY_TYPES
from app.integrations.ledger_integration import ledger_service
from app.repositories.postgres import get_engine
from app.repositories.registry import (
    case_repository,
    entity_repository,
    relationship_repository,
)
from app.schemas.graph import AnomalyAlert, AnomalyEvidenceRef
from app.schemas.user import UserResponse, UserRole
from app.services.privacy import is_victim_pii, masked_entity


async def audit_anomaly_action(anomaly: AnomalyAlert, user: UserResponse, action: str) -> None:
    operation_id = (
        str(uuid5(NAMESPACE_URL, f"crimelens:{action}:{anomaly.id}:{user.id}"))
        if action == "ANOMALY_ACKNOWLEDGED"
        else str(uuid4())
    )
    events = [
        {
            "event_id": str(uuid5(NAMESPACE_URL, f"{operation_id}:{case_id}")),
            "record_id": anomaly.id,
            "case_id": case_id,
            "actor": user.id,
            "action": action,
            "resource_type": "ALERT",
            "payload": {"detector": anomaly.detector, "case_ids": sorted(anomaly.case_ids)},
        }
        for case_id in sorted(anomaly.case_ids) or ["GLOBAL"]
    ]
    if settings.DATA_BACKEND == "postgres":
        def enqueue() -> None:
            with get_engine().begin() as connection:
                for event in events:
                    connection.execute(
                        text(
                            "INSERT INTO audit_outbox(event_id,event) "
                            "VALUES (CAST(:id AS uuid),CAST(:event AS jsonb)) "
                            "ON CONFLICT(event_id) DO NOTHING"
                        ),
                        {"id": event["event_id"], "event": json.dumps(event)},
                    )
        await asyncio.to_thread(enqueue)
    else:
        for event in events:
            await ledger_service.append(event)


def _parse_ts(value: object) -> datetime | None:
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=UTC)
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        dt = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
        return dt if dt.tzinfo else dt.replace(tzinfo=UTC)
    except ValueError:
        return None


class AnomalyService:
    def __init__(
        self,
        cases=case_repository,
        entities=entity_repository,
        relationships=relationship_repository,
        transport=None,
        audit=audit_anomaly_action,
    ) -> None:
        self.cases = cases
        self.entities = entities
        self.relationships = relationships
        self.transport = transport
        self.audit = audit
        self._acknowledged: set[str] = set()

    async def _request(self, method: str, path: str, params: dict | None = None) -> dict | None:
        try:
            async with httpx.AsyncClient(timeout=10, transport=self.transport) as client:
                response = await client.request(
                    method,
                    f"{settings.GRAPH_SERVICE_URL.rstrip('/')}/api/v1{path}",
                    params=params,
                    headers={"X-Service-Token": settings.SERVICE_AUTH_TOKEN},
                )
                if response.status_code == 404:
                    return None
                response.raise_for_status()
                return response.json()
        except (httpx.HTTPError, ValueError):
            return None

    async def _accessible_cases(self, user: UserResponse) -> set[str]:
        elevated = user.role == UserRole.ADMIN
        case_ids: set[str] = set()
        skip = 0
        while True:
            page, total = await self.cases.list_cases(
                skip=skip, limit=500, owner_id=None if elevated else user.id,
            )
            case_ids.update(case.id for case in page)
            skip += len(page)
            if not page or skip >= total:
                break
        return case_ids

    @staticmethod
    def _graph_entity_id(entity) -> str:
        kind = GRAPH_ENTITY_TYPES.get(entity.entity_type.value, entity.entity_type.value)
        canonical = normalized_entity_value(kind, entity.name)
        return str(uuid5(NAMESPACE_URL, f"crimelens:entity:{kind}:{canonical}"))

    async def _map_and_mask(
        self, raw_items: list[dict], case_ids: set[str], scope_case_id: str | None = None,
    ) -> list[AnomalyAlert]:
        graph_to_local: dict[str, list] = defaultdict(list)
        local_by_id: dict[str, object] = {}
        target_cases = [scope_case_id] if scope_case_id else sorted(case_ids)[:50]
        for cid in target_cases:
            ents, _ = await self.entities.list_by_case(cid, limit=500)
            for ent in ents:
                local_by_id[ent.id] = ent
                graph_to_local[self._graph_entity_id(ent)].append(ent)

        visible: list[AnomalyAlert] = []
        for raw in raw_items:
            alert = AnomalyAlert.model_validate(raw)
            if alert.case_ids and not set(alert.case_ids).issubset(case_ids):
                continue
            if scope_case_id and scope_case_id not in alert.case_ids:
                continue

            mapped_ids: list[str] = []
            labels: list[str] = []
            title = alert.title
            reason = alert.reason

            for gid in alert.entity_ids:
                matched = graph_to_local.get(gid) or ([local_by_id[gid]] if gid in local_by_id else [])
                if scope_case_id:
                    matched = [m for m in matched if m.case_id == scope_case_id] or matched
                for ent in matched[:1]:
                    mapped_ids.append(ent.id)
                    safe = masked_entity(ent)
                    labels.append(safe.name)
                    if is_victim_pii(ent):
                        title = title.replace(ent.name, "[VICTIM DATA MASKED]")
                        reason = reason.replace(ent.name, "[VICTIM DATA MASKED]")

            final_ids = mapped_ids or alert.entity_ids
            visible.append(alert.model_copy(update={
                "entity_ids": final_ids,
                "entity_labels": labels,
                "title": title,
                "reason": reason,
                "status": "ACKNOWLEDGED" if alert.id in self._acknowledged else alert.status,
            }))
        return visible

    async def _local_fallback(self, case_ids: set[str], scope_case_id: str | None = None) -> list[dict]:
        """Compute explainable anomalies from local repositories when graph-service is offline."""
        target_cases = [scope_case_id] if scope_case_id else sorted(case_ids)[:40]
        all_entities = []
        all_rels = []
        for cid in target_cases:
            ents, _ = await self.entities.list_by_case(cid, limit=500)
            rels, _ = await self.relationships.list_by_case(cid, limit=500)
            all_entities.extend(ents)
            all_rels.extend(rels)

        ent_by_id = {e.id: e for e in all_entities}
        findings: list[dict] = []

        # Cross-case shared identifiers
        strong_types = {"PHONE", "PHONE_NUMBER", "VEHICLE", "BANK_ACCOUNT", "UPI_ID", "PAN", "AADHAAR"}
        by_key: dict[tuple[str, str], list] = defaultdict(list)
        for e in all_entities:
            if e.entity_type.value in strong_types:
                norm = normalized_entity_value(e.entity_type.value, e.name)
                by_key[(e.entity_type.value, norm)].append(e)
        for (etype, norm), ents in sorted(by_key.items()):
            cids = sorted({e.case_id for e in ents})
            if len(cids) >= 2:
                if scope_case_id and scope_case_id not in cids:
                    continue
                joined_cids = ",".join(cids)
                aid = f"anom-{uuid.uuid5(NAMESPACE_URL, f'CROSS_CASE_SHARED_IDENTIFIER:{joined_cids}:{etype}:{norm}')}"
                rep = ents[0]
                findings.append({
                    "id": aid,
                    "detector": "CROSS_CASE_SHARED_IDENTIFIER",
                    "category": "CROSS_ENTITY",
                    "severity": "CRITICAL" if len(cids) >= 3 else "HIGH",
                    "confidence": round(min(0.98, 0.70 + 0.08 * len(cids)), 4),
                    "ml_outlier_score": None,
                    "title": f"Shared {etype} Across {len(cids)} Cases",
                    "reason": f"{etype} {rep.name} appears across {len(cids)} accessible cases: {', '.join(cids[:4])}.",
                    "case_ids": cids,
                    "entity_ids": [e.id for e in ents if not scope_case_id or e.case_id == scope_case_id],
                    "edge_ids": [],
                    "evidence_refs": [
                        AnomalyEvidenceRef(record_id=e.id, source_type="ENTITY", detail=f"Case {e.case_id}").model_dump()
                        for e in ents[:10]
                    ],
                    "disposition": "INVESTIGATIVE_LEAD_NOT_FACT",
                    "status": "ACKNOWLEDGED" if aid in self._acknowledged else "NEW",
                    "created_at": datetime.now(UTC).isoformat(),
                })

        # CDR & Transaction relationship rules
        cdr_by_caller: dict[str, list] = defaultdict(list)
        txn_by_sender: dict[str, list] = defaultdict(list)
        for r in all_rels:
            props = r.properties or {}
            if r.relationship_type.value in {"CALLED", "COMMUNICATED_WITH"}:
                cdr_by_caller[r.source_entity_id].append((r, _parse_ts(props.get("timestamp"))))
            elif r.relationship_type.value in {"TRANSFERRED_TO", "TRANSFERRED_FUNDS"}:
                txn_by_sender[r.source_entity_id].append((r, _parse_ts(props.get("timestamp")), float(props.get("amount") or 0)))

        for caller, items in cdr_by_caller.items():
            timed = sorted((x for x in items if x[1] is not None), key=lambda x: x[1])
            if len(timed) >= 5:
                left = 0
                best = []
                for right in range(len(timed)):
                    while timed[right][1] - timed[left][1] > timedelta(minutes=60):
                        left += 1
                    if right - left + 1 > len(best):
                        best = timed[left : right + 1]
                if len(best) >= 5:
                    cids = sorted({r.case_id for r, _ in best})
                    joined_cids = ",".join(cids)
                    aid = f"anom-{uuid.uuid5(NAMESPACE_URL, f'CDR_CALL_BURST:{joined_cids}:{caller}')}"
                    label = ent_by_id[caller].name if caller in ent_by_id else caller
                    findings.append({
                        "id": aid,
                        "detector": "CDR_CALL_BURST",
                        "category": "CDR",
                        "severity": "HIGH",
                        "confidence": 0.85,
                        "ml_outlier_score": None,
                        "title": f"Call Burst Detected: {label}",
                        "reason": f"Phone {label} placed {len(best)} calls within 60 minutes.",
                        "case_ids": cids,
                        "entity_ids": [caller],
                        "edge_ids": [r.id for r, _ in best],
                        "evidence_refs": [],
                        "disposition": "INVESTIGATIVE_LEAD_NOT_FACT",
                        "status": "ACKNOWLEDGED" if aid in self._acknowledged else "NEW",
                        "created_at": datetime.now(UTC).isoformat(),
                    })

        for sender, items in txn_by_sender.items():
            sub_50k = sorted((x for x in items if x[1] is not None and 10_000 <= x[2] < 50_000), key=lambda x: x[1])
            if len(sub_50k) >= 3 and sum(x[2] for x in sub_50k) >= 50_000:
                cids = sorted({r.case_id for r, _, _ in sub_50k})
                joined_cids = ",".join(cids)
                aid = f"anom-{uuid.uuid5(NAMESPACE_URL, f'TXN_STRUCTURING:{joined_cids}:{sender}')}"
                label = ent_by_id[sender].name if sender in ent_by_id else sender
                findings.append({
                    "id": aid,
                    "detector": "TXN_STRUCTURING",
                    "category": "TRANSACTION",
                    "severity": "HIGH",
                    "confidence": 0.82,
                    "ml_outlier_score": None,
                    "title": f"Sub-Threshold Structuring: {label}",
                    "reason": f"Account {label} made {len(sub_50k)} sub-threshold transfers totaling INR {sum(x[2] for x in sub_50k):,.2f}.",
                    "case_ids": cids,
                    "entity_ids": [sender],
                    "edge_ids": [r.id for r, _, _ in sub_50k],
                    "evidence_refs": [],
                    "disposition": "INVESTIGATIVE_LEAD_NOT_FACT",
                    "status": "ACKNOWLEDGED" if aid in self._acknowledged else "NEW",
                    "created_at": datetime.now(UTC).isoformat(),
                })

        return findings

    async def list_for_user(
        self, user: UserResponse, case_id: str | None = None, limit: int = 50,
    ) -> list[AnomalyAlert]:
        case_ids = await self._accessible_cases(user)
        if not case_ids:
            return []
        if case_id and case_id not in case_ids:
            return []

        remote = await self._request(
            "GET",
            f"/anomalies/{quote(case_id, safe='')}" if case_id else "/anomalies",
        )
        if remote is not None and isinstance(remote.get("anomalies"), list):
            items = await self._map_and_mask(remote["anomalies"], case_ids, scope_case_id=case_id)
        else:
            fallback = await self._local_fallback(case_ids, scope_case_id=case_id)
            items = await self._map_and_mask(fallback, case_ids, scope_case_id=case_id)

        sev_rank = {"CRITICAL": 0, "HIGH": 1, "MEDIUM": 2, "LOW": 3}
        items.sort(key=lambda a: (
            a.status != "NEW",
            -(a.review_priority if a.review_priority is not None else a.confidence),
            sev_rank.get(a.severity, 4),
            a.id,
        ))
        return items[:limit]

    async def acknowledge(self, anomaly_id: str, user: UserResponse) -> AnomalyAlert:
        if user.role == UserRole.ANALYST:
            raise HTTPException(403, "Analysts have read-only anomaly access")
        visible = await self.list_for_user(user, limit=200)
        target = next((item for item in visible if item.id == anomaly_id), None)
        if not target:
            raise HTTPException(404, "Anomaly alert not found")
        await self.audit(target, user, "ANOMALY_ACK_REQUESTED")
        remote = await self._request("POST", f"/anomalies/{quote(anomaly_id, safe='')}/acknowledge")
        self._acknowledged.add(anomaly_id)
        if remote and isinstance(remote.get("anomaly"), dict):
            ack = target.model_copy(update={"status": remote["anomaly"].get("status", "ACKNOWLEDGED")})
        else:
            ack = target.model_copy(update={"status": "ACKNOWLEDGED"})
        await self.audit(ack, user, "ANOMALY_ACKNOWLEDGED")
        return ack


anomaly_service = AnomalyService()


def get_anomaly_service() -> AnomalyService:
    return anomaly_service
