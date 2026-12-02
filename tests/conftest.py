"""Shared fixtures. Prometheus / Loki / Jaeger are replaced by small fakes so the
backend's own logic can be tested without running the whole stack."""
import os

os.environ.setdefault("API_KEY", "test-key")
os.environ.setdefault("DATABASE_URL", "sqlite://")
os.environ["OTEL_SDK_DISABLED"] = "true"

import httpx
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.deps import get_jaeger, get_loki, get_prometheus
from app.core.database import get_db
from app.main import app
from app.models.db import Base

HEADERS = {"X-API-Key": "test-key"}


class FakeProm:
    """Returns configurable values; `values["cpu"] = 95` etc. Missing key -> None (no data)."""

    def __init__(self):
        self.values = {"up": 1.0, "cpu": 10.0, "memory": 20.0, "rps": 2.0, "total_requests": 100.0,
                       "active_requests": 1.0, "uptime": 60.0, "avg_response_time": 0.12,
                       "p95_response_time": 0.4, "error_rate": 1.0}

    async def metric(self, name, services):
        return self.values.get(name)

    async def snapshot(self, service):
        return {k: self.values.get(k) for k in self.values}

    async def series(self, service, range_key):
        pts = [{"t": 1000 + i * 15, "v": float(i)} for i in range(5)]
        return {"range": range_key, "step": 15,
                "series": {m: pts for m in ["cpu", "memory", "rps", "avg_response_time", "p95_response_time", "error_rate"]}}


class FakeLoki:
    def __init__(self):
        self.last_query = None

    async def query(self, logql, start, end, limit):
        self.last_query = logql
        return [{"timestamp": "2026-01-01T00:00:00+00:00", "ts_ns": 1, "service": "user-service",
                 "level": "ERROR", "message": "boom", "trace_id": "a" * 32, "span_id": "b" * 16}]


TRACE = {
    "traceID": "a" * 32,
    "processes": {"p1": {"serviceName": "order-service"}, "p2": {"serviceName": "payment-service"}},
    "spans": [
        {"traceID": "a" * 32, "spanID": "s1", "operationName": "POST /orders", "references": [],
         "startTime": 1_000_000, "duration": 2_500_000, "processID": "p1", "tags": []},
        {"traceID": "a" * 32, "spanID": "s2", "operationName": "POST /payments",
         "references": [{"refType": "CHILD_OF", "spanID": "s1"}],
         "startTime": 1_100_000, "duration": 2_000_000, "processID": "p2",
         "tags": [{"key": "http.status_code", "value": 502}]},
    ],
}


class FakeJaeger:
    async def services(self):
        return ["order-service", "payment-service"]

    async def find(self, service, lookback, limit, min_duration_ms):
        return [TRACE]

    async def get(self, trace_id):
        return TRACE if trace_id == "a" * 32 else None


@pytest.fixture
def prom():
    return FakeProm()


@pytest.fixture
def loki():
    return FakeLoki()


@pytest.fixture
def session_factory():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


@pytest.fixture
async def client(session_factory, prom, loki):
    def _db():
        db = session_factory()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _db
    app.dependency_overrides[get_prometheus] = lambda: prom
    app.dependency_overrides[get_loki] = lambda: loki
    app.dependency_overrides[get_jaeger] = lambda: FakeJaeger()
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test", headers=HEADERS) as c:
        yield c
    app.dependency_overrides.clear()


async def register(client, name="Demo App", svc="demo-app", url="http://127.0.0.1:9"):
    r = await client.post("/applications/register", json={"name": name, "service_name": svc, "base_url": url})
    assert r.status_code == 201, r.text
    return r.json()
