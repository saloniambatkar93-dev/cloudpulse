import asyncio

import httpx
from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..core.database import get_db
from ..core.security import require_api_key
from ..models.db import Alert, Application
from ..services.prometheus import PrometheusClient
from .alerts import to_out
from .deps import get_prometheus

router = APIRouter(prefix="/dashboard", tags=["dashboard"], dependencies=[Depends(require_api_key)])


@router.get("/overview")
async def overview(db: Session = Depends(get_db), prom: PrometheusClient = Depends(get_prometheus)):
    apps = db.scalars(select(Application)).all()
    firing = db.scalar(select(func.count()).select_from(Alert).where(Alert.status == "firing")) or 0
    recent = [to_out(a).model_dump(mode="json")
              for a in db.scalars(select(Alert).order_by(Alert.created_at.desc()).limit(5)).all()]
    result = {"total_applications": len(apps), "healthy": 0, "unhealthy": 0, "unknown": 0,
              "total_requests": None, "avg_response_time": None, "error_rate": None,
              "active_alerts": firing, "recent_alerts": recent, "prometheus_reachable": True}
    if not apps:
        return result
    names = [a.service_name for a in apps]
    try:
        ups = await asyncio.gather(*(prom.metric("up", [n]) for n in names))
        total, avg, err = await asyncio.gather(
            prom.metric("total_requests", names), prom.metric("avg_response_time", names), prom.metric("error_rate", names))
    except httpx.HTTPError:
        result.update(prometheus_reachable=False, unknown=len(apps))
        return result
    for up in ups:
        key = "unknown" if up is None else ("healthy" if up >= 1 else "unhealthy")
        result[key] += 1
    result.update(total_requests=total, avg_response_time=avg, error_rate=err)
    return result
