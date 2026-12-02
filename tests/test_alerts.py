from sqlalchemy import select

from app.alerts.engine import condition_met, evaluate_all
from app.models.db import Alert, AlertRule
from conftest import register


def test_condition_operators():
    assert condition_met(">", 81, 80) and not condition_met(">", 80, 80)
    assert condition_met(">=", 80, 80) and condition_met("<", 0, 1) and not condition_met("<=", 2, 1)


async def test_rule_crud_and_validation(client):
    r = await client.post("/alerts/rules", json={"name": "CPU high", "metric": "cpu", "operator": ">",
                                                  "threshold": 70, "severity": "warning"})
    assert r.status_code == 201
    rid = r.json()["id"]
    patched = await client.patch(f"/alerts/rules/{rid}", json={"threshold": 90})
    assert patched.json()["threshold"] == 90  # thresholds are configurable at runtime
    assert len((await client.get("/alerts/rules")).json()) == 1
    for bad in ({"name": "x", "metric": "disk", "operator": ">", "threshold": 1, "severity": "info"},
                {"name": "ok name", "metric": "cpu", "operator": "!=", "threshold": 1, "severity": "info"},
                {"name": "ok name", "metric": "cpu", "operator": ">", "threshold": -5, "severity": "info"},
                {"name": "ok name", "metric": "cpu", "operator": ">", "threshold": 5, "severity": "meh"}):
        assert (await client.post("/alerts/rules", json=bad)).status_code == 422
    assert (await client.delete(f"/alerts/rules/{rid}")).status_code == 204
    assert (await client.delete(f"/alerts/rules/{rid}")).status_code == 404


async def test_alert_lifecycle(client, prom, session_factory):
    await register(client)
    with session_factory() as db:
        db.add(AlertRule(name="High CPU usage", metric="cpu", operator=">", threshold=80, severity="warning"))
        db.add(AlertRule(name="Application unhealthy", metric="health", operator="<", threshold=1, severity="critical"))
        db.commit()

    prom.values["cpu"] = 95.0
    with session_factory() as db:
        assert await evaluate_all(db, prom) == 1  # fires
        assert await evaluate_all(db, prom) == 0  # no duplicate while still firing

    alerts = (await client.get("/alerts?status=firing")).json()
    assert len(alerts) == 1 and alerts[0]["severity"] == "warning" and "95.00%" in alerts[0]["message"]

    ack = await client.post(f"/alerts/{alerts[0]['id']}/acknowledge")
    assert ack.json()["acknowledged"] is True and ack.json()["acknowledged_at"] is not None

    prom.values["cpu"] = 20.0
    with session_factory() as db:
        assert await evaluate_all(db, prom) == 1  # resolves
    assert (await client.get("/alerts?status=firing")).json() == []
    assert len((await client.get("/alerts?status=resolved")).json()) == 1  # history kept

    prom.values["up"] = 0.0
    with session_factory() as db:
        await evaluate_all(db, prom)
        crit = db.scalars(select(Alert).where(Alert.severity == "critical")).all()
    assert len(crit) == 1 and "Health" in crit[0].message and crit[0].value == 0.0


async def test_no_data_does_not_fire(client, prom, session_factory):
    await register(client)
    with session_factory() as db:
        db.add(AlertRule(name="Error rate", metric="error_rate", operator=">", threshold=5, severity="critical"))
        db.commit()
    prom.values["error_rate"] = None  # e.g. no traffic yet
    with session_factory() as db:
        assert await evaluate_all(db, prom) == 0


async def test_rule_scoped_to_one_application(client, prom, session_factory):
    a = await register(client, "A App", "a-app")
    await register(client, "B App", "b-app")
    with session_factory() as db:
        db.add(AlertRule(name="CPU", metric="cpu", operator=">", threshold=50, severity="info", application_id=a["id"]))
        db.commit()
    prom.values["cpu"] = 99.0
    with session_factory() as db:
        assert await evaluate_all(db, prom) == 1


async def test_acknowledge_unknown_alert(client):
    assert (await client.post("/alerts/12345/acknowledge")).status_code == 404
