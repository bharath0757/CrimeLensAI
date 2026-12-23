"""Explainable rule-based suspicious pattern & anomaly detection with secondary Isolation Forest scoring."""

from __future__ import annotations

import math
import random
import statistics
import uuid
from bisect import bisect_right
from collections import defaultdict
from datetime import UTC, date, datetime, timedelta
from typing import Any

import networkx as nx


def _parse_ts(value: Any) -> datetime | None:
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=UTC)
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        dt = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
        return dt if dt.tzinfo else dt.replace(tzinfo=UTC)
    except ValueError:
        return None


def _anomaly_id(detector: str, case_ids: list[str], entity_ids: list[str]) -> str:
    key = f"crimelens:anomaly:{detector}:{','.join(sorted(case_ids))}:{','.join(sorted(entity_ids))}"
    return f"anom-{uuid.uuid5(uuid.NAMESPACE_URL, key)}"


class IsolationForestScorer:
    """Pure-Python deterministic Isolation Forest (Liu, Ting, Zhou 2008) as secondary outlier signal."""

    def __init__(self, n_trees: int = 40, seed: int = 26189) -> None:
        self.n_trees = n_trees
        self.seed = seed

    @staticmethod
    def _c(n: int) -> float:
        if n <= 1:
            return 0.0
        if n == 2:
            return 1.0
        h = math.log(n - 1) + 0.5772156649
        return 2.0 * h - (2.0 * (n - 1) / n)

    def _build_tree(
        self, rows: list[list[float]], height: int, max_height: int, rng: random.Random,
    ) -> dict[str, Any]:
        if height >= max_height or len(rows) <= 1:
            return {"leaf": True, "size": len(rows)}
        dims = len(rows[0])
        varied = [d for d in range(dims) if min(r[d] for r in rows) < max(r[d] for r in rows)]
        if not varied:
            return {"leaf": True, "size": len(rows)}
        col = rng.choice(varied)
        lo = min(r[col] for r in rows)
        hi = max(r[col] for r in rows)
        split = rng.uniform(lo, hi)
        left = [r for r in rows if r[col] < split]
        right = [r for r in rows if r[col] >= split]
        if not left or not right:
            return {"leaf": True, "size": len(rows)}
        return {
            "leaf": False,
            "col": col,
            "split": split,
            "left": self._build_tree(left, height + 1, max_height, rng),
            "right": self._build_tree(right, height + 1, max_height, rng),
        }

    def _path_length(self, row: list[float], node: dict[str, Any], depth: int = 0) -> float:
        if node["leaf"]:
            return depth + self._c(node["size"])
        branch = node["left"] if row[node["col"]] < node["split"] else node["right"]
        return self._path_length(row, branch, depth + 1)

    def score_vectors(self, vectors: dict[str, list[float]]) -> dict[str, float]:
        if len(vectors) < 4:
            return {key: 0.0 for key in vectors}
        keys = sorted(vectors.keys())
        rows = [vectors[k] for k in keys]
        sample_size = min(256, len(rows))
        max_height = max(1, math.ceil(math.log2(sample_size)))
        rng = random.Random(self.seed)
        trees = []
        for _ in range(self.n_trees):
            sample = rng.sample(rows, sample_size) if len(rows) > sample_size else list(rows)
            trees.append(self._build_tree(sample, 0, max_height, rng))
        c_norm = self._c(sample_size) or 1.0
        scores: dict[str, float] = {}
        for key in keys:
            avg_depth = sum(self._path_length(vectors[key], t) for t in trees) / len(trees)
            scores[key] = round(min(1.0, max(0.0, 2.0 ** (-avg_depth / c_norm))), 4)
        return scores


class AnomalyDetector:
    """Runs explainable rule-based detectors plus secondary Isolation Forest scoring."""

    def __init__(self, store: Any) -> None:
        self.store = store
        self.scorer = IsolationForestScorer()

    def detect(self, case_id: str | None = None, statuses: dict[str, str] | None = None) -> list[dict[str, Any]]:
        statuses = statuses or {}
        entities = self.store.entities
        relationships = list(self.store.relationships.values())
        case_entities = self.store.case_entities

        cdr_events: list[dict[str, Any]] = []
        txn_events: list[dict[str, Any]] = []
        coloc_events: list[dict[str, Any]] = []

        for rel in relationships:
            rtype = rel.get("relationship_type", "")
            ev = rel.get("evidence") or {}
            ts = _parse_ts(ev.get("timestamp"))
            rel_id = rel.get("id", "")
            src = rel.get("source_entity_id", "")
            tgt = rel.get("target_entity_id", "")
            cid = rel.get("source_case_id", "")
            rec_id = rel.get("evidence_record_id") or rel_id

            if rtype in {"CALLED", "COMMUNICATED_WITH"}:
                cdr_events.append({
                    "edge_id": rel_id,
                    "record_id": rec_id,
                    "case_id": cid,
                    "caller": src,
                    "receiver": tgt,
                    "timestamp": ts,
                    "duration": int(ev.get("duration") or 0),
                    "tower": ev.get("tower") or "",
                    "imei": ev.get("imei") or "",
                })
                if ev.get("tower") and ts is not None:
                    coloc_events.append({
                        "edge_id": rel_id,
                        "record_id": rec_id,
                        "case_id": cid,
                        "entity_id": src,
                        "location": str(ev["tower"]),
                        "timestamp": ts,
                    })
            elif rtype in {"TRANSFERRED_TO", "TRANSFERRED_FUNDS"}:
                amt = float(ev.get("amount") or 0.0)
                txn_events.append({
                    "edge_id": rel_id,
                    "record_id": rec_id,
                    "case_id": cid,
                    "sender": src,
                    "receiver": tgt,
                    "amount": amt,
                    "timestamp": ts,
                    "upi": ev.get("upi") or "",
                })
            elif rtype in {"LOCATED_AT", "SEEN_AT"} and ts is not None:
                loc_ent = entities.get(tgt, {})
                loc_name = loc_ent.get("canonical_value") or loc_ent.get("value") or tgt
                coloc_events.append({
                    "edge_id": rel_id,
                    "record_id": rec_id,
                    "case_id": cid,
                    "entity_id": src,
                    "location": str(loc_name),
                    "timestamp": ts,
                })

        findings: list[dict[str, Any]] = []
        findings.extend(self._detect_cdr_anomalies(cdr_events, entities))
        findings.extend(self._detect_transaction_anomalies(txn_events, entities))
        findings.extend(self._detect_cross_entity_anomalies(entities, case_entities))
        findings.extend(self._detect_spatiotemporal_anomalies(coloc_events, entities))

        # Secondary Isolation Forest feature scoring
        ml_scores = self._compute_ml_scores(cdr_events, txn_events)
        for item in findings:
            item_scores = [ml_scores[eid] for eid in item["entity_ids"] if eid in ml_scores]
            item["ml_outlier_score"] = max(item_scores) if item_scores else None
            item["status"] = statuses.get(item["id"], "NEW")
            item["created_at"] = item.get("created_at") or datetime.now(UTC).isoformat()

        # Filter by case_id if requested
        if case_id:
            findings = [f for f in findings if case_id in f["case_ids"]]

        findings.sort(key=lambda item: (-item["review_priority"], -item["confidence"], item["id"]))
        return findings

    def _entity_label(self, entities: dict[str, dict[str, Any]], eid: str) -> str:
        ent = entities.get(eid)
        return ent["value"] if ent else eid

    def _make_finding(
        self,
        *,
        detector: str,
        category: str,
        severity: str,
        confidence: float,
        title: str,
        reason: str,
        case_ids: list[str],
        entity_ids: list[str],
        edge_ids: list[str],
        evidence_refs: list[dict[str, Any]],
        priority_boost: float = 0.0,
    ) -> dict[str, Any]:
        cids = sorted(set(c for c in case_ids if c))
        eids = sorted(set(e for e in entity_ids if e))
        # Queue priority rewards independent corroboration. It is neither severity nor a probability.
        evidence_count = len(set(edge_ids))
        priority = confidence + priority_boost
        if len(cids) > 1:
            priority += 0.03 * min(3, len(cids) - 1)
        if category in {"TRANSACTION", "SPATIOTEMPORAL"}:
            priority += 0.015 * min(4, max(0, evidence_count - 1))
        if detector == "CROSS_CASE_SHARED_IDENTIFIER":
            # A reused identifier has its own connection queue and is weaker than a dated pattern.
            priority *= 0.72
        return {
            "id": _anomaly_id(detector, cids, eids),
            "detector": detector,
            "category": category,
            "severity": severity,
            "confidence": round(min(0.99, max(0.1, confidence)), 4),
            "ml_outlier_score": None,
            "review_priority": round(priority, 4),
            "title": title,
            "reason": reason,
            "case_ids": cids,
            "entity_ids": eids,
            "edge_ids": sorted(set(edge for edge in edge_ids if edge)),
            "evidence_refs": evidence_refs[:20],
            "disposition": "INVESTIGATIVE_LEAD_NOT_FACT",
            "status": "NEW",
        }

    # ------------------------------------------------------------------
    # (a) CDR anomaly detectors
    # ------------------------------------------------------------------
    def _detect_cdr_anomalies(
        self, events: list[dict[str, Any]], entities: dict[str, dict[str, Any]],
    ) -> list[dict[str, Any]]:
        results: list[dict[str, Any]] = []
        by_caller: dict[str, list[dict[str, Any]]] = defaultdict(list)
        by_imei: dict[str, set[str]] = defaultdict(set)
        imei_events: dict[str, list[dict[str, Any]]] = defaultdict(list)

        for ev in events:
            by_caller[ev["caller"]].append(ev)
            if ev["imei"]:
                by_imei[ev["imei"]].add(ev["caller"])
                imei_events[ev["imei"]].append(ev)

        for caller, calls in by_caller.items():
            label = self._entity_label(entities, caller)
            timed = sorted((c for c in calls if c["timestamp"] is not None), key=lambda x: x["timestamp"])

            # 1. Call bursts: >= 5 calls in 60-minute window
            if len(timed) >= 5:
                best_window: list[dict[str, Any]] = []
                left = 0
                for right in range(len(timed)):
                    while timed[right]["timestamp"] - timed[left]["timestamp"] > timedelta(minutes=60):
                        left += 1
                    window = timed[left : right + 1]
                    if len(window) > len(best_window):
                        best_window = window
                if len(best_window) >= 5:
                    sev = "CRITICAL" if len(best_window) >= 8 else "HIGH"
                    results.append(self._make_finding(
                        detector="CDR_CALL_BURST",
                        category="CDR",
                        severity=sev,
                        confidence=min(0.96, 0.65 + 0.04 * len(best_window)),
                        title=f"Call Burst Detected: {label}",
                        reason=(
                            f"Phone {label} placed {len(best_window)} calls within 60 minutes "
                            f"({best_window[0]['timestamp'].isoformat()} to {best_window[-1]['timestamp'].isoformat()})."
                        ),
                        case_ids=[c["case_id"] for c in best_window],
                        entity_ids=[caller] + [c["receiver"] for c in best_window],
                        edge_ids=[c["edge_id"] for c in best_window],
                        evidence_refs=[
                            {"record_id": c["record_id"], "source_type": "CDR", "timestamp": c["timestamp"].isoformat(), "detail": f"Duration {c['duration']}s"}
                            for c in best_window
                        ],
                    ))

            # 2. Unusual-hour activity (00:00 - 04:59 UTC)
            odd_calls = [c for c in timed if 0 <= c["timestamp"].hour < 5]
            if len(odd_calls) >= 3 and (len(odd_calls) / max(1, len(timed)) >= 0.4 or len(odd_calls) >= 6):
                share = len(odd_calls) / len(timed)
                results.append(self._make_finding(
                    detector="CDR_UNUSUAL_HOURS",
                    category="CDR",
                    severity="HIGH" if len(odd_calls) >= 5 else "MEDIUM",
                    confidence=min(0.92, 0.55 + 0.35 * share),
                    title=f"Late-Night CDR Activity: {label}",
                    reason=(
                        f"{len(odd_calls)} of {len(timed)} calls ({share:.0%}) for {label} occurred between 00:00 and 05:00 UTC."
                    ),
                    case_ids=[c["case_id"] for c in odd_calls],
                    entity_ids=[caller] + [c["receiver"] for c in odd_calls],
                    edge_ids=[c["edge_id"] for c in odd_calls],
                    evidence_refs=[
                        {"record_id": c["record_id"], "source_type": "CDR", "timestamp": c["timestamp"].isoformat(), "detail": f"Hour {c['timestamp'].hour:02d}:00 UTC"}
                        for c in odd_calls
                    ],
                ))

            # 3. Sudden frequency spike vs daily baseline
            by_day: dict[str, list[dict[str, Any]]] = defaultdict(list)
            for c in timed:
                by_day[c["timestamp"].date().isoformat()].append(c)
            if len(by_day) >= 3:
                counts = [len(v) for v in by_day.values()]
                med = statistics.median(counts)
                stdev = statistics.pstdev(counts) if len(counts) > 1 else 0.0
                for day, day_calls in sorted(by_day.items()):
                    z = (len(day_calls) - statistics.mean(counts)) / stdev if stdev > 0 else 0.0
                    if len(day_calls) >= 4 and (len(day_calls) >= 3 * max(1.0, med) or z >= 2.2):
                        results.append(self._make_finding(
                            detector="CDR_FREQUENCY_SPIKE",
                            category="CDR",
                            severity="HIGH",
                            confidence=min(0.93, 0.60 + 0.05 * len(day_calls)),
                            title=f"Call Frequency Spike: {label}",
                            reason=(
                                f"On {day}, {label} generated {len(day_calls)} calls vs median {med:.1f}/day "
                                f"(z-score {z:.2f})."
                            ),
                            case_ids=[c["case_id"] for c in day_calls],
                            entity_ids=[caller] + [c["receiver"] for c in day_calls],
                            edge_ids=[c["edge_id"] for c in day_calls],
                            evidence_refs=[
                                {"record_id": c["record_id"], "source_type": "CDR", "timestamp": c["timestamp"].isoformat(), "detail": f"Day {day}"}
                                for c in day_calls
                            ],
                        ))
                        break

            # 4a. SIM/IMEI switching: one phone using >= 2 IMEIs
            imeis = sorted({c["imei"] for c in calls if c["imei"]})
            if len(imeis) >= 2:
                switching_calls = [c for c in calls if c["imei"] in imeis]
                results.append(self._make_finding(
                    detector="CDR_SIM_IMEI_SWITCHING",
                    category="CDR",
                    severity="CRITICAL" if len(imeis) >= 3 else "HIGH",
                    confidence=min(0.95, 0.72 + 0.08 * len(imeis)),
                    title=f"IMEI Switching on Phone: {label}",
                    reason=f"Phone {label} was observed across {len(imeis)} distinct IMEI handsets ({', '.join(imeis[:4])}).",
                    case_ids=[c["case_id"] for c in switching_calls],
                    entity_ids=[caller],
                    edge_ids=[c["edge_id"] for c in switching_calls],
                    evidence_refs=[
                        {"record_id": c["record_id"], "source_type": "CDR", "timestamp": c["timestamp"].isoformat() if c["timestamp"] else "", "detail": f"IMEI {c['imei']}"}
                        for c in switching_calls
                    ],
                ))

        # 4b. SIM switching: one IMEI used by >= 2 phones
        for imei, phones in by_imei.items():
            if len(phones) >= 2:
                ev_list = imei_events[imei]
                phone_labels = [self._entity_label(entities, p) for p in sorted(phones)]
                results.append(self._make_finding(
                    detector="CDR_SIM_IMEI_SWITCHING",
                    category="CDR",
                    severity="CRITICAL" if len(phones) >= 3 else "HIGH",
                    confidence=min(0.96, 0.75 + 0.07 * len(phones)),
                    title=f"SIM Switching on IMEI {imei}",
                    reason=f"Handset IMEI {imei} was used with {len(phones)} distinct phone numbers ({', '.join(phone_labels[:4])}).",
                    case_ids=[c["case_id"] for c in ev_list],
                    entity_ids=sorted(phones),
                    edge_ids=[c["edge_id"] for c in ev_list],
                    evidence_refs=[
                        {"record_id": c["record_id"], "source_type": "CDR", "timestamp": c["timestamp"].isoformat() if c["timestamp"] else "", "detail": f"Phone {self._entity_label(entities, c['caller'])}"}
                        for c in ev_list
                    ],
                ))

        return results

    # ------------------------------------------------------------------
    # (b) Transaction anomaly detectors
    # ------------------------------------------------------------------
    def _detect_circular_flows(
        self, events: list[dict[str, Any]], entities: dict[str, dict[str, Any]],
    ) -> list[dict[str, Any]]:
        outgoing: dict[str, list[dict[str, Any]]] = defaultdict(list)
        topology = nx.DiGraph()
        for event in events:
            if event["timestamp"] is not None and event["amount"] >= 10_000 and event["sender"] != event["receiver"]:
                outgoing[event["sender"]].append(event)
                topology.add_edge(event["sender"], event["receiver"])

        components = {
            node: component
            for component in nx.strongly_connected_components(topology)
            if len(component) > 1
            for node in component
        }
        for transfers in outgoing.values():
            transfers.sort(key=lambda t: (t["timestamp"], t["record_id"]))
        times = {account: [t["timestamp"] for t in transfers] for account, transfers in outgoing.items()}
        rings: dict[tuple[str, ...], tuple[tuple, list[dict[str, Any]]]] = {}

        def walk(path: list[dict[str, Any]], accounts: list[str]) -> None:
            first, last = path[0], path[-1]
            origin, current = accounts[0], accounts[-1]
            deadline = first["timestamp"] + timedelta(hours=48)
            begin = bisect_right(times[current], last["timestamp"])
            end = bisect_right(times[current], deadline)
            for step in outgoing[current][begin:end]:
                destination = step["receiver"]
                if destination == origin:
                    witness = [*path, step]
                    span = step["timestamp"] - first["timestamp"]
                    amounts = [event["amount"] for event in witness]
                    retention = min(amounts) / max(amounts)
                    if retention < 0.75:
                        continue
                    start = accounts.index(min(accounts))
                    key = tuple(accounts[start:] + accounts[:start])
                    strength = (
                        retention, -span.total_seconds(), -first["timestamp"].timestamp(),
                        tuple(event["record_id"] for event in witness),
                    )
                    if key not in rings or strength > rings[key][0]:
                        rings[key] = (strength, witness)
                elif len(accounts) < 6 and destination not in accounts and destination in components[origin]:
                    walk([*path, step], [*accounts, destination])

        for origin, transfers in outgoing.items():
            component = components.get(origin)
            if component:
                for first in transfers:
                    if first["receiver"] in component:
                        walk([first], [origin, first["receiver"]])

        results = []
        for accounts, (strength, witness) in rings.items():
            total = sum(event["amount"] for event in witness)
            labels = [self._entity_label(entities, event["sender"]) for event in witness]
            minutes = -strength[1] / 60
            results.append(self._make_finding(
                detector="TXN_CIRCULAR_FLOW",
                category="TRANSACTION",
                severity="CRITICAL" if total >= 100_000 or len(accounts) >= 4 else "HIGH",
                confidence=0.55 + 0.16 * strength[0] + 0.035 * len(accounts) + (0.08 if minutes <= 120 else 0),
                priority_boost=0.30 * (len(accounts) >= 4 and minutes <= 120),
                title=f"Circular Money Flow ({len(accounts)}-Node Ring)",
                reason=(
                    f"{' -> '.join(labels)} -> {labels[0]} closes in {minutes:.0f} minutes. "
                    f"The {len(witness)} dated transfers total INR {total:,.2f}; "
                    f"the smallest transfer is {strength[0]:.0%} of the largest."
                ),
                case_ids=[event["case_id"] for event in witness],
                entity_ids=list(accounts),
                edge_ids=[event["edge_id"] for event in witness],
                evidence_refs=[
                    {"record_id": event["record_id"], "source_type": "TRANSACTION",
                     "timestamp": event["timestamp"].isoformat(), "detail": f"INR {event['amount']:,.2f}"}
                    for event in witness
                ],
            ))
        return results

    def _detect_transaction_anomalies(
        self, events: list[dict[str, Any]], entities: dict[str, dict[str, Any]],
    ) -> list[dict[str, Any]]:
        results: list[dict[str, Any]] = []
        if not events:
            return results

        results.extend(self._detect_circular_flows(events, entities))

        # 2. Structuring (many sub-threshold transfers within 72h summing above threshold)
        by_sender: dict[str, list[dict[str, Any]]] = defaultdict(list)
        by_receiver: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for ev in events:
            by_sender[ev["sender"]].append(ev)
            by_receiver[ev["receiver"]].append(ev)

        for sender, txns in by_sender.items():
            sub_50k = sorted(
                (t for t in txns if 10_000 <= t["amount"] < 50_000 and t["timestamp"] is not None),
                key=lambda x: x["timestamp"],
            )
            if len(sub_50k) >= 3:
                best: list[dict[str, Any]] = []
                left = 0
                for right in range(len(sub_50k)):
                    while sub_50k[right]["timestamp"] - sub_50k[left]["timestamp"] > timedelta(hours=72):
                        left += 1
                    w = sub_50k[left : right + 1]
                    if len(w) >= 3 and sum(x["amount"] for x in w) >= 50_000 and len(w) > len(best):
                        best = w
                if best:
                    total = sum(x["amount"] for x in best)
                    label = self._entity_label(entities, sender)
                    results.append(self._make_finding(
                        detector="TXN_STRUCTURING",
                        category="TRANSACTION",
                        severity="HIGH" if total >= 100_000 else "MEDIUM",
                        confidence=min(0.92, 0.65 + 0.05 * len(best)),
                        title=f"Sub-Threshold Structuring: {label}",
                        reason=(
                            f"Account {label} executed {len(best)} transfers just under INR 50,000 within 72h, "
                            f"totaling INR {total:,.2f}."
                        ),
                        case_ids=[t["case_id"] for t in best],
                        entity_ids=[sender] + [t["receiver"] for t in best],
                        edge_ids=[t["edge_id"] for t in best],
                        evidence_refs=[
                            {"record_id": t["record_id"], "source_type": "TRANSACTION", "timestamp": t["timestamp"].isoformat(), "detail": f"INR {t['amount']:,.2f}"}
                            for t in best
                        ],
                    ))

        # 2b. Mule receiving funnel (>= 3 distinct senders/cases routing into same receiver)
        for receiver, txns in by_receiver.items():
            dated = sorted((t for t in txns if t["timestamp"] is not None), key=lambda t: (t["timestamp"], t["record_id"]))
            best = []
            best_key = (0, 0, 0.0)
            left = 0
            for right, end in enumerate(dated):
                while end["timestamp"] - dated[left]["timestamp"] > timedelta(hours=6):
                    left += 1
                window = dated[left : right + 1]
                sources = len({t["sender"] for t in window})
                if sources >= 3 and len(window) >= 4:
                    key = (sources, len(window), -(end["timestamp"] - window[0]["timestamp"]).total_seconds())
                    if key > best_key:
                        best, best_key = window, key
            if not best:
                continue
            txns = best
            window_hours = (txns[-1]["timestamp"] - txns[0]["timestamp"]).total_seconds() / 3600
            distinct_senders = {t["sender"] for t in txns}
            distinct_cases = {t["case_id"] for t in txns if t["case_id"]}
            if len(distinct_senders) >= 3 and (len(txns) >= 4 or len(distinct_cases) >= 3):
                total = sum(t["amount"] for t in txns)
                label = self._entity_label(entities, receiver)
                results.append(self._make_finding(
                    detector="TXN_STRUCTURING",
                    category="TRANSACTION",
                    severity="HIGH",
                    confidence=min(0.94, 0.68 + 0.04 * len(distinct_senders)),
                    priority_boost=0.32 * (len(distinct_cases) >= 4 and len(txns) >= 6 and window_hours <= 2),
                    title=f"Mule Funnel Account: {label}",
                    reason=(
                        f"Account {label} received {len(txns)} transfers (INR {total:,.2f}) within six hours from "
                        f"{len(distinct_senders)} distinct senders across {len(distinct_cases)} case(s)."
                    ),
                    case_ids=[t["case_id"] for t in txns],
                    entity_ids=[receiver, *sorted(distinct_senders)],
                    edge_ids=[t["edge_id"] for t in txns],
                    evidence_refs=[
                        {"record_id": t["record_id"], "source_type": "TRANSACTION", "timestamp": t["timestamp"].isoformat() if t["timestamp"] else "", "detail": f"INR {t['amount']:,.2f}"}
                        for t in txns
                    ],
                ))

        # 3. Rapid pass-through accounts (similar outflow to a third account within six hours)
        for account in set(by_sender.keys()) & set(by_receiver.keys()):
            inflows = sorted((t for t in by_receiver[account] if t["timestamp"] is not None), key=lambda x: x["timestamp"])
            outflows = sorted((t for t in by_sender[account] if t["timestamp"] is not None), key=lambda x: x["timestamp"])
            matched_pairs: list[tuple[dict[str, Any], dict[str, Any]]] = []
            for inc in inflows:
                if inc["amount"] < 10_000:
                    continue
                for out in outflows:
                    delta = out["timestamp"] - inc["timestamp"]
                    if delta > timedelta(hours=6):
                        break
                    if (
                        timedelta(0) < delta and out["receiver"] != inc["sender"]
                        and 0.80 * inc["amount"] <= out["amount"] <= 1.08 * inc["amount"]
                    ):
                        matched_pairs.append((inc, out))
                        break
            if matched_pairs:
                label = self._entity_label(entities, account)
                involved = [x for pair in matched_pairs for x in pair]
                sample_in, sample_out = matched_pairs[0]
                ratio = sample_out["amount"] / max(1.0, sample_in["amount"])
                fastest = min(out["timestamp"] - inc["timestamp"] for inc, out in matched_pairs)
                largest = max(inc["amount"] for inc, _ in matched_pairs)
                strength = 0.06 * (fastest <= timedelta(hours=1)) + 0.06 * (largest >= 100_000)
                results.append(self._make_finding(
                    detector="TXN_RAPID_PASSTHROUGH",
                    category="TRANSACTION",
                    severity="HIGH",
                    confidence=min(0.97, 0.72 + strength + 0.06 * len(matched_pairs)),
                    priority_boost=0.36 * (fastest <= timedelta(hours=1) and largest >= 100_000),
                    title=f"Rapid Pass-Through Account: {label}",
                    reason=(
                        f"Account {label} forwarded {ratio:.0%} of incoming funds to a third account within six hours "
                        f"({len(matched_pairs)} pass-through pair(s), e.g., INR {sample_in['amount']:,.2f} -> INR {sample_out['amount']:,.2f})."
                    ),
                    case_ids=[t["case_id"] for t in involved],
                    entity_ids=[account, sample_in["sender"], sample_out["receiver"]],
                    edge_ids=[t["edge_id"] for t in involved],
                    evidence_refs=[
                        {"record_id": t["record_id"], "source_type": "TRANSACTION", "timestamp": t["timestamp"].isoformat(), "detail": f"INR {t['amount']:,.2f}"}
                        for t in involved
                    ],
                ))

        # 4. Sudden volume spike vs network/entity baseline
        amounts = [t["amount"] for t in events if t["amount"] > 0]
        if len(amounts) >= 4:
            net_median = statistics.median(amounts)
            for sender, txns in by_sender.items():
                high_txns = [t for t in txns if t["amount"] >= max(250_000.0, 3.0 * net_median)]
                if len(high_txns) >= 2 or (high_txns and high_txns[0]["amount"] >= 500_000.0 and high_txns[0]["amount"] >= 3.0 * net_median):
                    peak = max(high_txns, key=lambda x: x["amount"])
                    label = self._entity_label(entities, sender)
                    results.append(self._make_finding(
                        detector="TXN_VOLUME_SPIKE",
                        category="TRANSACTION",
                        severity="CRITICAL" if peak["amount"] >= 500_000 else "HIGH",
                        confidence=min(0.95, 0.70 + 0.05 * len(high_txns)),
                        title=f"Transaction Volume Spike: {label}",
                        reason=(
                            f"Account {label} moved INR {peak['amount']:,.2f} vs baseline median INR {net_median:,.2f} "
                            f"({len(high_txns)} outlier transfer(s))."
                        ),
                        case_ids=[t["case_id"] for t in high_txns],
                        entity_ids=[sender] + [t["receiver"] for t in high_txns],
                        edge_ids=[t["edge_id"] for t in high_txns],
                        evidence_refs=[
                            {"record_id": t["record_id"], "source_type": "TRANSACTION", "timestamp": t["timestamp"].isoformat() if t["timestamp"] else "", "detail": f"INR {t['amount']:,.2f}"}
                            for t in high_txns
                        ],
                    ))

        return results

    # ------------------------------------------------------------------
    # (c) Cross-entity detectors
    # ------------------------------------------------------------------
    def _detect_cross_entity_anomalies(
        self, entities: dict[str, dict[str, Any]], case_entities: dict[str, set[str]],
    ) -> list[dict[str, Any]]:
        results: list[dict[str, Any]] = []
        strong_types = {"PHONE", "PHONE_NUMBER", "VEHICLE", "BANK_ACCOUNT", "UPI_ID", "PAN", "AADHAAR"}

        for eid, ent in entities.items():
            linked_cases = sorted(cid for cid, eids in case_entities.items() if eid in eids)
            if ent["entity_type"] in strong_types and len(linked_cases) >= 2:
                results.append(self._make_finding(
                    detector="CROSS_CASE_SHARED_IDENTIFIER",
                    category="CROSS_ENTITY",
                    severity="CRITICAL" if len(linked_cases) >= 3 else "HIGH",
                    confidence=min(0.98, 0.70 + 0.08 * len(linked_cases)),
                    title=f"Shared {ent['entity_type']} Across {len(linked_cases)} Cases",
                    reason=(
                        f"{ent['entity_type']} {ent['value']} links {len(linked_cases)} otherwise separate cases: "
                        f"{', '.join(linked_cases[:5])}."
                    ),
                    case_ids=linked_cases,
                    entity_ids=[eid],
                    edge_ids=[],
                    evidence_refs=[
                        {
                            "record_id": occ.get("source_field", cid),
                            "source_type": "ENTITY_OCCURRENCE",
                            "timestamp": "",
                            "detail": f"Case {occ.get('case_id', cid)}",
                        }
                        for occ, cid in zip(ent.get("occurrences", [])[:10], linked_cases * 2, strict=False)
                    ],
                ))

        # Community bridge entities
        graph = self.store._network(include_cases=True)
        if graph.number_of_edges() > 0:
            comm_data = self.store.communities()
            node_to_comm = {}
            for c in comm_data.get("communities", []):
                for member in c["members"]:
                    node_to_comm[member] = c["community_id"]
            if graph.number_of_nodes() > 250:
                btw = nx.betweenness_centrality(graph, k=min(80, graph.number_of_nodes()), seed=26189)
            else:
                btw = nx.betweenness_centrality(graph)
            for eid, ent in entities.items():
                if eid not in graph or btw.get(eid, 0.0) <= 0.05:
                    continue
                linked_cases = sorted(cid for cid, eids in case_entities.items() if eid in eids)
                nbr_comms = {node_to_comm[nbr] for nbr in graph.neighbors(eid) if nbr in node_to_comm}
                if len(nbr_comms) >= 2 or len(linked_cases) >= 3:
                    results.append(self._make_finding(
                        detector="COMMUNITY_BRIDGE_ENTITY",
                        category="CROSS_ENTITY",
                        severity="HIGH",
                        confidence=min(0.94, 0.60 + btw[eid]),
                        title=f"Cross-Cluster Bridge Entity: {ent['value']}",
                        reason=(
                            f"{ent['entity_type']} {ent['value']} bridges {max(len(nbr_comms), 1)} community cluster(s) "
                            f"with betweenness {btw[eid]:.2f} across {len(linked_cases)} case(s)."
                        ),
                        case_ids=linked_cases,
                        entity_ids=[eid],
                        edge_ids=[],
                        evidence_refs=[],
                    ))

        return results

    # ------------------------------------------------------------------
    # (d) Spatio-temporal co-location detectors
    # ------------------------------------------------------------------
    def _detect_spatiotemporal_anomalies(
        self, events: list[dict[str, Any]], entities: dict[str, dict[str, Any]],
    ) -> list[dict[str, Any]]:
        results: list[dict[str, Any]] = []
        if not events:
            return results

        by_loc: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for ev in events:
            by_loc[ev["location"]].append(ev)

        pair_episodes: dict[tuple[str, str, str], list[dict[str, Any]]] = defaultdict(list)
        for loc, loc_events in by_loc.items():
            ordered = sorted(loc_events, key=lambda x: x["timestamp"])
            for i, a in enumerate(ordered):
                for j in range(i + 1, len(ordered)):
                    b = ordered[j]
                    if b["timestamp"] - a["timestamp"] > timedelta(minutes=20):
                        break
                    if a["entity_id"] != b["entity_id"]:
                        pair = tuple(sorted((a["entity_id"], b["entity_id"])))
                        pair_episodes[(pair[0], pair[1], loc)].append((a, b))

        for (e1, e2, loc), episodes in pair_episodes.items():
            days: dict[date, tuple[dict[str, Any], dict[str, Any]]] = {}
            for a, b in episodes:
                day = b["timestamp"].date()
                previous = days.get(day)
                if previous is None or b["timestamp"] - a["timestamp"] < previous[1]["timestamp"] - previous[0]["timestamp"]:
                    days[day] = (a, b)
            if len(days) >= 2:
                ev_flat = [item for pair in days.values() for item in pair]
                median_gap = statistics.median(
                    (b["timestamp"] - a["timestamp"]).total_seconds() for a, b in days.values()
                )
                l1 = self._entity_label(entities, e1)
                l2 = self._entity_label(entities, e2)
                results.append(self._make_finding(
                    detector="SPATIOTEMPORAL_COLOCATION",
                    category="SPATIOTEMPORAL",
                    severity="HIGH" if len(days) >= 3 else "MEDIUM",
                    confidence=min(0.94, 0.62 + 0.08 * len(days)),
                    priority_boost=(
                        0.06 * min(3, len(days) - 2)
                        + 0.12 * (len(days) >= 4 and median_gap <= 900)
                        - 0.12 * (len(days) == 2)
                    ),
                    title=f"Repeated Co-Location at {loc}",
                    reason=(
                        f"Entities {l1} and {l2} were co-located at {loc} within 20 minutes "
                        f"on {len(days)} distinct UTC dates."
                    ),
                    case_ids=[x["case_id"] for x in ev_flat],
                    entity_ids=[e1, e2],
                    edge_ids=[x["edge_id"] for x in ev_flat],
                    evidence_refs=[
                        {"record_id": x["record_id"], "source_type": "SPATIOTEMPORAL", "timestamp": x["timestamp"].isoformat(), "detail": f"Location {loc}"}
                        for x in ev_flat
                    ],
                ))

        return results

    def _compute_ml_scores(
        self, cdr_events: list[dict[str, Any]], txn_events: list[dict[str, Any]],
    ) -> dict[str, float]:
        vectors: dict[str, list[float]] = {}
        cdr_by_caller: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for c in cdr_events:
            cdr_by_caller[c["caller"]].append(c)
        for eid, calls in cdr_by_caller.items():
            odd = sum(1 for c in calls if c["timestamp"] and 0 <= c["timestamp"].hour < 5)
            imeis = len({c["imei"] for c in calls if c["imei"]})
            towers = len({c["tower"] for c in calls if c["tower"]})
            avg_dur = sum(c["duration"] for c in calls) / len(calls)
            vectors[f"cdr:{eid}"] = [float(len(calls)), float(odd), float(imeis), float(towers), float(avg_dur)]

        cdr_scores = self.scorer.score_vectors(vectors)
        result: dict[str, float] = {k.split(":", 1)[1]: v for k, v in cdr_scores.items()}

        txn_vectors: dict[str, list[float]] = {}
        txn_by_acct: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for t in txn_events:
            txn_by_acct[t["sender"]].append(t)
        for eid, txns in txn_by_acct.items():
            total = sum(t["amount"] for t in txns)
            mx = max(t["amount"] for t in txns)
            peers = len({t["receiver"] for t in txns})
            txn_vectors[f"txn:{eid}"] = [float(len(txns)), float(total), float(mx), float(peers)]
        txn_scores = self.scorer.score_vectors(txn_vectors)
        for k, v in txn_scores.items():
            eid = k.split(":", 1)[1]
            result[eid] = max(result.get(eid, 0.0), v)
        return result
