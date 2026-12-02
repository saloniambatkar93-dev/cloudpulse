"""Thin async client for the Prometheus HTTP API plus the PromQL used by CloudPulse."""
import asyncio
import math
import time

import httpx

# {sel} is a label selector such as  service="user-service"  or  service=~"a|b"
QUERIES = {
    "up": 'min(up{{{sel}}})',
    "cpu": 'avg(app_cpu_usage_percent{{{sel}}})',
    "memory": 'avg(app_memory_usage_percent{{{sel}}})',
    "rps": 'sum(rate(http_requests_total{{{sel}}}[1m]))',
    "total_requests": 'sum(http_requests_total{{{sel}}})',
    "active_requests": 'sum(http_active_requests{{{sel}}})',
    "uptime": 'max(app_uptime_seconds{{{sel}}})',
    "avg_response_time": (
        'sum(rate(http_request_duration_seconds_sum{{{sel}}}[5m])) / '
        'sum(rate(http_request_duration_seconds_count{{{sel}}}[5m]))'
    ),
    "p95_response_time": (
        'histogram_quantile(0.95, sum by (le) (rate(http_request_duration_seconds_bucket{{{sel}}}[5m])))'
    ),
    "error_rate": (
        '100 * (sum(rate(http_requests_total{{{sel},status=~"5.."}}[5m])) or vector(0)) / '
        'sum(rate(http_requests_total{{{sel}}}[5m]))'
    ),
}
SERIES_METRICS = ["cpu", "memory", "rps", "avg_response_time", "p95_response_time", "error_rate"]
RANGES = {"15m": 900, "1h": 3600, "6h": 21600, "24h": 86400, "7d": 604800}


def selector(services: list[str]) -> str:
    if len(services) == 1:
        return f'service="{services[0]}"'
    return 'service=~"{}"'.format("|".join(services))


def build_query(metric: str, services: list[str]) -> str:
    return QUERIES[metric].format(sel=selector(services))


def _num(raw) -> float | None:
    try:
        v = float(raw)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(v) or math.isinf(v) else v


class PrometheusClient:
    def __init__(self, base_url: str, timeout: float = 10.0):
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout

    async def _get(self, path: str, params: dict) -> dict:
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            resp = await client.get(f"{self.base_url}{path}", params=params)
            resp.raise_for_status()
            body = resp.json()
        if body.get("status") != "success":
            raise httpx.HTTPError(f"prometheus error: {body.get('error')}")
        return body["data"]

    async def instant(self, promql: str) -> float | None:
        data = await self._get("/api/v1/query", {"query": promql})
        result = data.get("result", [])
        return _num(result[0]["value"][1]) if result else None

    async def range(self, promql: str, seconds: int, step: int) -> list[dict]:
        end = time.time()
        data = await self._get(
            "/api/v1/query_range",
            {"query": promql, "start": end - seconds, "end": end, "step": step},
        )
        result = data.get("result", [])
        if not result:
            return []
        return [{"t": int(ts), "v": _num(v)} for ts, v in result[0]["values"]]

    # ---- higher level helpers used by the API and the alert engine
    async def metric(self, name: str, services: list[str]) -> float | None:
        return await self.instant(build_query(name, services))

    async def snapshot(self, service: str) -> dict:
        names = list(QUERIES)
        values = await asyncio.gather(*(self.metric(n, [service]) for n in names))
        return dict(zip(names, values))

    async def series(self, service: str, range_key: str) -> dict:
        seconds = RANGES[range_key]
        step = max(15, seconds // 120)
        values = await asyncio.gather(
            *(self.range(build_query(m, [service]), seconds, step) for m in SERIES_METRICS)
        )
        return {"range": range_key, "step": step, "series": dict(zip(SERIES_METRICS, values))}
