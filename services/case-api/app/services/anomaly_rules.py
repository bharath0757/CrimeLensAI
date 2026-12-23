"""Explainable indicators for explicitly selected synthetic case records."""

import hashlib
import json
from bisect import bisect_right
from collections import defaultdict, deque
from datetime import timedelta, timezone
from decimal import Decimal
from itertools import combinations

HOUR = timedelta(hours=1)
DAY = timedelta(days=1)
IST = timezone(timedelta(hours=5, minutes=30))
DISPOSITION = "INVESTIGATIVE_LEAD_NOT_FACT"


def grouped(rows, field):
    groups = defaultdict(list)
    for row in rows:
        groups[row[field]].append(row)
    return groups


def detect(calls, transfers, identifiers):
    """Inputs are chronological evidence rows with case_id, ref, nodes and edges."""
    findings = {}

    def emit(rule, subject, rows, reason, severity="MEDIUM"):
        cases = sorted({r["case_id"] for r in rows})
        refs = sorted({f"{r['case_id']}/{r['ref']}" for r in rows})
        key = json.dumps([rule, subject, refs], sort_keys=True)
        identifier = "anomaly-" + hashlib.sha256(key.encode()).hexdigest()
        findings[identifier] = dict(
            id=identifier,
            detector=rule,
            title=rule.replace("_", " ").title(),
            case_ids=cases,
            severity=severity,
            status="NEW",
            explanation=reason,
            disposition=DISPOSITION,
            evidence_refs=refs,
            entity_ids=sorted({n for r in rows for n in r.get("nodes", [])}),
            edge_ids=sorted({e for r in rows for e in r.get("edges", [])}),
        )

    calls = sorted(calls, key=lambda x: (x["time"], x["ref"]))
    transfers = sorted(transfers, key=lambda x: (x["time"], x["ref"]))

    def windows(rows, span):
        window = deque()
        for row in rows:
            while window and row["time"] - window[0]["time"] > span:
                window.popleft()
            window.append(row)
            yield window

    def spikes(rows, volume):
        days = defaultdict(list)
        for r in rows:
            days[r["time"].astimezone(IST).date()].append(r)

        def measure(items):
            return sum(r["amount"] for r in items) if volume else len(items)

        for day, current in days.items():
            prior = [r for i in range(1, 8) for r in days.get(day - timedelta(days=i), [])]
            # Require observed history on three dates to avoid cold-start alerts.
            if len({r["time"].astimezone(IST).date() for r in prior}) < 3:
                continue
            baseline = measure(prior) / 7
            if len(current) >= 3 and measure(current) >= 3 * baseline:
                unit = "INR" if volume else "calls"
                yield (
                    current + prior,
                    f"{measure(current):.0f} {unit} on {day} versus a seven-day daily mean of {baseline:.1f}.",
                )

    for caller, rows in grouped(calls, "source").items():
        for window in windows(rows, timedelta(minutes=10)):
            if len(window) >= 5:
                emit("call_burst", caller, list(window), "At least five outgoing calls within ten minutes.")
                break
        night = [r for r in rows if r["time"].astimezone(IST).hour < 5]
        for window in windows(night, HOUR):
            if len(window) >= 3:
                emit(
                    "unusual_hours",
                    caller,
                    list(window),
                    "Three or more calls within one hour between midnight and 05:00 IST.",
                )
                break
        for window in windows(rows, HOUR):
            if len({r.get("imei") for r in window if r.get("imei")}) >= 3:
                emit(
                    "device_switch",
                    caller,
                    list(window),
                    "One calling number used at least three recorded IMEIs in one hour.",
                )
                break
        for evidence, reason in spikes(rows, False):
            emit("call_frequency_spike", caller, evidence, reason)
    for device, rows in grouped([r for r in calls if r.get("imei")], "imei").items():
        for window in windows(rows, HOUR):
            if len({r["source"] for r in window}) >= 3:
                emit(
                    "number_switch",
                    device,
                    list(window),
                    "Three calling numbers used one IMEI in one hour. Number changes are a proxy for SIM changes.",
                )
                break

    # A tower observation locates the originating phone only.
    encounters = defaultdict(list)
    for rows in grouped([r for r in calls if r.get("tower")], "tower").values():
        for window in windows(rows, timedelta(minutes=10)):
            current = window[-1]
            for other in list(window)[:-1]:
                if current["source"] != other["source"]:
                    pair = tuple(sorted((current["source"], other["source"])))
                    events = encounters[pair]
                    if not events or current["time"] - events[-1][1]["time"] >= HOUR:
                        events.append((other, current))
                        if len(events) == 2:
                            emit(
                                "repeated_co_location",
                                pair,
                                [r for event in events for r in event],
                                "Two originating phones used the same tower within ten minutes on two occasions at least an hour apart. Verify who held each phone.",
                            )

    outgoing = grouped(transfers, "source")
    incoming = grouped(transfers, "target")
    transfer_times = {account: [row["time"] for row in rows] for account, rows in outgoing.items()}
    for account, rows in outgoing.items():
        small = [r for r in rows if Decimal("8000") <= r["amount"] < Decimal("10000")]
        for window in windows(small, DAY):
            if len(window) >= 3:
                emit(
                    "structuring",
                    account,
                    list(window),
                    "At least three outgoing transfers of INR 8,000 to under 10,000 in 24 hours. INR 10,000 is a synthetic review threshold.",
                )
                break
        for evidence, reason in spikes(rows, True):
            emit("transfer_volume_spike", account, evidence, reason)
        for r in rows:
            prior = next(
                (
                    p
                    for p in reversed(incoming.get(account, []))
                    if timedelta(0) < r["time"] - p["time"] <= HOUR
                    and p["source"] != r["target"]
                    and Decimal(".8") * p["amount"] <= r["amount"] <= p["amount"]
                ),
                None,
            )
            if prior:
                emit(
                    "rapid_pass_through",
                    account,
                    [prior, r],
                    "An outgoing transfer moved 80-100% of a recent incoming amount to a third account within one hour.",
                    "HIGH",
                )
                break

        # Keep the best dated witness per origin so a short refund cannot hide a stronger ring.
        def find_cycle(path, seen, origin):
            last = path[-1]
            target = last["target"]
            times = transfer_times.get(target, [])
            begin = bisect_right(times, last["time"])
            end = bisect_right(times, path[0]["time"] + 2 * DAY)
            for step in outgoing.get(target, [])[begin:end]:
                if step["target"] == origin:
                    yield [*path, step]
                elif len(path) < 4 and step["target"] not in seen:
                    yield from find_cycle([*path, step], seen | {step["target"]}, origin)

        def cycle_strength(cycle):
            amounts = [transfer["amount"] for transfer in cycle]
            duration = cycle[-1]["time"] - cycle[0]["time"]
            return (min(amounts) >= Decimal("0.75") * max(amounts), len(cycle), min(amounts), -duration)

        cycle = max(
            (cycle for first in rows if first["target"] != account
             for cycle in find_cycle([first], {account, first["target"]}, account)),
            key=cycle_strength,
            default=None,
        )
        if cycle:
            emit(
                "circular_flow",
                account,
                cycle,
                f"{len(cycle)} chronological transfers return to the originating account within 48 hours.",
                "HIGH",
            )

    # Case incidence graph: a bridge must disconnect its cases when removed.
    by_key = defaultdict(dict)
    case_keys = defaultdict(set)
    for r in identifiers:
        key = (r["kind"], r["value"])
        by_key[key].setdefault(r["case_id"], r)
        case_keys[r["case_id"]].add(key)
    for key, members in by_key.items():
        if len(members) < 2:
            continue
        for left, right in combinations(sorted(members), 2):
            if case_keys[left] & case_keys[right] == {key}:
                emit(
                    "shared_identifier",
                    key,
                    [members[left], members[right]],
                    f"Two cases share a {key[0]} and no other indexed identifier in this scan. Verify whether the cases are otherwise related.",
                )
        pending = set(members)
        components = 0
        while pending:
            visited = {next(iter(pending))}
            queue = list(visited)
            while queue:
                other = queue.pop()
                for neighbor_key in case_keys[other] - {key}:
                    for neighbor in by_key[neighbor_key].keys() - visited:
                        queue.append(neighbor)
                        visited.add(neighbor)
            pending -= visited
            components += 1
        if components > 1:
            emit(
                "community_bridge",
                key,
                list(members.values()),
                f"Removing this identifier separates its cases into {components} disconnected groups in the selected case-identifier network.",
            )
    return list(findings.values())
