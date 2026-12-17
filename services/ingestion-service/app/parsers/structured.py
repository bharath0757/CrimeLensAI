"""Strict, all-or-nothing CSV validation without database or credential access."""

import csv
import hashlib
import io
import json
import re

from fastapi import HTTPException
from pydantic import ValidationError

from app.models import EvidenceRow, ValidationRequest, ValidationResult

ALIASES = {"caller_phone": "caller", "receiver_phone": "receiver", "duration_seconds": "duration", "cell_tower": "tower", "upi_id": "upi"}
REQUIRED = {
    "cdr": {"caller", "receiver", "timestamp", "duration", "tower", "imei"},
    "transactions": {"sender", "receiver", "amount", "upi", "timestamp", "transaction_id"},
    "criminal_history": {"record_id", "person_name", "offence_type", "ipc_section", "arrest_date", "status", "district"},
    "surveillance": {"report_id", "subject_name", "location", "timestamp", "observation"},
    "social_media": {"post_id", "handle", "platform", "author_name", "mentioned_handle", "timestamp", "content"},
    "intelligence": {"intel_id", "agency", "subject_name", "risk_indicator", "timestamp", "summary"},
}
OPTIONAL = {
    "cdr": {"case_id", "cdr_id"},
    "transactions": {"case_id", "transaction_type", "description"},
    "criminal_history": {"case_id", "phone", "vehicle", "notes"},
    "surveillance": {"case_id", "phone", "vehicle", "officer_unit"},
    "social_media": {"case_id", "phone", "location", "interaction_type"},
    "intelligence": {"case_id", "phone", "vehicle", "location", "organization"},
}


def normalize_handle(value: str) -> str:
    cleaned = value.strip().lower()
    if not cleaned:
        raise ValueError("Social handle must not be blank")
    return cleaned if cleaned.startswith("@") else f"@{cleaned}"


def normalize_vehicle(value: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9]", "", value).upper()
    if len(cleaned) < 6:
        raise ValueError("Vehicle registration must contain at least 6 alphanumeric characters")
    return cleaned


def phone(value: str) -> str:
    if not re.fullmatch(r"\+?[0-9 ()-]{8,24}", value):
        raise ValueError("Phone must contain digits and optional +, spaces, brackets or hyphens")
    digits = re.sub(r"\D", "", value)
    if len(digits) == 12 and digits.startswith("91"):
        digits = digits[2:]
    elif len(digits) == 11 and digits.startswith("0"):
        digits = digits[1:]
    if not 8 <= len(digits) <= 15:
        raise ValueError("Phone must contain 8 to 15 digits")
    return digits


def headers(keys):
    normalized = [ALIASES.get(str(key).strip().lower(), str(key).strip().lower()) for key in keys]
    if len(set(normalized)) != len(normalized):
        raise HTTPException(422, "Duplicate or ambiguous CSV headers")
    return normalized


def validate(request: ValidationRequest) -> ValidationResult:
    if (request.csv_text is None) == (request.records is None):
        raise HTTPException(422, "Provide exactly one of csv_text or records")
    incoming = []
    if request.csv_text is not None:
        if "\x00" in request.csv_text:
            raise HTTPException(422, "CSV must not contain NUL characters")
        reader = csv.reader(io.StringIO(request.csv_text.lstrip("\ufeff")), strict=True)
        try:
            names = headers(next(reader))
            while True:
                line = reader.line_num + 1
                values = next(reader, None)
                if values is None:
                    break
                if not values:
                    continue
                if len(values) != len(names):
                    raise HTTPException(422, f"CSV row {line}: wrong number of columns")
                incoming.append((line, dict(zip(names, values, strict=True))))
                if len(incoming) > 20_000:
                    raise HTTPException(413, "At most 20,000 records per upload")
        except (csv.Error, StopIteration) as exc:
            raise HTTPException(422, "CSV is empty or malformed") from exc
    else:
        for index, record in enumerate(request.records or [], start=1):
            incoming.append((index, dict(zip(headers(record.keys()), record.values(), strict=True))))
    if not incoming:
        raise HTTPException(422, "At least one evidence record is required")
    records, seen, duplicates, derived = [], {}, 0, False
    for line, raw in incoming:
        try:
            if any(value is None or isinstance(value, dict | list | bool) for value in raw.values()):
                raise ValueError("Evidence fields must be non-null strings or numbers")
            row = {key: str(value).strip() for key, value in raw.items()}
            missing = REQUIRED[request.kind] - row.keys()
            optional = OPTIONAL[request.kind]
            allowed = REQUIRED[request.kind] | optional
            if missing or row.keys() - allowed:
                raise ValueError(f"Required headers: {', '.join(sorted(REQUIRED[request.kind]))}; optional: {', '.join(sorted(optional))}")
            if row.get("case_id") and row["case_id"] not in {request.case_id, request.case_number}:
                raise ValueError("Record belongs to a different case; upload one case at a time")
            if request.kind == "cdr":
                source, target = phone(row["caller"]), phone(row["receiver"])
                source_type = target_type = "PHONE_NUMBER"
                if not re.fullmatch(r"[0-9]{15}", row["imei"]):
                    raise ValueError("IMEI must contain exactly 15 digits")
                values = {"duration": row["duration"], "tower": row["tower"], "imei": row["imei"]}
                identifier = row.get("cdr_id", "")
                ts_value = row["timestamp"]
            elif request.kind == "transactions":
                source, target = row["sender"], row["receiver"]
                def payment_type(value):
                    if re.fullmatch(r"[0-9]{6,34}", value):
                        return "BANK_ACCOUNT"
                    if re.fullmatch(r"[A-Za-z0-9._-]{2,128}@[A-Za-z][A-Za-z0-9.-]{1,63}", value):
                        return "UPI_ID"
                    raise ValueError("Sender and receiver must be bank account numbers or valid UPI handles")
                source_type, target_type = payment_type(source), payment_type(target)
                source, target = source.lower(), target.lower()
                if not re.fullmatch(r"[A-Za-z0-9._-]{2,128}@[A-Za-z][A-Za-z0-9.-]{1,63}", row["upi"]):
                    raise ValueError("Invalid UPI identifier")
                values = {"amount": row["amount"], "upi": row["upi"].lower()}
                values.update({key: row[key] for key in ("transaction_type", "description") if row.get(key)})
                identifier = row["transaction_id"]
                if not identifier:
                    raise ValueError("transaction_id must not be blank")
                ts_value = row["timestamp"]
            elif request.kind == "criminal_history":
                identifier = row["record_id"]
                if not identifier or not row["person_name"] or not row["offence_type"] or not row["ipc_section"]:
                    raise ValueError("record_id, person_name, offence_type, and ipc_section are required")
                source = " ".join(row["person_name"].split())
                source_type = "PERSON"
                target = f"{identifier}: {row['offence_type']} ({row['ipc_section']})"[:200]
                target_type = "CRIMINAL_RECORD"
                ts_value = row["arrest_date"] if "T" in row["arrest_date"] else f"{row['arrest_date']}T00:00:00Z"
                aux = [{"entity_type": "LOCATION", "value": row["district"], "column": "district"},
                       {"entity_type": "IPC_SECTION", "value": row["ipc_section"].upper(), "column": "ipc_section"}]
                if row.get("phone"):
                    aux.append({"entity_type": "PHONE_NUMBER", "value": phone(row["phone"]), "column": "phone"})
                if row.get("vehicle"):
                    aux.append({"entity_type": "VEHICLE", "value": normalize_vehicle(row["vehicle"]), "column": "vehicle"})
                values = {
                    "relationship_type": "PRIOR_OFFENCE_IN",
                    "description": row.get("notes") or f"{row['offence_type']} ({row['status']}) in {row['district']}",
                    "auxiliary_entities": aux,
                    "metadata": {"offence_type": row["offence_type"], "ipc_section": row["ipc_section"], "status": row["status"], "district": row["district"]},
                }
            elif request.kind == "surveillance":
                identifier = row["report_id"]
                if not identifier or not row["subject_name"] or not row["location"]:
                    raise ValueError("report_id, subject_name, and location are required")
                source = " ".join(row["subject_name"].split())
                source_type = "PERSON"
                target = " ".join(row["location"].split())
                target_type = "LOCATION"
                ts_value = row["timestamp"]
                aux = []
                if row.get("phone"):
                    aux.append({"entity_type": "PHONE_NUMBER", "value": phone(row["phone"]), "column": "phone"})
                if row.get("vehicle"):
                    aux.append({"entity_type": "VEHICLE", "value": normalize_vehicle(row["vehicle"]), "column": "vehicle"})
                values = {
                    "relationship_type": "SEEN_AT",
                    "tower": target,
                    "description": row["observation"],
                    "auxiliary_entities": aux,
                    "metadata": {k: row[k] for k in ("officer_unit", "observation") if row.get(k)},
                }
            elif request.kind == "social_media":
                identifier = row["post_id"]
                if not identifier or not row["author_name"]:
                    raise ValueError("post_id and author_name are required")
                source = normalize_handle(row["handle"])
                target = normalize_handle(row["mentioned_handle"])
                source_type = target_type = "SOCIAL_HANDLE"
                ts_value = row["timestamp"]
                interaction = (row.get("interaction_type") or "MENTIONS").strip().upper()
                rel_type = "FOLLOWS" if interaction in {"FOLLOW", "FOLLOWS"} else "MENTIONS"
                aux = [{"entity_type": "PERSON", "value": " ".join(row["author_name"].split()), "column": "author_name"}]
                if row.get("phone"):
                    aux.append({"entity_type": "PHONE_NUMBER", "value": phone(row["phone"]), "column": "phone"})
                if row.get("location"):
                    aux.append({"entity_type": "LOCATION", "value": " ".join(row["location"].split()), "column": "location"})
                values = {
                    "relationship_type": rel_type,
                    "description": f"[{row['platform']}] {row['content']}"[:2000],
                    "auxiliary_entities": aux,
                    "metadata": {"platform": row["platform"], "author_name": row["author_name"]},
                }
            else:  # intelligence
                identifier = row["intel_id"]
                if not identifier or not row["subject_name"] or not row["agency"]:
                    raise ValueError("intel_id, agency, and subject_name are required")
                source = " ".join(row["subject_name"].split())
                source_type = "PERSON"
                target = f"{identifier}: {row['agency']} ({row['risk_indicator']})"[:200]
                target_type = "INTELLIGENCE_REPORT"
                ts_value = row["timestamp"]
                aux = [{"entity_type": "ORGANIZATION", "value": " ".join(row["agency"].split()), "column": "agency"}]
                if row.get("organization"):
                    aux.append({"entity_type": "ORGANIZATION", "value": " ".join(row["organization"].split()), "column": "organization"})
                if row.get("phone"):
                    aux.append({"entity_type": "PHONE_NUMBER", "value": phone(row["phone"]), "column": "phone"})
                if row.get("vehicle"):
                    aux.append({"entity_type": "VEHICLE", "value": normalize_vehicle(row["vehicle"]), "column": "vehicle"})
                if row.get("location"):
                    aux.append({"entity_type": "LOCATION", "value": " ".join(row["location"].split()), "column": "location"})
                values = {
                    "relationship_type": "LINKED_BY_INTEL",
                    "description": row["summary"][:2000],
                    "auxiliary_entities": aux,
                    "metadata": {"agency": row["agency"], "risk_indicator": row["risk_indicator"]},
                }
            record = EvidenceRow(record_id=identifier or "derived", row_number=line, source=source, target=target,
                                 source_type=source_type, target_type=target_type, timestamp=ts_value, **values)
            content = record.model_dump(mode="json", exclude={"row_number", "record_id"})
            fingerprint = hashlib.sha256(json.dumps(content, sort_keys=True).encode()).hexdigest()
            if not identifier:
                derived = True
                record.record_id = "derived-cdr-" + fingerprint
            if record.record_id in seen:
                if seen[record.record_id] != content:
                    raise ValueError("Same evidence ID has conflicting contents")
                duplicates += 1
                continue
            seen[record.record_id] = content
            records.append(record)
        except (ValueError, ValidationError) as exc:
            message = str(exc) if not isinstance(exc, ValidationError) else "; ".join(f"{error['loc'][0]}: {error['msg']}" for error in exc.errors())
            raise HTTPException(422, f"Row {line}: {message}") from exc
    warnings = ["Missing CDR IDs were derived from normalized contents; identical rows are treated as duplicate evidence."] if derived else []
    return ValidationResult(kind=request.kind, records=records, input_rows=len(incoming), duplicate_rows=duplicates, warnings=warnings)
