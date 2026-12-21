"""Run from the repository root with the Case API test environment."""

import csv
import json
import re
import sys
from collections import Counter, defaultdict
from datetime import datetime
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "services/case-api"), str(ROOT / "services/case-api/tests")]

DATA = ROOT / "data/synthetic"


def csv_rows(path):
    with (DATA / path).open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def main():
    from test_anomaly_rules import labelled

    from app.services.anomaly_rules import detect

    print("# Synthetic anomaly validation\n")
    print(
        "Run `python scripts/evaluate_case_api_anomalies.py` from the repository root. The detector receives source records only. Expected labels are used for scoring.\n"
    )
    print("## Rule checks\n")
    print(
        "Each rule has one targeted positive scenario and one negative control. The scoring unit is rule presence in a scenario. These fixtures exercise thresholds and do not estimate field accuracy.\n"
    )
    print("| Detector | TP | FP | FN | Precision | Recall |\n|---|---:|---:|---:|---:|---:|")
    for rule, (positive, negative) in labelled().items():
        tp, fp = [int(any(f["detector"] == rule for f in detect(*args))) for args in (positive, negative)]
        precision = f"{tp / (tp + fp):.2f}" if tp + fp else "undefined"
        print(f"| {rule} | {tp} | {fp} | {1 - tp} | {precision} | {tp:.2f} |")
    calls = [
        dict(
            case_id=r["case_id"],
            ref=r["cdr_id"],
            time=datetime.fromisoformat(r["timestamp"].replace("Z", "+00:00")),
            source=r["caller"],
            target=r["receiver"],
            imei=r["imei"],
            tower=r["tower"],
        )
        for r in csv_rows("cdr/cdr.csv")
    ]
    transfers = [
        dict(
            case_id=r["case_id"],
            ref=r["transaction_id"],
            time=datetime.fromisoformat(r["timestamp"].replace("Z", "+00:00")),
            source=r["sender"],
            target=r["receiver"],
            amount=Decimal(r["amount"]),
        )
        for r in csv_rows("transactions/transactions.csv")
    ]
    print("\n## Four FIR scenarios\n")
    print(
        "Scan all available records in each label's case list. A matching chronological cycle must use only labelled transactions. Descriptive group labels do not establish a money mule or organized crime.\n"
    )
    print("| Seed | Result | Evidence |\n|---|---|---|")
    for seed in json.loads((DATA / "expected-patterns/fraud_patterns.json").read_text())["patterns"]:
        cases = set(seed["case_ids"])
        findings = detect(
            [r for r in calls if r["case_id"] in cases], [r for r in transfers if r["case_id"] in cases], []
        )
        ids = set(seed.get("transaction_ids", []))
        matches = [
            f
            for f in findings
            if f["detector"] == "circular_flow" and {v.split("/", 1)[1] for v in f["evidence_refs"]} <= ids
        ]
        if matches and seed["type"] in {"circular_transactions", "money_laundering_chain"}:
            msg = "Cycle detected" if seed["type"] == "circular_transactions" else "Partial · return flow detected"
            detail = ", ".join(matches[0]["evidence_refs"])
        elif seed["type"] == "mule_accounts":
            msg, detail = (
                "Miss",
                "The label describes a receiving group. A shared destination alone does not meet the rapid pass-through rule.",
            )
        elif seed["type"] == "organized_crime_phone_network":
            msg, detail = (
                "Miss",
                "A stable calling group and tower corridor do not establish repeated simultaneous tower observations.",
            )
        else:
            msg, detail = (
                "Miss",
                "No qualifying time-ordered cycle comprised exclusively of labelled transactions in this case scope.",
            )
        print(f"| {seed['pattern_id']} | {msg} | {detail} |")
    legacy = defaultdict(dict)

    def observe(case, kind, value, ref):
        legacy[case].setdefault((kind, value), dict(case_id=case, kind=kind, value=value, ref=ref))

    for r in csv_rows("cdr/cdr_records.csv"):
        for col in ["caller_phone", "receiver_phone"]:
            observe(r["case_id"], "PHONE_NUMBER", r[col], r["cdr_id"])
    for r in csv_rows("fir/fir_records.csv"):
        for upi in re.findall(r"[\w.-]+@[\w]+", r["fir_text"]):
            observe(r["case_id"], "UPI_ID", upi, r["fir_id"])
        for phone in re.findall(r"\+91\d{10}", r["fir_text"]):
            observe(r["case_id"], "PHONE_NUMBER", phone, r["fir_id"])
    stats = defaultdict(Counter)
    print("\n## Legacy CASE pairs\n")
    print(
        "The legacy CDR and FIR files use CASE IDs. The transaction CSV and deployed SQL seed use FIR IDs. This offline replay uses the legacy inputs directly. Each pair is scanned independently. A hit requires a shared-identifier finding citing the labelled value's records in both cases. Precision on the seed manifests is undefined because unlabelled findings have no negative adjudication.\n"
    )
    print("| Label | Outcome | Reason |\n|---|---|---|")
    for p in csv_rows("expected-patterns/expected_patterns.csv"):
        kind = p["pattern_type"]
        a, b = p["case_id_a"], p["case_id_b"]
        left, right = legacy[a], legacy[b]
        key = ("PHONE_NUMBER" if kind == "SHARED_PHONE" else "UPI_ID", p["entity_value"])
        hit = False
        if kind == "TRANSACTION_CHAIN":
            why = "No transaction input with this CASE namespace."
        elif key not in left or key not in right:
            why = "Labelled identifier absent from at least one case in the available legacy observations."
        else:
            findings = detect([], [], [*left.values(), *right.values()])
            refs = sorted([a + "/" + left[key]["ref"], b + "/" + right[key]["ref"]])
            hit = any(f["detector"] == "shared_identifier" and f["evidence_refs"] == refs for f in findings)
            why = (
                "Both source references matched."
                if hit
                else "The cases share additional identifiers, so the unrelated-case rule abstains."
            )
        stats[kind]["hits"] += hit
        stats[kind]["total"] += 1
        print(f"| {p['pattern_id']} | {'Detected' if hit else 'Miss'} | {why} |")
    print("\n| Legacy label | Detected / labelled | Recall |\n|---|---:|---:|")
    for kind, c in stats.items():
        print(f"| {kind} | {c['hits']}/{c['total']} | {c['hits'] / c['total']:.3f} |")


if __name__ == "__main__":
    main()
