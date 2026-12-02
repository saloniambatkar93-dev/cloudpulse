"""Async client for Loki's query_range API. Logs arrive from services via OTLP -> OTel Collector -> Loki,
so the service name is the `service_name` label and level/trace ids are structured metadata."""
import time
from datetime import datetime, timezone

import httpx

LEVEL_FILTERS = {
    "error": '| severity_text=~"(?i)error|fatal|critical"',
    "warning": '| severity_text=~"(?i)warn.*"',
}


def build_logql(service: str | None, level: str, search: str | None) -> str:
    sel = f'{{service_name="{service}"}}' if service else '{service_name=~".+"}'
    q = sel
    if level in LEVEL_FILTERS:
        q += f" {LEVEL_FILTERS[level]}"
    if search:
        escaped = search.replace("\\", "\\\\").replace('"', '\\"')
        q += f' |= "{escaped}"'
    return q


def parse_streams(data: dict) -> list[dict]:
    entries = []
    for stream in data.get("data", {}).get("result", []):
        labels = stream.get("stream", {})
        level = (labels.get("severity_text") or labels.get("detected_level") or "INFO").upper()
        if level.startswith("WARN"):
            level = "WARNING"
        for ts_ns, line, *_ in stream.get("values", []):
            entries.append(
                {
                    "timestamp": datetime.fromtimestamp(int(ts_ns) / 1e9, tz=timezone.utc).isoformat(),
                    "ts_ns": int(ts_ns),
                    "service": labels.get("service_name", "unknown"),
                    "level": level,
                    "message": line,
                    "trace_id": labels.get("trace_id") or None,
                    "span_id": labels.get("span_id") or None,
                }
            )
    entries.sort(key=lambda e: e["ts_ns"], reverse=True)
    return entries


class LokiClient:
    def __init__(self, base_url: str, timeout: float = 10.0):
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout

    async def query(self, logql: str, start: datetime | None, end: datetime | None, limit: int) -> list[dict]:
        now = time.time()
        start_ns = int((start.timestamp() if start else now - 3600) * 1e9)
        end_ns = int((end.timestamp() if end else now) * 1e9)
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            resp = await client.get(
                f"{self.base_url}/loki/api/v1/query_range",
                params={"query": logql, "start": start_ns, "end": end_ns, "limit": limit, "direction": "backward"},
            )
            resp.raise_for_status()
        return parse_streams(resp.json())[:limit]
