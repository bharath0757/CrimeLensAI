import hashlib
import json
from typing import Annotated

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import Response

from app.api.deps import get_case_repository, get_current_user, get_entity_repository
from app.core.access import require_case_access
from app.repositories.case_repo import CaseRepositoryInterface
from app.repositories.entity_repo import EntityRepositoryInterface
from app.schemas.entity import UnmaskRequest
from app.schemas.ingestion import IngestionReceipt, StructuredKind, StructuredRecordsRequest
from app.schemas.user import UserResponse
from app.services.audit_events import record_security_event
from app.services.privacy import is_victim_pii
from app.services.structured_ingestion import structured_ingestion, validate_evidence

router = APIRouter()
User = Annotated[UserResponse, Depends(get_current_user)]
Entities = Annotated[EntityRepositoryInterface, Depends(get_entity_repository)]
Cases = Annotated[CaseRepositoryInterface, Depends(get_case_repository)]


@router.post("/cases/{case_id}/ingestion/csv", response_model=IngestionReceipt, status_code=202)
async def upload_structured_csv(case_id: str, kind: StructuredKind, user: User, cases: Cases,
                                file: Annotated[UploadFile, File()]):
    case = await require_case_access(case_id, user, cases, write=True)
    contents = await file.read(10_485_761)
    await file.close()
    if len(contents) > 10_485_760:
        raise HTTPException(413, "Structured uploads must not exceed 10 MiB")
    try:
        source = contents.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise HTTPException(422, "Upload a UTF-8 CSV file") from exc
    result = await validate_evidence(kind, case, source_text=source)
    filename = (file.filename or "evidence.csv").replace("\\", "/").split("/")[-1][:200]
    return await structured_ingestion.ingest(case.id, user.id, kind, result, source, filename)


@router.post("/cases/{case_id}/ingestion/records", response_model=IngestionReceipt, status_code=202)
async def upload_structured_records(case_id: str, payload: StructuredRecordsRequest, user: User, cases: Cases):
    case = await require_case_access(case_id, user, cases, write=True)
    try:
        source = json.dumps(payload.records, sort_keys=True, ensure_ascii=False, allow_nan=False)
    except (TypeError, ValueError) as exc:
        raise HTTPException(422, "Evidence must contain finite JSON values") from exc
    if len(source.encode()) > 10_485_760:
        raise HTTPException(413, "Structured uploads must not exceed 10 MiB")
    result = await validate_evidence(payload.kind, case, records=payload.records)
    return await structured_ingestion.ingest(case.id, user.id, payload.kind, result, source, "evidence.json")


@router.get("/cases/{case_id}/ingestion/{batch_id}", response_model=IngestionReceipt)
async def ingestion_status(case_id: str, batch_id: str, user: User, cases: Cases):
    await require_case_access(case_id, user, cases)
    return await structured_ingestion.get(case_id, batch_id)


def _source_download(text: str, digest: str, redacted: bool) -> Response:
    filename = "structured-evidence-redacted.txt" if redacted else "structured-evidence.txt"
    return Response(text, media_type="text/plain", headers={
        "Content-Disposition": f'attachment; filename="{filename}"',
        "X-Content-SHA256": digest,
        "X-Evidence-Redacted": str(redacted).lower(),
        "Cache-Control": "no-store",
    })


async def _has_protected_entities(case_id: str, entities: EntityRepositoryInterface) -> bool:
    skip = 0
    while True:
        items, total = await entities.list_by_case(case_id, skip=skip, limit=200)
        if any(is_victim_pii(item) for item in items):
            return True
        skip += len(items)
        if skip >= total:
            return False
        if not items:
            # An incomplete inventory cannot establish that disclosure is safe.
            return True


@router.get("/cases/{case_id}/ingestion/{batch_id}/source", response_class=Response)
async def ingestion_source(case_id: str, batch_id: str, user: User, cases: Cases, entities: Entities):
    await require_case_access(case_id, user, cases)
    source, digest = await structured_ingestion.get_source(case_id, batch_id)
    redacted = await _has_protected_entities(case_id, entities)
    if redacted:
        # CSV quoting, JSON escapes and identifier aliases make substring replacement unsafe.
        source = "[VICTIM DATA MASKED] Original structured evidence requires an audited unmask request."
        digest = hashlib.sha256(source.encode()).hexdigest()
    await record_security_event(
        actor=user.id, action="STRUCTURED_SOURCE_READ", resource_type="INGESTION_BATCH",
        record_id=batch_id, case_id=case_id, payload={"redacted": redacted},
    )
    return _source_download(source, digest, redacted)


@router.post("/cases/{case_id}/ingestion/{batch_id}/source/unmask", response_class=Response)
async def unmask_ingestion_source(case_id: str, batch_id: str, request: UnmaskRequest, user: User, cases: Cases):
    await require_case_access(case_id, user, cases, write=True)
    reason = request.reason.strip()
    if len(reason) < 10:
        raise HTTPException(422, "Give an operational reason of at least 10 characters")
    source, digest = await structured_ingestion.get_source(case_id, batch_id)
    await record_security_event(
        actor=user.id, action="VICTIM_PII_UNMASKED", resource_type="INGESTION_BATCH",
        record_id=batch_id, case_id=case_id, payload={"reason": reason},
    )
    return _source_download(source, digest, False)
