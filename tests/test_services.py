"""Tests the three sample services over real ASGI calls, including the order -> user -> payment chain."""
import importlib.util
import os
import pathlib

import httpx
import pytest

os.environ["OTEL_SDK_DISABLED"] = "true"
REAL_CLIENT = httpx.AsyncClient  # captured before any monkeypatching/instrumentation
ROOT = pathlib.Path(__file__).resolve().parents[1] / "services"


def load(name: str):
    spec = importlib.util.spec_from_file_location(f"{name}_main", ROOT / name / "app" / "main.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="module")
def mods():
    return {n: load(n) for n in ("user-service", "payment-service", "order-service")}


@pytest.fixture
def stable(mods, monkeypatch):
    """Turn off random failures/slowness so assertions are deterministic."""
    for m in ("user-service", "payment-service"):
        monkeypatch.setattr(mods[m], "ERROR_RATE", 0.0)
        monkeypatch.setattr(mods[m], "SLOW_RATE", 0.0)
    apps = {"user-service": mods["user-service"].app, "payment-service": mods["payment-service"].app}

    async def route(request: httpx.Request) -> httpx.Response:
        return await httpx.ASGITransport(app=apps[request.url.host]).handle_async_request(request)

    monkeypatch.setattr(mods["order-service"].httpx, "AsyncClient",
                        lambda **kw: REAL_CLIENT(transport=httpx.MockTransport(route), **kw))
    return mods


def client_for(app):
    return REAL_CLIENT(transport=httpx.ASGITransport(app=app), base_url="http://svc")


@pytest.mark.parametrize("name", ["user-service", "payment-service", "order-service"])
async def test_health_and_metrics_endpoints(mods, name):
    async with client_for(mods[name].app) as c:
        h = await c.get("/health")
        assert h.status_code == 200 and h.json()["service"] == name
        text = (await c.get("/metrics")).text
    for metric in ("http_requests_total", "http_request_duration_seconds_bucket", "http_active_requests",
                   "app_uptime_seconds", "app_cpu_usage_percent", "app_memory_usage_percent"):
        assert metric in text


async def test_order_flow_success_and_metrics_count(stable):
    async with client_for(stable["order-service"].app) as c:
        r = await c.post("/orders", json={"user_id": 5, "item": "book", "amount": 20})
        assert r.status_code == 201 and r.json()["status"] == "confirmed" and r.json()["payment_id"]
        metrics = (await c.get("/metrics")).text
    assert 'http_requests_total{method="POST",path="/orders",status="201"} 1.0' in metrics


async def test_order_unknown_user_is_rejected(stable):
    async with client_for(stable["order-service"].app) as c:
        r = await c.post("/orders", json={"user_id": 99999, "item": "x", "amount": 5})
    assert r.status_code == 400


async def test_payment_over_limit_declined(stable):
    async with client_for(stable["order-service"].app) as c:
        r = await c.post("/orders", json={"user_id": 1, "item": "car", "amount": 50000})
    assert r.status_code == 402


async def test_simulated_payment_failure_surfaces_as_502(stable, monkeypatch):
    monkeypatch.setattr(stable["payment-service"], "ERROR_RATE", 1.0)
    async with client_for(stable["order-service"].app) as c:
        r = await c.post("/orders", json={"user_id": 1, "item": "x", "amount": 5})
        assert r.status_code == 502
        assert 'status="502"' in (await c.get("/metrics")).text


async def test_invalid_order_payload(stable):
    async with client_for(stable["order-service"].app) as c:
        assert (await c.post("/orders", json={"user_id": 1, "item": "", "amount": -1})).status_code == 422
        assert (await c.get("/orders/nope")).status_code == 404


async def test_json_log_contains_trace_context(mods, monkeypatch):
    """With a real span active, the JSON formatter must attach trace_id/span_id."""
    import json
    import logging

    monkeypatch.delenv("OTEL_SDK_DISABLED", raising=False)  # need real (recording) spans here
    from opentelemetry.sdk.trace import TracerProvider

    from cloudpulse_telemetry.telemetry import JsonFormatter

    tracer = TracerProvider().get_tracer("t")
    rec = logging.LogRecord("x", logging.ERROR, __file__, 1, "failed", None, None)
    with tracer.start_as_current_span("op"):
        out = json.loads(JsonFormatter("svc").format(rec))
    assert len(out["trace_id"]) == 32 and len(out["span_id"]) == 16 and out["level"] == "ERROR"
