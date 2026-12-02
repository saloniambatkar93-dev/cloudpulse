from fastapi import APIRouter, Depends, HTTPException, Query

from ..core.config import Settings, get_settings
from ..core.security import require_api_key
from ..services.jaeger import JaegerClient, service_edges, summarize_trace, trace_detail
from .deps import get_jaeger

router = APIRouter(prefix="/traces", tags=["traces"], dependencies=[Depends(require_api_key)])
LOOKBACK = "^(15m|1h|6h|24h|2d)$"
SERVICE = r"^[a-z0-9][a-z0-9-]{1,62}$"


@router.get("")
async def search_traces(service: str = Query(..., pattern=SERVICE), lookback: str = Query("1h", pattern=LOOKBACK),
                        min_duration_ms: int | None = Query(None, ge=0), only_errors: bool = False,
                        limit: int = Query(20, ge=1, le=100), jaeger: JaegerClient = Depends(get_jaeger),
                        settings: Settings = Depends(get_settings)):
    raw = await jaeger.find(service, lookback, limit, min_duration_ms)
    traces = [summarize_trace(t, settings.slow_trace_ms) for t in raw if t.get("spans")]
    if only_errors:
        traces = [t for t in traces if t["has_error"]]
    traces.sort(key=lambda t: t["start_time"], reverse=True)
    return {"count": len(traces), "traces": traces}


@router.get("/service-graph")
async def service_graph(service: str = Query(..., pattern=SERVICE), lookback: str = Query("1h", pattern=LOOKBACK),
                        jaeger: JaegerClient = Depends(get_jaeger)):
    raw = await jaeger.find(service, lookback, 100, None)
    return {"edges": service_edges(raw)}


@router.get("/{trace_id}")
async def get_trace(trace_id: str, jaeger: JaegerClient = Depends(get_jaeger),
                    settings: Settings = Depends(get_settings)):
    if not (len(trace_id) == 32 and all(c in "0123456789abcdef" for c in trace_id.lower())):
        raise HTTPException(status_code=422, detail="trace_id must be 32 hex characters")
    raw = await jaeger.get(trace_id)
    if raw is None:
        raise HTTPException(status_code=404, detail="trace not found")
    return trace_detail(raw, settings.slow_trace_ms)
