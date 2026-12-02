from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..core.database import get_db
from ..core.security import require_api_key
from ..models.db import Alert, AlertRule, Application
from ..models.schemas import AlertOut, AlertRuleCreate, AlertRuleOut, AlertRuleUpdate

router = APIRouter(tags=["alerts"], dependencies=[Depends(require_api_key)])


def to_out(a: Alert) -> AlertOut:
    return AlertOut(id=a.id, rule_id=a.rule_id, application_id=a.application_id,
                    application_name=a.application.name, severity=a.severity, message=a.message,
                    value=a.value, status=a.status, acknowledged=a.acknowledged,
                    acknowledged_at=a.acknowledged_at, created_at=a.created_at, resolved_at=a.resolved_at)


@router.get("/alerts", response_model=list[AlertOut])
def list_alerts(status: str | None = Query(None, pattern="^(firing|resolved)$"),
                severity: str | None = Query(None, pattern="^(info|warning|critical)$"),
                limit: int = Query(100, ge=1, le=500), db: Session = Depends(get_db)):
    q = select(Alert).order_by(Alert.created_at.desc()).limit(limit)
    if status:
        q = q.where(Alert.status == status)
    if severity:
        q = q.where(Alert.severity == severity)
    return [to_out(a) for a in db.scalars(q).all()]


@router.post("/alerts/{alert_id}/acknowledge", response_model=AlertOut)
def acknowledge(alert_id: int, db: Session = Depends(get_db)):
    alert = db.get(Alert, alert_id)
    if alert is None:
        raise HTTPException(status_code=404, detail="alert not found")
    if not alert.acknowledged:
        alert.acknowledged = True
        alert.acknowledged_at = datetime.now(timezone.utc)
        db.commit()
    return to_out(alert)


@router.get("/alerts/rules", response_model=list[AlertRuleOut])
def list_rules(db: Session = Depends(get_db)):
    return db.scalars(select(AlertRule).order_by(AlertRule.id)).all()


@router.post("/alerts/rules", response_model=AlertRuleOut, status_code=201)
def create_rule(payload: AlertRuleCreate, db: Session = Depends(get_db)):
    if payload.application_id is not None and db.get(Application, payload.application_id) is None:
        raise HTTPException(status_code=404, detail="application not found")
    rule = AlertRule(**payload.model_dump())
    db.add(rule)
    db.commit()
    return rule


@router.patch("/alerts/rules/{rule_id}", response_model=AlertRuleOut)
def update_rule(rule_id: int, payload: AlertRuleUpdate, db: Session = Depends(get_db)):
    rule = db.get(AlertRule, rule_id)
    if rule is None:
        raise HTTPException(status_code=404, detail="rule not found")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(rule, k, v)
    db.commit()
    return rule


@router.delete("/alerts/rules/{rule_id}", status_code=204)
def delete_rule(rule_id: int, db: Session = Depends(get_db)):
    rule = db.get(AlertRule, rule_id)
    if rule is None:
        raise HTTPException(status_code=404, detail="rule not found")
    for a in db.scalars(select(Alert).where(Alert.rule_id == rule_id)).all():
        db.delete(a)
    db.delete(rule)
    db.commit()
