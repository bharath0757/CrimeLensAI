"""Atomically persist validated multi-source structured evidence and its graph delivery job."""

import asyncio
import hashlib
import json
from datetime import UTC, datetime
from decimal import Decimal
from uuid import NAMESPACE_URL, uuid5

import httpx
from fastapi import HTTPException
from sqlalchemy import text

from app.core.config import settings
from app.core.entity_identity import normalized_entity_value
from app.integrations.ledger_integration import ledger_service
from app.repositories.postgres import get_engine
from app.repositories.registry import (
    case_repository,
    entity_repository,
    relationship_repository,
)
from app.schemas.entity import EntityCreate, EntityType
from app.schemas.ingestion import IngestionReceipt
from app.schemas.relationship import RelationshipCreate, RelationshipType

MULTISOURCE_KINDS = {"criminal_history", "surveillance", "social_media", "intelligence"}
GRAPH_KIND_MAP = {"PHONE_NUMBER": "PHONE", "ORGANIZATION": "ORG"}


def stable_id(*parts):
    return str(uuid5(NAMESPACE_URL, json.dumps(parts, ensure_ascii=False)))


def receipt(row):
    return IngestionReceipt(**dict(row), graph_total=len(row["graph_operations"]))


async def validate_evidence(kind, case, *, source_text=None, records=None):
    if not settings.SERVICE_AUTH_TOKEN:
        raise HTTPException(503, "Ingestion credentials are not configured")
    payload = {"kind": kind, "case_id": case.id, "case_number": case.case_number}
    payload.update({"csv_text": source_text} if source_text is not None else {"records": records})
    try:
        async with httpx.AsyncClient(timeout=60) as client:
            response = await client.post(
                f"{settings.INGESTION_SERVICE_URL.rstrip('/')}/api/v1/validate",
                json=payload,
                headers={"X-Service-Token": settings.SERVICE_AUTH_TOKEN},
            )
            if response.status_code in {413, 422}:
                raise HTTPException(response.status_code, response.json().get("detail", "Invalid structured evidence"))
            response.raise_for_status()
            result = response.json()
            if result.get("kind") != kind or not isinstance(result.get("records"), list) or not result["records"]:
                raise ValueError("Invalid validation service response")
            return result
    except (httpx.HTTPError, ValueError) as exc:
        raise HTTPException(503, "Structured evidence validation is unavailable") from exc


def _record_entities(kind: str, record: dict) -> list[tuple[str, str, str]]:
    if kind == "cdr":
        return [
            (record["source_type"], record["source"], "caller"),
            (record["target_type"], record["target"], "receiver"),
            ("LOCATION", record["tower"], "tower"),
        ]
    if kind == "transactions":
        return [
            (record["source_type"], record["source"], "sender"),
            (record["target_type"], record["target"], "receiver"),
            ("UPI_ID", record["upi"], "upi"),
        ]
    fields = [
        (record["source_type"], record["source"], "source"),
        (record["target_type"], record["target"], "target"),
    ]
    for aux in record.get("auxiliary_entities", []):
        fields.append((aux["entity_type"], aux["value"], aux.get("column", "aux")))
    return fields


class StructuredIngestion:
    def __init__(self, engine_factory=get_engine):
        self.engine_factory = engine_factory
        self._memory_batches: dict[tuple[str, str], dict] = {}
        self._memory_sources: dict[tuple[str, str], str] = {}
        self._memory_records: dict[tuple[str, str, str], dict] = {}

    async def get(self, case_id, batch_id):
        if settings.DATA_BACKEND != "postgres":
            row = self._memory_batches.get((case_id, batch_id))
            if row is None:
                raise HTTPException(404, "Ingestion batch not found")
            return receipt(row)

        def query():
            with self.engine_factory().connect() as connection:
                row = connection.execute(
                    text("SELECT * FROM ingestion_batches WHERE id=:id AND case_id=:case"),
                    {"id": batch_id, "case": case_id},
                ).mappings().first()
                if row is None:
                    raise HTTPException(404, "Ingestion batch not found")
                return receipt(row)
        return await asyncio.to_thread(query)

    async def get_source(self, case_id: str, batch_id: str) -> tuple[str, str]:
        if settings.DATA_BACKEND != "postgres":
            batch = self._memory_batches.get((case_id, batch_id))
            if batch is None:
                raise HTTPException(404, "Ingestion source not found")
            return self._memory_sources[(case_id, batch_id)], batch["source_sha256"]

        def load():
            with self.engine_factory().connect() as connection:
                row = connection.execute(
                    text("SELECT source_text,source_sha256 FROM ingestion_batches WHERE id=:id AND case_id=:case"),
                    {"id": batch_id, "case": case_id},
                ).mappings().first()
                if row is None:
                    raise HTTPException(404, "Ingestion source not found")
                return row["source_text"], row["source_sha256"]
        return await asyncio.to_thread(load)

    async def ingest(self, case_id, actor, kind, validated, source_text, filename):
        if settings.DATA_BACKEND != "postgres":
            return await self._ingest_memory(case_id, actor, kind, validated, source_text, filename)
        return await asyncio.to_thread(self._persist, case_id, actor, kind, validated, source_text, filename)

    async def _ingest_memory(self, case_id, actor, kind, validated, source_text, filename):
        digest = hashlib.sha256(source_text.encode("utf-8")).hexdigest()
        batch_id = stable_id("ingestion", case_id, kind, digest)
        if (case_id, batch_id) in self._memory_batches:
            return receipt(self._memory_batches[(case_id, batch_id)])

        rows = validated["records"]
        document_id = "doc-" + stable_id("ingestion-source", batch_id)
        inserted = 0
        ent_map: dict[tuple[str, str], object] = {}

        for record in rows:
            rec_key = (case_id, kind, record["record_id"])
            snapshot = {k: v for k, v in record.items() if k != "row_number"}
            if rec_key in self._memory_records:
                if self._memory_records[rec_key] != snapshot:
                    raise HTTPException(409, f"Evidence ID {record['record_id']} already has different contents; no rows imported")
            else:
                self._memory_records[rec_key] = snapshot
                inserted += 1

            for etype, value, column in _record_entities(kind, record):
                norm = normalized_entity_value(etype, value)
                if (etype, norm) not in ent_map:
                    created = await entity_repository.create(
                        case_id,
                        EntityCreate(
                            name=value,
                            entity_type=EntityType(etype),
                            description=f"Extracted from {kind} ({filename})",
                            properties={"occurrences": [{"document_id": document_id, "row_number": record["row_number"], "column": column, "source_sha256": digest}]},
                            confidence_score=1.0,
                            source_document_id=document_id,
                        ),
                    )
                    ent_map[(etype, norm)] = created

            src = ent_map[(record["source_type"], normalized_entity_value(record["source_type"], record["source"]))]
            tgt = ent_map[(record["target_type"], normalized_entity_value(record["target_type"], record["target"]))]
            rel_type = (
                "CALLED" if kind == "cdr"
                else "TRANSFERRED_TO" if kind == "transactions"
                else record.get("relationship_type") or "ASSOCIATED_WITH"
            )
            await relationship_repository.create(
                case_id,
                RelationshipCreate(
                    source_entity_id=src.id,
                    target_entity_id=tgt.id,
                    relationship_type=RelationshipType(rel_type),
                    description=record.get("description") or f"Observed in {kind} row {record['row_number']}",
                    properties={"record_id": record["record_id"], "timestamp": record["timestamp"], "kind": kind, "source_sha256": digest},
                    confidence_score=1.0,
                    source_document_id=document_id,
                ),
            )
            await self._link_auxiliary_memory(case_id, kind, record, ent_map, document_id, digest)

        await ledger_service.append({
            "event_id": stable_id("ledger-ingestion", batch_id),
            "record_id": batch_id,
            "case_id": case_id,
            "actor": actor,
            "action": "INGESTION_BATCH_INSERT",
            "resource_type": "INGESTION_BATCH",
            "payload": {"kind": kind, "filename": filename, "record_count": len(rows), "inserted_records": inserted, "source_sha256": digest},
            "timestamp": datetime.now(UTC).isoformat(),
        })
        now = datetime.now(UTC)
        row = {
            "id": batch_id,
            "case_id": case_id,
            "document_id": document_id,
            "kind": kind,
            "source_sha256": digest,
            "record_count": len(rows),
            "inserted_records": inserted,
            "duplicate_records": validated["input_rows"] - inserted,
            "status": "COMPLETED",
            "graph_cursor": len(rows),
            "graph_operations": [{}] * len(rows),
            "created_at": now,
            "completed_at": now,
            "last_error": None,
        }
        self._memory_batches[(case_id, batch_id)] = row
        self._memory_sources[(case_id, batch_id)] = source_text
        await case_repository.update_counts(case_id, doc_delta=1)
        return receipt(row)

    async def _link_auxiliary_memory(self, case_id, kind, record, ent_map, document_id, digest):
        if kind not in MULTISOURCE_KINDS:
            return
        aux_list = record.get("auxiliary_entities", [])
        src_ent = ent_map[(record["source_type"], normalized_entity_value(record["source_type"], record["source"]))]
        tgt_ent = ent_map[(record["target_type"], normalized_entity_value(record["target_type"], record["target"]))]
        for aux in aux_list:
            a_ent = ent_map[(aux["entity_type"], normalized_entity_value(aux["entity_type"], aux["value"]))]
            if kind == "social_media" and aux["entity_type"] == "PERSON":
                s_id, t_id, rtype = a_ent.id, src_ent.id, "OPERATES_HANDLE"
            elif aux["entity_type"] == "PHONE_NUMBER":
                s_id, t_id, rtype = src_ent.id, a_ent.id, "USED_PHONE"
            elif aux["entity_type"] == "VEHICLE":
                s_id, t_id, rtype = src_ent.id, a_ent.id, "OWNS"
            elif aux["entity_type"] == "ORGANIZATION":
                s_id, t_id, rtype = tgt_ent.id, a_ent.id, "REPORTED_BY"
            elif aux["entity_type"] == "LOCATION":
                s_id, t_id, rtype = (tgt_ent.id if kind == "criminal_history" else src_ent.id), a_ent.id, "LOCATED_AT"
            else:
                s_id, t_id, rtype = src_ent.id, a_ent.id, "ASSOCIATED_WITH"
            await relationship_repository.create(
                case_id,
                RelationshipCreate(
                    source_entity_id=s_id,
                    target_entity_id=t_id,
                    relationship_type=RelationshipType(rtype),
                    description=f"Resolved from {kind} record {record['record_id']}",
                    properties={"record_id": record["record_id"], "timestamp": record["timestamp"], "source_sha256": digest},
                    confidence_score=0.95,
                    source_document_id=document_id,
                ),
            )

    def _persist(self, case_id, actor, kind, validated, source_text, filename):
        digest = hashlib.sha256(source_text.encode("utf-8")).hexdigest()
        batch_id = stable_id("ingestion", case_id, kind, digest)
        document_id = "doc-" + stable_id("ingestion-source", batch_id)
        operations, entity_ops, inserted = [], {}, 0
        rows = validated["records"]
        with self.engine_factory().begin() as connection:
            connection.execute(text("SELECT pg_advisory_xact_lock(hashtextextended(:case,0))"), {"case": case_id})
            existing = connection.execute(text("SELECT * FROM ingestion_batches WHERE id=:id"), {"id": batch_id}).mappings().first()
            if existing:
                return receipt(existing)
            connection.execute(
                text("INSERT INTO documents(id,case_id,filename,original_filename,file_type,file_size_bytes,processing_status,uploaded_by) VALUES (:id,:case,:filename,:filename,:file_type,:size,'PROCESSING',:actor)"),
                {"id": document_id, "case": case_id, "filename": filename, "file_type": "json" if filename.endswith(".json") else "csv", "size": len(source_text.encode()), "actor": actor},
            )

            def occurrence(value, row_number, column):
                return {"document_id": document_id, "source_field": f"{document_id}:row:{row_number}:{column}", "row_number": row_number, "column": column, "value": value, "start_offset": None, "end_offset": None, "source_sha256": digest}

            grouped = {}
            for record in rows:
                for entity_type, value, column in _record_entities(kind, record):
                    canonical = normalized_entity_value(entity_type, value)
                    group = grouped.setdefault((entity_type, canonical), {"value": value, "occurrences": []})
                    group["occurrences"].append(occurrence(value, record["row_number"], column))

            entity_ids = {}
            for (entity_type, canonical), group in grouped.items():
                entity_ids[(entity_type, canonical)] = connection.execute(
                    text("""INSERT INTO entities(id,case_id,name,normalized_value,entity_type,properties,source_document_id)
                    VALUES (:id,:case,:value,:canonical,:kind,CAST(:properties AS jsonb),:document)
                    ON CONFLICT(case_id,entity_type,normalized_value) DO UPDATE SET
                    properties=entities.properties || jsonb_build_object('occurrences',coalesce(entities.properties->'occurrences','[]'::jsonb) || (EXCLUDED.properties->'occurrences')),updated_at=NOW()
                    RETURNING id"""),
                    {
                        "id": "ent-" + stable_id("case-entity", case_id, entity_type, canonical),
                        "case": case_id,
                        "value": group["value"],
                        "canonical": canonical,
                        "kind": entity_type,
                        "properties": json.dumps({"occurrences": group["occurrences"]}),
                        "document": document_id,
                    },
                ).scalar_one()

            def entity(kind_name, value, row_number, column):
                canonical = normalized_entity_value(kind_name, value)
                graph_kind = GRAPH_KIND_MAP.get(kind_name, kind_name)
                graph_id = str(uuid5(NAMESPACE_URL, f"crimelens:entity:{graph_kind}:{canonical}"))
                key = (graph_id, row_number, column)
                entity_ops[key] = {
                    "kind": "entity",
                    "payload": {
                        "case_id": case_id,
                        "entity_id": graph_id,
                        "entity_type": graph_kind,
                        "value": value,
                        "normalized_value": canonical,
                        "confidence": 1.0,
                        "source_field": occurrence(value, row_number, column)["source_field"],
                    },
                }
                return entity_ids[(kind_name, canonical)], graph_id

            def relationship(source, target, relation, record, explanation):
                identifier = "rel-" + stable_id(case_id, kind, record["record_id"], relation, source[0], target[0])
                evidence_key = "cdr_id" if kind == "cdr" else "transaction_id" if kind == "transactions" else "record_id"
                properties = {evidence_key: record["record_id"], "timestamp": record["timestamp"], "row_number": record["row_number"], "source_sha256": digest, "source_kind": kind}
                properties.update({key: record[key] for key in ("amount", "duration", "tower", "imei", "upi", "transaction_type", "description") if record.get(key) is not None})
                properties["occurrences"] = [{
                    "document_id": document_id,
                    "row_number": record["row_number"],
                    "source_sha256": digest,
                    "metadata": {key: record[key] for key in ("transaction_type", "description") if record.get(key) is not None},
                }]
                connection.execute(
                    text("""INSERT INTO relationships(id,case_id,source_entity_id,target_entity_id,relationship_type,description,properties,source_document_id)
                    VALUES (:id,:case,:source,:target,:type,:description,CAST(:properties AS jsonb),:document)
                    ON CONFLICT(id) DO UPDATE SET properties=relationships.properties || jsonb_build_object(
                    'occurrences',coalesce(relationships.properties->'occurrences','[]'::jsonb) || (EXCLUDED.properties->'occurrences')),updated_at=NOW()"""),
                    {"id": identifier, "case": case_id, "source": source[0], "target": target[0], "type": relation, "description": explanation, "properties": json.dumps(properties), "document": document_id},
                )
                evidence = {key: record[key] for key in ("timestamp", "amount", "duration", "tower", "imei", "upi") if record.get(key) is not None}
                if kind == "transactions":
                    evidence["currency"] = "INR"
                evidence["sources"] = [{"document_id": document_id, "row_number": record["row_number"], "source_sha256": digest}]
                operations.append({
                    "kind": "relationship",
                    "payload": {
                        "source_entity_id": source[1],
                        "target_entity_id": target[1],
                        "relationship_type": relation,
                        "source_case_id": case_id,
                        "confidence": 1.0,
                        "why_linked": explanation,
                        "evidence_record_id": record["record_id"],
                        "evidence": evidence,
                    },
                })

            for record in rows:
                if kind == "cdr":
                    table, key = "cdr_records", "cdr_id"
                    values = {"cdr_id": record["record_id"], "case_id": case_id, "caller": record["source"], "receiver": record["target"], "occurred_at": datetime.fromisoformat(record["timestamp"].replace("Z", "+00:00")), "duration_seconds": record["duration"], "tower": record["tower"], "imei": record["imei"]}
                elif kind == "transactions":
                    table, key = "transactions", "transaction_id"
                    values = {"transaction_id": record["record_id"], "case_id": case_id, "sender": record["source"], "receiver": record["target"], "amount": Decimal(record["amount"]), "upi_id": record["upi"], "occurred_at": datetime.fromisoformat(record["timestamp"].replace("Z", "+00:00"))}
                else:
                    table, key = "multisource_records", "record_id"
                    values = {
                        "record_id": record["record_id"],
                        "case_id": case_id,
                        "kind": kind,
                        "source": record["source"],
                        "target": record["target"],
                        "occurred_at": datetime.fromisoformat(record["timestamp"].replace("Z", "+00:00")),
                        "payload": json.dumps({
                            "relationship_type": record.get("relationship_type"),
                            "description": record.get("description"),
                            "auxiliary_entities": record.get("auxiliary_entities", []),
                            "metadata": record.get("metadata", {}),
                        }, sort_keys=True),
                    }
                if kind in {"cdr", "transactions"}:
                    prior = connection.execute(text(f"SELECT * FROM {table} WHERE case_id=:case_id AND {key}=:{key}"), values).mappings().first()
                    if prior:
                        prior = dict(prior)
                        if kind == "cdr":
                            for column in ("caller", "receiver"):
                                prior[column] = normalized_entity_value("PHONE_NUMBER", prior[column])
                        if any(prior[column] != value for column, value in values.items()):
                            raise HTTPException(409, f"Evidence ID {record['record_id']} already has different contents; no rows imported")
                    else:
                        connection.execute(text(f"INSERT INTO {table} ({','.join(values)}) VALUES ({','.join(':'+column for column in values)})"), values)
                        inserted += 1
                else:
                    prior = connection.execute(
                        text("SELECT source,target,occurred_at,payload FROM multisource_records WHERE case_id=:case_id AND kind=:kind AND record_id=:record_id"),
                        {"case_id": case_id, "kind": kind, "record_id": record["record_id"]},
                    ).mappings().first()
                    if prior:
                        prior_payload = json.dumps(prior["payload"], sort_keys=True) if isinstance(prior["payload"], dict) else str(prior["payload"])
                        if (prior["source"], prior["target"], prior["occurred_at"], prior_payload) != (values["source"], values["target"], values["occurred_at"], values["payload"]):
                            raise HTTPException(409, f"Evidence ID {record['record_id']} already has different contents; no rows imported")
                    else:
                        connection.execute(
                            text("INSERT INTO multisource_records(case_id,kind,record_id,source,target,occurred_at,payload) VALUES (:case_id,:kind,:record_id,:source,:target,:occurred_at,CAST(:payload AS jsonb))"),
                            values,
                        )
                        inserted += 1

                number = record["row_number"]
                source = entity(record["source_type"], record["source"], number, "caller" if kind == "cdr" else "sender" if kind == "transactions" else "source")
                target = entity(record["target_type"], record["target"], number, "receiver" if kind in {"cdr", "transactions"} else "target")
                rel_name = "CALLED" if kind == "cdr" else "TRANSFERRED_TO" if kind == "transactions" else record.get("relationship_type") or "ASSOCIATED_WITH"
                relationship(
                    source,
                    target,
                    rel_name,
                    record,
                    record.get("description") or f"Observed in {kind} source {document_id}, row {number}; reference {record['record_id']}. Record authenticity and attribution require officer review.",
                )
                if kind == "cdr":
                    tower = entity("LOCATION", record["tower"], number, "tower")
                    relationship(source, tower, "LOCATED_AT", record, f"Call record row {number} reports tower {record['tower']}; this is tower-level routing evidence, not a person's precise location.")
                elif kind == "transactions":
                    entity("UPI_ID", record["upi"], number, "upi")
                else:
                    for aux in record.get("auxiliary_entities", []):
                        aux_ref = entity(aux["entity_type"], aux["value"], number, aux.get("column", "aux"))
                        if kind == "social_media" and aux["entity_type"] == "PERSON":
                            relationship(aux_ref, source, "OPERATES_HANDLE", record, f"Social profile {record['source']} attributed to {aux['value']} in row {number}.")
                        elif aux["entity_type"] == "PHONE_NUMBER":
                            relationship(source, aux_ref, "USED_PHONE", record, f"Phone {aux['value']} linked in {kind} row {number}.")
                        elif aux["entity_type"] == "VEHICLE":
                            relationship(source, aux_ref, "OWNS", record, f"Vehicle {aux['value']} linked in {kind} row {number}.")
                        elif aux["entity_type"] == "ORGANIZATION":
                            relationship(target, aux_ref, "REPORTED_BY", record, f"Reported by {aux['value']} in {kind} row {number}.")
                        elif aux["entity_type"] == "LOCATION":
                            relationship(target if kind == "criminal_history" else source, aux_ref, "LOCATED_AT", record, f"Location {aux['value']} recorded in {kind} row {number}.")

            relationship_count = len(operations)
            operations = list(entity_ops.values()) + operations
            connection.execute(text("UPDATE documents SET extracted_entity_count=:entities,extracted_relationship_count=:relationships WHERE id=:id"),
                               {"entities": len(entity_ids), "relationships": relationship_count, "id": document_id})
            connection.execute(text("UPDATE cases SET entity_count=(SELECT count(*) FROM entities WHERE case_id=:case),relationship_count=(SELECT count(*) FROM relationships WHERE case_id=:case),document_count=(SELECT count(*) FROM documents WHERE case_id=:case),updated_at=NOW() WHERE id=:case"), {"case": case_id})
            row = connection.execute(
                text("""INSERT INTO ingestion_batches(id,case_id,document_id,kind,source_sha256,source_text,actor,record_count,inserted_records,duplicate_records,graph_operations)
                VALUES (:id,:case,:document,:kind,:hash,:source,:actor,:count,:inserted,:duplicates,CAST(:operations AS jsonb)) RETURNING *"""),
                {"id": batch_id, "case": case_id, "document": document_id, "kind": kind, "hash": digest, "source": source_text, "actor": actor, "count": len(rows), "inserted": inserted, "duplicates": validated["input_rows"] - inserted, "operations": json.dumps(operations)},
            ).mappings().one()
            return receipt(row)


structured_ingestion = StructuredIngestion()
