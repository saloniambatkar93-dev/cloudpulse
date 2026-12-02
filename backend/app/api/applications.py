import asyncio
import logging
import time

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..core.config import Settings, get_settings
from ..core.database import get_db
from ..core.security import require_api_key
from ..models.db import Alert, AlertRule, Application
from ..models.schemas import ApplicationCreate, ApplicationOut
from ..services.prometheus import RANGES, PrometheusClient
from ..services.targets import sync_targets
from .deps import get_prometheus

log = logging.getLogger("cloudpulse.applications")
router = APIRouter(prefix="/applications", tags=["applications"], dependencies=[Depends(require_api_key)])


def _status(up: float | None) -> str:
    if up is None:
        return "unknown"
    return "healthy" if up >= 1 else "unhealthy"


def _get_or_404(db: Session, app_id: int) -> Application:
    app = db.get(Application, app_id)
    if app is None:
        raise HTTPException(status_code=404, detail="application not found")
    return app


async def _live(prom: PrometheusClient, app: Application) -> dict:
    try:
        snap = await prom.snapshot(app.service_name)
    except httpx.HTTPError:
        snap = {}
    return {**ApplicationOut.model_validate(app).model_dump(mode="json"),
            "status": _status(snap.get("up")), "live": snap or None}


@router.post("/register", response_model=ApplicationOut, status_code=201)
def register(payload: ApplicationCreate, db: Session = Depends(get_db), settings: Settings = Depends(get_settings)):
    app = Application(name=payload.name, service_name=payload.service_name,
                      base_url=str(payload.base_url).rstrip("/"), description=payload.description)
    db.add(app)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="name or service_name already registered")
    sync_targets(db.scalars(select(Application)).all(), settings.prometheus_sd_file)
    log.info("registered application %s", app.service_name)
    return app


@router.get("")
async def list_applications(db: Session = Depends(get_db), prom: PrometheusClient = Depends(get_prometheus)):
    apps = db.scalars(select(Application).order_by(Application.id)).all()
    return await asyncio.gather(*(_live(prom, a) for a in apps))


@router.get("/{app_id}")
async def get_application(app_id: int, db: Session = Depends(get_db), prom: PrometheusClient = Depends(get_prometheus)):
    return await _live(prom, _get_or_404(db, app_id))


@router.get("/{app_id}/health")
async def application_health(app_id: int, db: Session = Depends(get_db), prom: PrometheusClient = Depends(get_prometheus)):
    """Two independent checks: a direct HTTP probe of the app's /health, and Prometheus `up`."""
    app = _get_or_404(db, app_id)
    probe = {"ok": False, "status_code": None, "latency_ms": None, "error": None}
    start = time.perf_counter()
    try:
        async with httpx.AsyncClient(timeout=5) as client:
            resp = await client.get(f"{app.base_url}/health")
        probe.update(ok=resp.status_code == 200, status_code=resp.status_code)
    except httpx.HTTPError as exc:
        probe["error"] = type(exc).__name__
    probe["latency_ms"] = round((time.perf_counter() - start) * 1000, 1)
    try:
        up = await prom.metric("up", [app.service_name])
    except httpx.HTTPError:
        up = None
    return {"application_id": app.id, "name": app.name,
            "status": "healthy" if probe["ok"] else "unhealthy",
            "http_probe": probe, "prometheus_up": None if up is None else bool(up >= 1)}


@router.get("/{app_id}/metrics")
async def application_metrics(app_id: int, range: str = Query("1h", pattern="^(15m|1h|6h|24h|7d)$"),
                              db: Session = Depends(get_db), prom: PrometheusClient = Depends(get_prometheus)):
    """Time series for charts (and historical analysis via the range parameter)."""
    assert range in RANGES
    app = _get_or_404(db, app_id)
    return await prom.series(app.service_name, range)


@router.delete("/{app_id}", status_code=204)
def delete_application(app_id: int, db: Session = Depends(get_db), settings: Settings = Depends(get_settings)):
    app = _get_or_404(db, app_id)
    db.execute(delete(Alert).where(Alert.application_id == app.id))
    db.execute(delete(AlertRule).where(AlertRule.application_id == app.id))
    db.delete(app)
    db.commit()
    sync_targets(db.scalars(select(Application)).all(), settings.prometheus_sd_file)
