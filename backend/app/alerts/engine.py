"""Alert evaluation. Rules live in the database (thresholds configurable via API).
Every N seconds each enabled rule is checked per application against live PromQL results."""
import asyncio
import logging
import operator as op
from datetime import datetime, timezone

from prometheus_client import Counter
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models.db import Alert, AlertRule, Application
from ..services.prometheus import PrometheusClient

log = logging.getLogger("cloudpulse.alerts")
ALERTS_FIRED = Counter("cloudpulse_alerts_fired_total", "Alerts fired by the engine", ["severity"])

OPERATORS = {">": op.gt, ">=": op.ge, "<": op.lt, "<=": op.le}
# rule metric -> PromQL key in services/prometheus.py
METRIC_KEYS = {"cpu": "cpu", "memory": "memory", "error_rate": "error_rate", "response_time": "p95_response_time", "health": "up"}
LABELS = {
    "cpu": ("CPU usage", "%"),
    "memory": ("Memory usage", "%"),
    "error_rate": ("HTTP error rate", "%"),
    "response_time": ("p95 response time", "s"),
    "health": ("Health (1=up, 0=down)", ""),
}


def condition_met(operator: str, value: float, threshold: float) -> bool:
    return OPERATORS[operator](value, threshold)


def build_message(rule: AlertRule, app: Application, value: float) -> str:
    label, unit = LABELS[rule.metric]
    return f"{app.name}: {label} is {value:.2f}{unit} (rule: {rule.operator} {rule.threshold:g}{unit})"


def process_value(db: Session, rule: AlertRule, app: Application, value: float | None) -> str | None:
    """Apply one measurement to the alert state. Returns 'fired', 'resolved' or None."""
    if value is None:  # no data (e.g. no traffic yet): leave state unchanged
        return None
    firing = db.scalar(
        select(Alert).where(Alert.rule_id == rule.id, Alert.application_id == app.id, Alert.status == "firing")
    )
    met = condition_met(rule.operator, value, rule.threshold)
    if met and firing is None:
        db.add(Alert(rule_id=rule.id, application_id=app.id, severity=rule.severity,
                     message=build_message(rule, app, value), value=value))
        db.commit()
        ALERTS_FIRED.labels(rule.severity).inc()
        log.warning("alert fired: %s", build_message(rule, app, value))
        return "fired"
    if met and firing is not None:
        firing.value = value
        firing.message = build_message(rule, app, value)
        db.commit()
    if not met and firing is not None:
        firing.status = "resolved"
        firing.resolved_at = datetime.now(timezone.utc)
        db.commit()
        log.info("alert resolved: %s", firing.message)
        return "resolved"
    return None


async def evaluate_all(db: Session, prom: PrometheusClient) -> int:
    rules = db.scalars(select(AlertRule).where(AlertRule.enabled.is_(True))).all()
    apps = {a.id: a for a in db.scalars(select(Application)).all()}
    changes = 0
    for rule in rules:
        targets = [apps[rule.application_id]] if rule.application_id in apps else (
            list(apps.values()) if rule.application_id is None else []
        )
        for app in targets:
            value = await prom.metric(METRIC_KEYS[rule.metric], [app.service_name])
            if process_value(db, rule, app, value):
                changes += 1
    return changes


async def run_evaluator(session_factory, prom: PrometheusClient, interval: int) -> None:
    log.info("alert evaluator started (every %ss)", interval)
    while True:
        try:
            with session_factory() as db:
                await evaluate_all(db, prom)
        except asyncio.CancelledError:
            raise
        except Exception:  # keep the loop alive if Prometheus is briefly down
            log.exception("alert evaluation failed")
        await asyncio.sleep(interval)
