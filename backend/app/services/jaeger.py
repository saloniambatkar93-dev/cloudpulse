"""Async client for the Jaeger query API (the same API the Jaeger UI uses)."""
from collections import Counter
from datetime import datetime, timezone

import httpx


def _is_error(span: dict) -> bool:
    return any(t.get("key") == "error" and t.get("value") in (True, "true") for t in span.get("tags", [])) or any(
        t.get("key") == "http.status_code" and int(t.get("value", 0)) >= 500 for t in span.get("tags", [])
    )


def summarize_trace(trace: dict, slow_ms: int) -> dict:
    spans = trace.get("spans", [])
    procs = trace.get("processes", {})
    svc = lambda s: procs.get(s["processID"], {}).get("serviceName", "unknown")  # noqa: E731
    start = min(s["startTime"] for s in spans)
    end = max(s["startTime"] + s["duration"] for s in spans)
    ids = {s["spanID"] for s in spans}
    roots = [s for s in spans if not any(r["spanID"] in ids for r in s.get("references", []))]
    root = min(roots or spans, key=lambda s: s["startTime"])
    duration_ms = round((end - start) / 1000, 2)
    return {
        "trace_id": trace["traceID"],
        "root_service": svc(root),
        "root_operation": root["operationName"],
        "start_time": datetime.fromtimestamp(start / 1e6, tz=timezone.utc).isoformat(),
        "duration_ms": duration_ms,
        "span_count": len(spans),
        "services": sorted({svc(s) for s in spans}),
        "has_error": any(_is_error(s) for s in spans),
        "is_slow": duration_ms >= slow_ms,
    }


def trace_detail(trace: dict, slow_ms: int) -> dict:
    summary = summarize_trace(trace, slow_ms)
    procs = trace.get("processes", {})
    t0 = min(s["startTime"] for s in trace["spans"])
    spans = []
    for s in sorted(trace["spans"], key=lambda s: s["startTime"]):
        parent = next((r["spanID"] for r in s.get("references", []) if r.get("refType") == "CHILD_OF"), None)
        spans.append(
            {
                "span_id": s["spanID"],
                "parent_span_id": parent,
                "service": procs.get(s["processID"], {}).get("serviceName", "unknown"),
                "operation": s["operationName"],
                "offset_ms": round((s["startTime"] - t0) / 1000, 2),
                "duration_ms": round(s["duration"] / 1000, 2),
                "has_error": _is_error(s),
            }
        )
    return {**summary, "spans": spans}


def service_edges(traces: list[dict]) -> list[dict]:
    """Count caller -> callee service pairs by following span parent references."""
    edges: Counter = Counter()
    for tr in traces:
        procs = tr.get("processes", {})
        by_id = {s["spanID"]: procs.get(s["processID"], {}).get("serviceName") for s in tr["spans"]}
        for s in tr["spans"]:
            child = by_id[s["spanID"]]
            for ref in s.get("references", []):
                parent = by_id.get(ref["spanID"])
                if parent and child and parent != child:
                    edges[(parent, child)] += 1
    return [{"source": a, "target": b, "calls": n} for (a, b), n in edges.most_common()]


class JaegerClient:
    def __init__(self, base_url: str, timeout: float = 10.0):
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout

    async def _get(self, path: str, params: dict | None = None) -> list[dict]:
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            resp = await client.get(f"{self.base_url}{path}", params=params)
            resp.raise_for_status()
            return resp.json().get("data") or []

    async def services(self) -> list[str]:
        return await self._get("/api/services")

    async def find(self, service: str, lookback: str, limit: int, min_duration_ms: int | None) -> list[dict]:
        params = {"service": service, "lookback": lookback, "limit": limit}
        if min_duration_ms:
            params["minDuration"] = f"{min_duration_ms}ms"
        return await self._get("/api/traces", params)

    async def get(self, trace_id: str) -> dict | None:
        data = await self._get(f"/api/traces/{trace_id}")
        return data[0] if data else None
