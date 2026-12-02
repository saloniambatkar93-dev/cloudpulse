from app.services.jaeger import service_edges, summarize_trace
from app.services.loki import build_logql, parse_streams
from conftest import TRACE


def test_logql_building():
    assert build_logql("user-service", "all", None) == '{service_name="user-service"}'
    assert "severity_text" in build_logql(None, "error", None)
    assert '|= "time\\"out"' in build_logql("a-b", "warning", 'time"out')


def test_parse_loki_streams_extracts_level_and_trace_context():
    payload = {"data": {"result": [
        {"stream": {"service_name": "payment-service", "severity_text": "WARN", "trace_id": "t" * 32, "span_id": "s" * 16},
         "values": [["1700000000000000000", "gateway slow"], ["1700000001000000000", "gateway slower"]]},
        {"stream": {"service_name": "user-service", "severity_text": "ERROR"}, "values": [["1700000002000000000", "db down"]]},
    ]}}
    entries = parse_streams(payload)
    assert [e["message"] for e in entries] == ["db down", "gateway slower", "gateway slow"]  # newest first
    assert entries[1]["level"] == "WARNING" and entries[1]["trace_id"] == "t" * 32
    assert entries[0]["trace_id"] is None


async def test_logs_endpoint(client, loki):
    r = await client.get("/logs?application=user-service&level=error&search=boom")
    body = r.json()
    assert r.status_code == 200 and body["count"] == 1 and body["entries"][0]["trace_id"] == "a" * 32
    assert 'service_name="user-service"' in loki.last_query and 'boom' in loki.last_query


async def test_logs_invalid_params(client):
    assert (await client.get("/logs?level=fatal")).status_code == 422
    assert (await client.get("/logs?application=Bad Name")).status_code == 422
    assert (await client.get("/logs?limit=99999")).status_code == 422


def test_trace_summary_flags_slow_and_error():
    s = summarize_trace(TRACE, slow_ms=1000)
    assert s["duration_ms"] == 2500.0 and s["is_slow"] and s["has_error"]
    assert s["root_service"] == "order-service" and s["services"] == ["order-service", "payment-service"]
    assert not summarize_trace(TRACE, slow_ms=5000)["is_slow"]


def test_service_edges():
    assert service_edges([TRACE]) == [{"source": "order-service", "target": "payment-service", "calls": 1}]


async def test_trace_endpoints(client):
    search = (await client.get("/traces?service=order-service&only_errors=true")).json()
    assert search["count"] == 1 and search["traces"][0]["trace_id"] == "a" * 32
    detail = (await client.get(f"/traces/{'a' * 32}")).json()
    assert [s["service"] for s in detail["spans"]] == ["order-service", "payment-service"]
    assert detail["spans"][1]["parent_span_id"] == "s1" and detail["spans"][1]["offset_ms"] == 100.0
    graph = (await client.get("/traces/service-graph?service=order-service")).json()
    assert graph["edges"][0]["target"] == "payment-service"


async def test_trace_invalid_requests(client):
    assert (await client.get("/traces")).status_code == 422                       # service required
    assert (await client.get("/traces/not-hex")).status_code == 422
    assert (await client.get(f"/traces/{'b' * 32}")).status_code == 404
