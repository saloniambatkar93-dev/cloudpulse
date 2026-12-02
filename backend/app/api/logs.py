from datetime import datetime

from fastapi import APIRouter, Depends, Query

from ..core.security import require_api_key
from ..services.loki import LokiClient, build_logql
from .deps import get_loki

router = APIRouter(tags=["logs"], dependencies=[Depends(require_api_key)])


@router.get("/logs")
async def get_logs(application: str | None = Query(None, pattern=r"^[a-z0-9][a-z0-9-]{1,62}$", description="service_name"),
                   level: str = Query("all", pattern="^(all|error|warning)$"),
                   search: str | None = Query(None, max_length=200),
                   start: datetime | None = None, end: datetime | None = None,
                   limit: int = Query(100, ge=1, le=1000), loki: LokiClient = Depends(get_loki)):
    logql = build_logql(application, level, search)
    entries = await loki.query(logql, start, end, limit)
    for e in entries:
        e.pop("ts_ns", None)
    return {"query": logql, "count": len(entries), "entries": entries}
