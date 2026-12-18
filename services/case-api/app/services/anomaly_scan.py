"""Scoped structured-evidence reads and atomic alert/audit persistence."""

import json
import re
from collections import defaultdict
from uuid import uuid4

from sqlalchemy import text

from app.repositories.postgres import get_engine
from app.services.anomaly_rules import detect


def audit(conn, case_id, actor, action, record_id, payload):
    event = dict(
        event_id=str(uuid4()),
        case_id=case_id,
        actor=actor,
        action=action,
        record_id=record_id,
        resource_type="ALERT",
        payload=payload,
    )
    conn.execute(
        text("INSERT INTO audit_outbox(event_id,event) VALUES(CAST(:id AS uuid),CAST(:event AS jsonb))"),
        {"id": event["event_id"], "event": json.dumps(event)},
    )


def scan(case_ids, actor):
    params = {"cases": sorted(set(case_ids))}
    with get_engine().execution_options(isolation_level="REPEATABLE READ").begin() as conn:

        def read(query):
            return conn.execute(text(query), params).mappings()

        edges = defaultdict(list)
        nodes = defaultdict(set)
        for r in read("""SELECT id,case_id,source_entity_id,target_entity_id,
                    COALESCE(properties->>'cdr_id',properties->>'transaction_id') AS ref
                    FROM relationships WHERE case_id=ANY(:cases)"""):
            key = (r["case_id"], r["ref"])
            edges[key].append(r["id"])
            nodes[key].update([r["source_entity_id"], r["target_entity_id"]])

        def records(query):
            result = []
            for r in read(query):
                key = (r["case_id"], r["ref"])
                safe_ref = (
                    r["ref"] if re.fullmatch(r"(?:CDR|TXN)-[0-9A-F]{5,12}", r["ref"]) else next(iter(edges[key]), None)
                )
                if safe_ref is None:
                    # Preserve an opaque reference for legacy rows without a graph edge.
                    from hashlib import sha256

                    safe_ref = "record-" + sha256(r["ref"].encode()).hexdigest()
                result.append(dict(r, ref=safe_ref, edges=edges[key], nodes=sorted(nodes[key])))
            return result

        calls = records("""SELECT case_id,cdr_id AS ref,caller AS source,receiver AS target,
                          occurred_at AS time,tower,imei FROM cdr_records WHERE case_id=ANY(:cases)""")
        transfers = records("""SELECT case_id,transaction_id AS ref,sender AS source,receiver AS target,
                              occurred_at AS time,amount FROM transactions WHERE case_id=ANY(:cases)""")
        identifiers = [
            dict(r, nodes=[r["ref"]])
            for r in read("""
            SELECT case_id,id AS ref,entity_type AS kind,normalized_value AS value FROM entities
            WHERE case_id=ANY(:cases) AND entity_type IN ('PHONE_NUMBER','VEHICLE','BANK_ACCOUNT','UPI_ID')
              AND normalized_value <> '' ORDER BY id""")
        ]
        findings = detect(calls, transfers, identifiers)
        scan_id = str(uuid4())
        for case_id in params["cases"]:
            audit(
                conn,
                case_id,
                actor,
                "ANOMALY_SCAN",
                scan_id,
                {"finding_count": sum(case_id in f["case_ids"] for f in findings)},
            )
        for f in findings:
            inserted = conn.execute(
                text("""INSERT INTO anomaly_alerts(id,case_ids,finding)
                VALUES(:id,:cases,CAST(:finding AS jsonb)) ON CONFLICT DO NOTHING RETURNING id"""),
                {"id": f["id"], "cases": f["case_ids"], "finding": json.dumps(f)},
            ).scalar()
            if inserted:
                for case_id in f["case_ids"]:
                    audit(conn, case_id, actor, "ANOMALY_ALERT_CREATED", inserted, {"detector": f["detector"]})
    return {"findings": len(findings)}


def visible(case_ids):
    with get_engine().connect() as conn:
        rows = conn.execute(
            text("""SELECT finding,status,created_at FROM anomaly_alerts
                                 WHERE case_ids <@ CAST(:cases AS text[])"""),
            {"cases": sorted(case_ids)},
        ).mappings()
        return [dict(r["finding"], status=r["status"], created_at=r["created_at"]) for r in rows]


def acknowledge(alert, actor):
    with get_engine().begin() as conn:
        changed = conn.execute(
            text("""UPDATE anomaly_alerts SET status='ACKNOWLEDGED'
            WHERE id=:id AND status='NEW' RETURNING id"""),
            {"id": alert.id},
        ).scalar()
        for case_id in alert.case_ids:
            audit(conn, case_id, actor, "ALERT_ACK_REQUESTED", alert.id, {})
            if changed:
                audit(conn, case_id, actor, "ALERT_ACKNOWLEDGED", alert.id, {})
    return alert.model_copy(update={"status": "ACKNOWLEDGED"})
