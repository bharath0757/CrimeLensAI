"""Small labelled synthetic positive/negative scenarios, also used by the scorecard."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from app.services.anomaly_rules import DISPOSITION, detect


def event(i, minute, source="A", target="B", amount=9000, tower="T", imei="I"):
    return dict(
        case_id="F",
        ref=f"record-{i}",
        time=datetime(2026, 1, 1, tzinfo=UTC) + timedelta(minutes=minute),
        source=source,
        target=target,
        amount=Decimal(amount),
        tower=tower,
        imei=imei,
        nodes=[source, target],
        edges=[f"edge-{i}"],
    )


def labelled():
    calls = [event(i, 19 * 60 + i, imei=str(i)) for i in range(5)]
    devices = [event(i, i, source=str(i)) for i in range(3)]
    baseline = [event(i, day * 1440 + i) for i, day in enumerate([0, 1, 2, 7, 7, 7])]
    tower = [event(i, t, source=s) for i, (t, s) in enumerate([(0, "A"), (5, "B"), (70, "A"), (75, "B")])]
    cycle = [event(1, 0, "A", "B"), event(2, 4, "B", "C"), event(3, 8, "C", "A")]
    shared = [dict(case_id=c, ref="ent-" + c, kind="VEHICLE", value="car", nodes=["ent-" + c]) for c in ["F", "G"]]
    alternate = shared + [dict(r, value="another-car", ref=r["ref"] + "2") for r in shared]
    lone = [event(0, 0)]
    return {
        "call_burst": ((calls, [], []), (calls[:4], [], [])),
        "unusual_hours": ((calls, [], []), (calls[:2], [], [])),
        "device_switch": ((calls, [], []), (calls[:2], [], [])),
        "number_switch": ((devices, [], []), (devices[:2], [], [])),
        "call_frequency_spike": ((baseline, [], []), (baseline[2:], [], [])),
        "repeated_co_location": ((tower, [], []), (tower[:3], [], [])),
        "structuring": (([], [event(i, i) for i in range(3)], []), ([], lone, [])),
        "transfer_volume_spike": (([], baseline, []), ([], baseline[2:], [])),
        "rapid_pass_through": (([], cycle, []), ([], lone, [])),
        "circular_flow": (([], cycle, []), ([], cycle[:-1], [])),
        "shared_identifier": (([], [], shared), ([], [], alternate)),
        "community_bridge": (([], [], shared), ([], [], alternate)),
    }


@pytest.mark.parametrize("rule", labelled())
def test_labelled_rule(rule):
    positive, negative = labelled()[rule]
    found = [f for f in detect(*positive) if f["detector"] == rule]
    assert found and all(f["evidence_refs"] and f["entity_ids"] and f["disposition"] == DISPOSITION for f in found)
    assert all(f["detector"] != rule for f in detect(*negative))
    assert detect(*positive) == detect(*positive)


def test_larger_coherent_cycle_beats_a_shorter_refund():
    transfers = [event(0, 0, "A", "B", 40000), event(1, 1, "B", "A", 40000)]
    transfers.extend(
        event(index + 2, 10 + 9 * index, source, target, 78300 - index * 1450)
        for index, (source, target) in enumerate(zip("ABCDE", "BCDEA", strict=True))
    )
    cycles = [item for item in detect([], transfers, []) if item["detector"] == "circular_flow"]
    assert any(item["evidence_refs"] == [f"F/record-{index}" for index in range(2, 7)] for item in cycles)
