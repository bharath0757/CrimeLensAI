from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient

from app.models import EntityInput, EntityType, RelationshipInput
from app.models.evidence import EvidenceSource, RelationshipEvidence
from app.services.anomaly_detector import AnomalyDetector, IsolationForestScorer
from app.store import InMemoryGraphStore

SHA = "a" * 64


def _add_ent(store: InMemoryGraphStore, case_id: str, etype: EntityType, value: str) -> str:
    return store.upsert_entity(EntityInput(
        case_id=case_id,
        entity_type=etype,
        value=value,
        confidence=0.95,
        source_field="test",
    ))["entity"]["id"]


def _add_rel(
    store: InMemoryGraphStore,
    case_id: str,
    src: str,
    tgt: str,
    rtype: str,
    rec_id: str,
    ts: datetime,
    *,
    amount: str | None = None,
    duration: int | None = None,
    tower: str | None = None,
    imei: str | None = None,
) -> None:
    ev = RelationshipEvidence(
        timestamp=ts,
        amount=amount,
        currency="INR" if amount else None,
        duration=duration,
        tower=tower,
        imei=imei,
        sources=[EvidenceSource(document_id="doc-1", row_number=1, source_sha256=SHA)],
    )
    store.create_relationship(RelationshipInput(
        source_entity_id=src,
        target_entity_id=tgt,
        relationship_type=rtype,
        source_case_id=case_id,
        confidence=1.0,
        why_linked=f"Test {rtype}",
        evidence_record_id=rec_id,
        evidence=ev,
    ))


def test_cdr_anomaly_detectors_cover_burst_unusual_hours_spike_and_switching():
    store = InMemoryGraphStore()
    p1 = _add_ent(store, "CASE-CDR", EntityType.PERSON, "Suspect Caller")
    ph1 = _add_ent(store, "CASE-CDR", EntityType.PHONE, "9800000001")
    ph2 = _add_ent(store, "CASE-CDR", EntityType.PHONE, "9800000002")
    ph3 = _add_ent(store, "CASE-CDR", EntityType.PHONE, "9800000003")
    _ = p1

    base = datetime(2026, 2, 1, 1, 0, tzinfo=UTC)
    # 6 calls in 25 minutes at 01:00 UTC + multiple IMEIs (burst + unusual hours + IMEI switch + spike vs 3 prior quiet days)
    for d in range(1, 4):
        _add_rel(
            store, "CASE-CDR", ph1, ph2, "CALLED", f"cdr-base-{d}",
            datetime(2026, 1, 20 + d, 12, 0, tzinfo=UTC),
            duration=30, tower="TWR-01", imei="111111111111111",
        )
    for i in range(6):
        _add_rel(
            store, "CASE-CDR", ph1, ph2 if i % 2 == 0 else ph3, "CALLED", f"cdr-burst-{i}",
            base + timedelta(minutes=i * 4),
            duration=45, tower="TWR-01", imei="111111111111111" if i < 3 else "222222222222222",
        )
    # SIM switching: another phone using the same IMEI 222222222222222
    _add_rel(
        store, "CASE-CDR", ph3, ph2, "CALLED", "cdr-sim-switch",
        base + timedelta(hours=5),
        duration=25, tower="TWR-01", imei="222222222222222",
    )

    findings = AnomalyDetector(store).detect()
    detectors = {f["detector"] for f in findings}
    assert "CDR_CALL_BURST" in detectors
    assert "CDR_UNUSUAL_HOURS" in detectors
    assert "CDR_FREQUENCY_SPIKE" in detectors
    assert "CDR_SIM_IMEI_SWITCHING" in detectors
    assert all(f["disposition"] == "INVESTIGATIVE_LEAD_NOT_FACT" for f in findings)
    assert all(f["evidence_refs"] for f in findings if f["category"] == "CDR")


def test_transaction_anomaly_detectors_cover_circular_structuring_passthrough_and_spike():
    store = InMemoryGraphStore()
    a1 = _add_ent(store, "CASE-TXN", EntityType.BANK_ACCOUNT, "100000000001")
    a2 = _add_ent(store, "CASE-TXN", EntityType.BANK_ACCOUNT, "100000000002")
    a3 = _add_ent(store, "CASE-TXN", EntityType.BANK_ACCOUNT, "100000000003")
    mule = _add_ent(store, "CASE-TXN", EntityType.BANK_ACCOUNT, "100000000004")

    t0 = datetime(2026, 2, 10, 10, 0, tzinfo=UTC)
    # Circular flow a1 -> a2 -> a3 -> a1 + rapid pass-through on a2
    _add_rel(store, "CASE-TXN", a1, a2, "TRANSFERRED_TO", "tx-c1", t0, amount="120000.00")
    _add_rel(store, "CASE-TXN", a2, a3, "TRANSFERRED_TO", "tx-c2", t0 + timedelta(hours=2), amount="115000.00")
    _add_rel(store, "CASE-TXN", a3, a1, "TRANSFERRED_TO", "tx-c3", t0 + timedelta(hours=5), amount="110000.00")

    # Structuring: 3 transfers just below 50k within 24h from a1 -> mule + mule funnel from 3 senders
    for idx in range(3):
        _add_rel(
            store, "CASE-TXN", a1, mule, "TRANSFERRED_TO", f"tx-s-{idx}",
            t0 + timedelta(hours=6 + idx * 2), amount="48500.00",
        )
    _add_rel(store, "CASE-TXN", a2, mule, "TRANSFERRED_TO", "tx-m2", t0 + timedelta(hours=12), amount="15000.00")
    _add_rel(store, "CASE-TXN", a3, mule, "TRANSFERRED_TO", "tx-m3", t0 + timedelta(hours=14), amount="18000.00")

    # Sudden volume spike
    _add_rel(store, "CASE-TXN", a1, a2, "TRANSFERRED_TO", "tx-spike-1", t0 + timedelta(days=2), amount="950000.00")
    _add_rel(store, "CASE-TXN", a1, a2, "TRANSFERRED_TO", "tx-spike-2", t0 + timedelta(days=3), amount="880000.00")

    findings = AnomalyDetector(store).detect()
    detectors = {f["detector"] for f in findings}
    assert "TXN_CIRCULAR_FLOW" in detectors
    assert "TXN_STRUCTURING" in detectors
    assert "TXN_RAPID_PASSTHROUGH" in detectors
    assert "TXN_VOLUME_SPIKE" in detectors


def test_cross_entity_and_spatiotemporal_colocation_and_isolation_forest():
    store = InMemoryGraphStore()
    p1 = _add_ent(store, "CASE-X1", EntityType.PHONE, "9911223344")
    p2 = _add_ent(store, "CASE-X2", EntityType.PHONE, "9911223344")  # shared across cases
    p3 = _add_ent(store, "CASE-X1", EntityType.PHONE, "9911223355")
    p4 = _add_ent(store, "CASE-X2", EntityType.PHONE, "9911223366")
    loc = _add_ent(store, "CASE-X1", EntityType.LOCATION, "TWR-CENTRAL")

    assert p1 == p2
    t0 = datetime(2026, 2, 15, 9, 0, tzinfo=UTC)
    # 2 separate co-location episodes within 60 mins at TWR-CENTRAL + CDRs for Isolation Forest
    for ep in range(2):
        ts = t0 + timedelta(days=ep)
        _add_rel(store, "CASE-X1", p1, loc, "LOCATED_AT", f"loc-a-{ep}", ts)
        _add_rel(store, "CASE-X1", p3, loc, "LOCATED_AT", f"loc-b-{ep}", ts + timedelta(minutes=15))
    for i in range(5):
        _add_rel(store, "CASE-X1", p1, p3, "CALLED", f"if-cdr-{i}", t0 + timedelta(hours=i), duration=60, tower="TWR-CENTRAL", imei="333333333333333")
    _add_rel(store, "CASE-X2", p1, p4, "CALLED", "if-cdr-x2", t0 + timedelta(hours=8), duration=120, tower="TWR-NORTH", imei="444444444444444")

    findings = AnomalyDetector(store).detect()
    detectors = {f["detector"] for f in findings}
    assert "CROSS_CASE_SHARED_IDENTIFIER" in detectors
    assert "SPATIOTEMPORAL_COLOCATION" in detectors

    scorer = IsolationForestScorer()
    scores = scorer.score_vectors({
        "a": [1.0, 0.0, 1.0],
        "b": [1.1, 0.0, 1.0],
        "c": [0.9, 0.1, 1.0],
        "d": [1.0, 0.0, 1.1],
        "outlier": [50.0, 20.0, 9.0],
    })
    assert scores["outlier"] > scores["a"]


def test_anomalies_api_and_persistent_acknowledgement():
    import os
    os.environ["GRAPH_BACKEND"] = "memory"
    os.environ["SERVICE_AUTH_TOKEN"] = "graph-api-test-service-token-26189"
    from app.api.routes import store as route_store
    from app.core.config import get_settings
    from app.main import app

    get_settings.cache_clear()
    route_store.entities.clear()
    route_store.canonical_index.clear()
    route_store.case_entities.clear()
    route_store.relationships.clear()
    route_store.alerts.clear()
    route_store.anomaly_statuses.clear()

    client = TestClient(app)
    client.headers["X-Service-Token"] = os.environ["SERVICE_AUTH_TOKEN"]
    client.post("/api/v1/entities", json={"case_id": "ANOM-1", "entity_type": "PHONE", "value": "9123450000"})
    client.post("/api/v1/entities", json={"case_id": "ANOM-2", "entity_type": "PHONE", "value": "9123450000"})

    resp = client.get("/api/v1/anomalies/ANOM-1")
    assert resp.status_code == 200
    anomalies = resp.json()["anomalies"]
    assert len(anomalies) >= 1
    target_id = anomalies[0]["id"]
    assert anomalies[0]["status"] == "NEW"

    ack = client.post(f"/api/v1/anomalies/{target_id}/acknowledge")
    assert ack.status_code == 200
    assert ack.json()["anomaly"]["status"] == "ACKNOWLEDGED"

    resp_after = client.get("/api/v1/anomalies/ANOM-1")
    assert any(a["id"] == target_id and a["status"] == "ACKNOWLEDGED" for a in resp_after.json()["anomalies"])


def test_circular_alert_keeps_a_complete_representation_when_smaller_ring_shares_an_account():
    store = InMemoryGraphStore()
    accounts = [
        _add_ent(store, "CASE-RING", EntityType.BANK_ACCOUNT, str(100000000100 + index))
        for index in range(5)
    ]
    start = datetime(2026, 3, 6, 7, 30, tzinfo=UTC)
    _add_rel(store, "CASE-RING", accounts[0], accounts[1], "TRANSFERRED_TO", "early-out", start, amount="40000.00")
    _add_rel(store, "CASE-RING", accounts[1], accounts[0], "TRANSFERRED_TO", "early-return", start + timedelta(minutes=1), amount="40000.00")
    for index, sender in enumerate(accounts):
        _add_rel(
            store, "CASE-RING", sender, accounts[(index + 1) % 5], "TRANSFERRED_TO",
            f"ring-{index}", start + timedelta(minutes=10 + 9 * index),
            amount=str(78300 - index * 1450),
        )

    alerts = [alert for alert in AnomalyDetector(store).detect() if alert["detector"] == "TXN_CIRCULAR_FLOW"]
    assert "5-Node" in alerts[0]["title"]
    assert [ref["record_id"] for ref in alerts[0]["evidence_refs"]] == [f"ring-{index}" for index in range(5)]
    assert len(alerts) == 2


def test_same_day_tower_records_do_not_count_as_repeated_colocation():
    store = InMemoryGraphStore()
    left = _add_ent(store, "CASE-TOWER", EntityType.PHONE, "9900000101")
    right = _add_ent(store, "CASE-TOWER", EntityType.PHONE, "9900000102")
    location = _add_ent(store, "CASE-TOWER", EntityType.LOCATION, "TWR-TEST")
    start = datetime(2026, 3, 6, 7, 30, tzinfo=UTC)
    for index, entity in enumerate([left, right, left, right]):
        _add_rel(
            store, "CASE-TOWER", entity, location, "LOCATED_AT",
            f"same-day-{index}", start + timedelta(minutes=index * 2),
        )
    assert not any(
        finding["detector"] == "SPATIOTEMPORAL_COLOCATION"
        for finding in AnomalyDetector(store).detect()
    )
