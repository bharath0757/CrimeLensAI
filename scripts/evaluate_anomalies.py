"""Validate AnomalyDetector against data/synthetic/expected-patterns and measure precision/recall."""

from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "services" / "graph-service"))

from app.models import EntityInput, EntityType, RelationshipInput  # noqa: E402
from app.models.evidence import EvidenceSource, RelationshipEvidence  # noqa: E402
from app.services.anomaly_detector import AnomalyDetector  # noqa: E402
from app.store import InMemoryGraphStore  # noqa: E402

SHA = "0" * 64


def load_synthetic_store() -> tuple[InMemoryGraphStore, dict]:
    data_dir = ROOT / "data" / "synthetic"
    store = InMemoryGraphStore()

    with open(data_dir / "fir" / "fir_cases.json", encoding="utf-8") as f:
        firs = json.load(f)
    for row in firs:
        cid = row["case_id"]
        if row.get("phone"):
            store.upsert_entity(EntityInput(
                case_id=cid, entity_type=EntityType.PHONE, value=row["phone"],
                confidence=0.98, source_field="fir_cases.json",
            ))
        if row.get("vehicle"):
            store.upsert_entity(EntityInput(
                case_id=cid, entity_type=EntityType.VEHICLE, value=row["vehicle"],
                confidence=0.95, source_field="fir_cases.json",
            ))
        if row.get("upi_id"):
            store.upsert_entity(EntityInput(
                case_id=cid, entity_type=EntityType.UPI_ID, value=row["upi_id"],
                confidence=0.99, source_field="fir_cases.json",
            ))

    with open(data_dir / "cdr" / "cdr.csv", encoding="utf-8") as f:
        for row_idx, row in enumerate(csv.DictReader(f), start=1):
            cid = row["case_id"]
            c_ent = store.upsert_entity(EntityInput(
                case_id=cid, entity_type=EntityType.PHONE, value=row["caller"],
                confidence=1.0, source_field="cdr.csv",
            ))["entity"]["id"]
            r_ent = store.upsert_entity(EntityInput(
                case_id=cid, entity_type=EntityType.PHONE, value=row["receiver"],
                confidence=1.0, source_field="cdr.csv",
            ))["entity"]["id"]
            store.create_relationship(RelationshipInput(
                source_entity_id=c_ent,
                target_entity_id=r_ent,
                relationship_type="CALLED",
                source_case_id=cid,
                confidence=1.0,
                why_linked="Synthetic CDR",
                evidence_record_id=row["cdr_id"],
                evidence=RelationshipEvidence(
                    timestamp=row["timestamp"],
                    duration=int(row["duration"]),
                    tower=row["tower"],
                    imei=row["imei"],
                    sources=[EvidenceSource(document_id="cdr.csv", row_number=row_idx, source_sha256=SHA)],
                ),
            ))

    with open(data_dir / "transactions" / "transactions.csv", encoding="utf-8") as f:
        for row_idx, row in enumerate(csv.DictReader(f), start=1):
            cid = row["case_id"]
            s_ent = store.upsert_entity(EntityInput(
                case_id=cid, entity_type=EntityType.BANK_ACCOUNT, value=row["sender"],
                confidence=1.0, source_field="transactions.csv",
            ))["entity"]["id"]
            r_ent = store.upsert_entity(EntityInput(
                case_id=cid, entity_type=EntityType.BANK_ACCOUNT, value=row["receiver"],
                confidence=1.0, source_field="transactions.csv",
            ))["entity"]["id"]
            store.create_relationship(RelationshipInput(
                source_entity_id=s_ent,
                target_entity_id=r_ent,
                relationship_type="TRANSFERRED_TO",
                source_case_id=cid,
                confidence=1.0,
                why_linked="Synthetic transaction",
                evidence_record_id=row["transaction_id"],
                evidence=RelationshipEvidence(
                    timestamp=row["timestamp"],
                    amount=row["amount"],
                    currency="INR",
                    upi=row["upi"],
                    sources=[EvidenceSource(document_id="transactions.csv", row_number=row_idx, source_sha256=SHA)],
                ),
            ))

    with open(data_dir / "expected-patterns" / "fraud_patterns.json", encoding="utf-8") as f:
        fraud_patterns = json.load(f)
    return store, fraud_patterns


def main() -> None:
    store, fraud_patterns = load_synthetic_store()
    findings = AnomalyDetector(store).detect()

    by_detector: dict[str, list[dict]] = {}
    for item in findings:
        by_detector.setdefault(item["detector"], []).append(item)

    seeded = fraud_patterns["patterns"]
    evaluation = []
    for pat in seeded:
        pat_cases = set(pat.get("case_ids", []))
        pat_txns = set(pat.get("transaction_ids", []))
        pat_cdrs = set(pat.get("cdr_ids", []))
        matched = []
        for f in findings:
            f_cases = set(f["case_ids"])
            f_recs = {ref["record_id"] for ref in f.get("evidence_refs", [])}
            if (f_cases & pat_cases) or (f_recs & pat_txns) or (f_recs & pat_cdrs):
                matched.append(f)
        evaluation.append({
            "pattern_id": pat["pattern_id"],
            "type": pat["type"],
            "detected": len(matched) > 0,
            "matching_alerts": len(matched),
            "detectors_triggered": sorted({m["detector"] for m in matched}),
        })

    # Per-detector precision/recall against seeded pattern case_ids
    all_seeded_cases = {cid for pat in seeded for cid in pat.get("case_ids", [])}
    detector_metrics = {}
    for det_name, det_items in sorted(by_detector.items()):
        tp = sum(1 for item in det_items if set(item["case_ids"]) & all_seeded_cases)
        fp = len(det_items) - tp
        precision = round(tp / len(det_items), 4) if det_items else 0.0
        detector_metrics[det_name] = {
            "alerts": len(det_items),
            "seeded_cluster_hits": tp,
            "non_seeded_cluster_alerts": fp,
            "precision_against_4_seeded_clusters": precision,
        }

    # Also validate ground_truth.json 5-case scenario
    with open(ROOT / "data" / "synthetic" / "ground_truth.json", encoding="utf-8") as f:
        gt = json.load(f)
    gt_store = InMemoryGraphStore()
    type_map = {"UP32AB1234": EntityType.VEHICLE, "9876543210": EntityType.PHONE, "safehouse@ybl": EntityType.UPI_ID}
    for sig, cids in gt["expected_exact_cross_case_signals"].items():
        for cid in cids:
            gt_store.upsert_entity(EntityInput(
                case_id=cid, entity_type=type_map[sig], value=sig, confidence=0.98, source_field="ground_truth",
            ))
    gt_findings = AnomalyDetector(gt_store).detect()
    gt_detected = [f for f in gt_findings if f["detector"] == "CROSS_CASE_SHARED_IDENTIFIER"]

    print(json.dumps({
        "total_anomalies": len(findings),
        "seeded_pattern_recall": round(sum(1 for e in evaluation if e["detected"]) / len(evaluation), 4),
        "seeded_patterns": evaluation,
        "detector_metrics": detector_metrics,
        "ground_truth_bridge_alerts": len(gt_detected),
    }, indent=2))


if __name__ == "__main__":
    main()
