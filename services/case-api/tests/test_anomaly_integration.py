from datetime import UTC, datetime, timedelta

from sqlalchemy import text

from app.schemas.dashboard import ConnectionAlert
from app.services import anomaly_scan


def test_atomic_scan_visibility_replay_and_ack(database):
    with database.begin() as conn:
        conn.execute(
            text("""INSERT INTO cases(id,case_number,title,description,owner_id)
            VALUES ('fixture','fixture','Synthetic example','fictional','test-admin')""")
        )
        for i in range(5):
            conn.execute(
                text("""INSERT INTO cdr_records VALUES(:ref,'fixture','masked caller','receiver',
                :at,30,'tower','device')"""),
                {"ref": f"CDR-{i:06}", "at": datetime(2026, 1, 1, tzinfo=UTC) + timedelta(minutes=i)},
            )
    anomaly_scan.scan(["fixture"], "test-admin")
    visible = anomaly_scan.visible({"fixture"})
    burst = ConnectionAlert.model_validate(next(r for r in visible if r["detector"] == "call_burst"))
    assert len(burst.evidence_refs) == 5 and "masked caller" not in burst.model_dump_json()
    assert anomaly_scan.visible({"other"}) == []
    anomaly_scan.acknowledge(burst, "test-admin")
    anomaly_scan.scan(["fixture"], "test-admin")
    assert [r["status"] for r in anomaly_scan.visible({"fixture"}) if r["id"] == burst.id] == ["ACKNOWLEDGED"]
    with database.connect() as conn:
        events = (
            conn.execute(
                text("SELECT event->>'action' FROM audit_outbox WHERE event->>'record_id'=:id"), {"id": burst.id}
            )
            .scalars()
            .all()
        )
    assert sorted(events) == ["ALERT_ACKNOWLEDGED", "ALERT_ACK_REQUESTED", "ANOMALY_ALERT_CREATED"]
