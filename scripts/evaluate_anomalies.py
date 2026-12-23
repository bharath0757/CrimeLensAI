"""Validate AnomalyDetector against data/synthetic/expected-patterns and measure precision/recall."""

from __future__ import annotations

import csv
import json
import sys
from collections import defaultdict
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

    scored_signals = {
        "money_laundering_chain": {"TXN_RAPID_PASSTHROUGH": 2},
        "mule_accounts": {"TXN_STRUCTURING": 3},
        "circular_transactions": {"TXN_CIRCULAR_FLOW": 5},
        "organized_crime_phone_network": {"SPATIOTEMPORAL_COLOCATION": 4},
    }
    seeded = fraud_patterns["patterns"]
    matches: dict[str, list[dict]] = defaultdict(list)
    detector_metrics: dict[str, dict] = {}
    record_ids = {
        edge_id: edge.get("evidence_record_id") for edge_id, edge in store.relationships.items()
    }
    ranked_matches = []
    for item in findings:
        detector = item["detector"]
        records = {record_ids.get(edge_id) for edge_id in item["edge_ids"]}
        hits = []
        for pattern in seeded:
            minimum = scored_signals[pattern["type"]].get(detector)
            if minimum is None:
                continue
            planted = set(pattern.get("transaction_ids", [])) | set(pattern.get("cdr_ids", []))
            if len(records & planted) >= minimum:
                matches[pattern["pattern_id"]].append(item)
                hits.append(pattern["pattern_id"])
        ranked_matches.append(set(hits))
        metrics = detector_metrics.setdefault(detector, {"alerts": 0, "matched_alerts": 0})
        metrics["alerts"] += 1
        metrics["matched_alerts"] += bool(hits)

    for metrics in detector_metrics.values():
        metrics["unmatched_alerts"] = metrics["alerts"] - metrics["matched_alerts"]
        metrics["precision"] = round(metrics["matched_alerts"] / metrics["alerts"], 4)
    evaluation = [{
        "pattern_id": pattern["pattern_id"],
        "type": pattern["type"],
        "detected": bool(matches[pattern["pattern_id"]]),
        "matching_alerts": len(matches[pattern["pattern_id"]]),
        "detectors_triggered": sorted({m["detector"] for m in matches[pattern["pattern_id"]]}),
    } for pattern in seeded]
    matched_alerts = sum(metric["matched_alerts"] for metric in detector_metrics.values())
    scored_detectors = {signal for signals in scored_signals.values() for signal in signals}
    scored_alerts = sum(detector_metrics.get(name, {}).get("alerts", 0) for name in scored_detectors)
    scored_precision = round(matched_alerts / scored_alerts, 4) if scored_alerts else None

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

    top_k = {}
    for k in (10, 20, 50):
        top = ranked_matches[:k]
        represented = set().union(*top)
        top_k[k] = {
            "alerts": len(top),
            "matching_alerts": sum(bool(hits) for hits in top),
            "patterns_recovered": len(represented),
            "pattern_ids": sorted(represented),
        }
    first_rank = {
        pattern["pattern_id"]: next(
            (rank for rank, hits in enumerate(ranked_matches, start=1) if pattern["pattern_id"] in hits),
            None,
        )
        for pattern in seeded
    }

    print(json.dumps({
        "top_k": top_k,
        "first_matching_rank": first_rank,
        "total_anomalies": len(findings),
        "matched_alerts": matched_alerts,
        "all_alert_precision_against_planted_evidence": round(matched_alerts / len(findings), 4) if findings else None,
        "labelled_detector_alerts": scored_alerts,
        "labelled_detector_precision": scored_precision,
        "seeded_pattern_recall": round(sum(1 for e in evaluation if e["detected"]) / len(evaluation), 4),
        "seeded_patterns": evaluation,
        "detector_metrics": detector_metrics,
        "ground_truth_bridge_alerts": len(gt_detected),
    }, indent=2))


if __name__ == "__main__":
    main()
