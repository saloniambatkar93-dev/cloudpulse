import asyncio
import logging
import time
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest
from sqlalchemy import select

from .alerts.engine import run_evaluator
from .api import alerts, applications, dashboard, logs, traces
from .api.deps import get_prometheus
from .core.config import get_settings
from .core.database import SessionLocal, engine
from .core.logging import configure_logging
from .models.db import AlertRule, Application, Base
from .services.targets import sync_targets

configure_logging()
log = logging.getLogger("cloudpulse")
settings = get_settings()

API_REQUESTS = Counter("cloudpulse_api_requests_total", "CloudPulse API requests", ["method", "status"])
API_LATENCY = Histogram("cloudpulse_api_request_seconds", "CloudPulse API latency")


def seed_defaults(db) -> None:
    """Create default alert rules (thresholds come from settings) and optionally the demo apps."""
    if not db.scalar(select(AlertRule).limit(1)):
        s = settings
        for name, metric, op_, thr, sev in [
            ("High CPU usage", "cpu", ">", s.default_cpu_threshold, "warning"),
            ("High memory usage", "memory", ">", s.default_memory_threshold, "warning"),
            ("High error rate", "error_rate", ">", s.default_error_rate_threshold, "critical"),
            ("Slow responses", "response_time", ">", s.default_response_time_threshold, "warning"),
            ("Application unhealthy", "health", "<", 1, "critical"),
        ]:
            db.add(AlertRule(name=name, metric=metric, operator=op_, threshold=thr, severity=sev))
        db.commit()
    if settings.auto_register_demo and not db.scalar(select(Application).limit(1)):
        for name, svc, url in [("User Service", "user-service", settings.demo_user_url),
                               ("Order Service", "order-service", settings.demo_order_url),
                               ("Payment Service", "payment-service", settings.demo_payment_url)]:
            db.add(Application(name=name, service_name=svc, base_url=url, description="CloudPulse demo service"))
        db.commit()
    sync_targets(db.scalars(select(Application)).all(), settings.prometheus_sd_file)


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        seed_defaults(db)
    task = asyncio.create_task(run_evaluator(SessionLocal, get_prometheus(), settings.alert_eval_interval_seconds))
    yield
    task.cancel()


app = FastAPI(title="CloudPulse API", version="1.0.0", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins.split(","),
                   allow_methods=["*"], allow_headers=["*"])
for r in (applications.router, alerts.router, logs.router, traces.router, dashboard.router):
    app.include_router(r)


@app.middleware("http")
async def request_metrics(request: Request, call_next):
    start = time.perf_counter()
    response = await call_next(request)
    API_REQUESTS.labels(request.method, str(response.status_code)).inc()
    API_LATENCY.observe(time.perf_counter() - start)
    log.info("%s %s -> %s", request.method, request.url.path, response.status_code)
    return response


@app.exception_handler(httpx.HTTPError)
async def upstream_error(request: Request, exc: httpx.HTTPError):
    log.error("upstream failure on %s: %s", request.url.path, exc)
    return JSONResponse(status_code=502, content={"detail": "upstream observability backend unavailable"})


@app.exception_handler(Exception)
async def unhandled(request: Request, exc: Exception):
    log.exception("unhandled error on %s", request.url.path)
    return JSONResponse(status_code=500, content={"detail": "internal server error"})


@app.get("/health", tags=["health"])
def health():
    return {"status": "healthy", "service": "cloudpulse-backend"}


@app.get("/metrics", tags=["health"], include_in_schema=False)
def metrics():
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)
