import time

import httpx

from conftest import register
from app.main import app


async def test_health_is_public_and_fast(client):
    start = time.perf_counter()
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as anon:
        r = await anon.get("/health")
    assert r.status_code == 200 and r.json()["status"] == "healthy"
    assert time.perf_counter() - start < 0.5  # API response-time check


async def test_backend_exposes_prometheus_metrics(client):
    await client.get("/health")
    r = await client.get("/metrics")
    assert r.status_code == 200
    assert "cloudpulse_api_requests_total" in r.text


async def test_auth_required(client):
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as anon:
        assert (await anon.get("/applications")).status_code == 401
        assert (await anon.get("/applications", headers={"X-API-Key": "wrong"})).status_code == 401


async def test_register_and_fetch_application(client):
    created = await register(client)
    assert created["service_name"] == "demo-app"
    listing = (await client.get("/applications")).json()
    assert len(listing) == 1 and listing[0]["status"] == "healthy"
    single = await client.get(f"/applications/{created['id']}")
    assert single.status_code == 200 and single.json()["live"]["cpu"] == 10.0


async def test_duplicate_registration_conflicts(client):
    await register(client)
    r = await client.post("/applications/register",
                          json={"name": "Other", "service_name": "demo-app", "base_url": "http://x:1"})
    assert r.status_code == 409


async def test_invalid_registration_rejected(client):
    bad = [
        {"name": "x", "service_name": "ok-name", "base_url": "http://a:1"},          # name too short
        {"name": "Good", "service_name": "Bad Name!", "base_url": "http://a:1"},     # bad slug
        {"name": "Good", "service_name": "good-name", "base_url": "not-a-url"},      # bad url
        {"name": "Good"},                                                           # missing fields
    ]
    for payload in bad:
        assert (await client.post("/applications/register", json=payload)).status_code == 422


async def test_unknown_application_404(client):
    assert (await client.get("/applications/999")).status_code == 404
    assert (await client.get("/applications/999/health")).status_code == 404


async def test_status_reflects_prometheus_up(client, prom):
    await register(client)
    prom.values["up"] = 0.0
    assert (await client.get("/applications")).json()[0]["status"] == "unhealthy"
    prom.values["up"] = None
    assert (await client.get("/applications")).json()[0]["status"] == "unknown"


async def test_application_health_probe_detects_down_app(client):
    app_ = await register(client, url="http://127.0.0.1:9")  # nothing listens on port 9
    r = (await client.get(f"/applications/{app_['id']}/health")).json()
    assert r["status"] == "unhealthy" and r["http_probe"]["ok"] is False


async def test_metrics_series_and_range_validation(client):
    app_ = await register(client)
    ok = await client.get(f"/applications/{app_['id']}/metrics?range=6h")
    assert ok.status_code == 200 and set(ok.json()["series"]) >= {"cpu", "memory", "rps", "p95_response_time", "error_rate"}
    assert (await client.get(f"/applications/{app_['id']}/metrics?range=99y")).status_code == 422


async def test_delete_application(client):
    app_ = await register(client)
    assert (await client.delete(f"/applications/{app_['id']}")).status_code == 204
    assert (await client.get("/applications")).json() == []


async def test_register_writes_prometheus_targets(client, tmp_path):
    from app.core.config import Settings, get_settings
    sd = tmp_path / "targets" / "registered.json"
    app.dependency_overrides[get_settings] = lambda: Settings(api_key="test-key", prometheus_sd_file=str(sd))
    await register(client, url="http://order-service:8002")
    import json
    data = json.loads(sd.read_text())
    assert data == [{"targets": ["order-service:8002"], "labels": {"service": "demo-app"}}]


async def test_dashboard_overview(client, prom):
    await register(client, "A App", "a-app")
    await register(client, "B App", "b-app")
    data = (await client.get("/dashboard/overview")).json()
    assert data["total_applications"] == 2 and data["healthy"] == 2 and data["unhealthy"] == 0
    assert data["total_requests"] == 100.0 and data["prometheus_reachable"] is True
    prom.values["up"] = 0.0
    assert (await client.get("/dashboard/overview")).json()["unhealthy"] == 2
