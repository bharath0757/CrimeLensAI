from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

StructuredKind = Literal["cdr", "transactions", "criminal_history", "surveillance", "social_media", "intelligence"]


class StructuredRecordsRequest(BaseModel):
    kind: StructuredKind
    records: list[dict] = Field(min_length=1, max_length=20_000)


class IngestionReceipt(BaseModel):
    id: str
    case_id: str
    document_id: str
    kind: StructuredKind
    source_sha256: str
    record_count: int
    inserted_records: int
    duplicate_records: int
    status: Literal["PENDING", "COMPLETED"]
    graph_cursor: int
    graph_total: int
    created_at: datetime
    completed_at: datetime | None
    last_error: str | None
