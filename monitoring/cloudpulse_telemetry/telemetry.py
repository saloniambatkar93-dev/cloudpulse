import json
import logging
import os
import sys
import time

import psutil
from fastapi import FastAPI, Request, Response
from opentelemetry import trace
from opentelemetry._logs import set_logger_provider
from opentelemetry.exporter.otlp.proto.http._log_exporter import OTLPLogExporter
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from opentelemetry.instrumentation.httpx import HTTPXClientInstrumentor
from opentelemetry.sdk._logs import LoggerProvider, LoggingHandler
from opentelemetry.sdk._logs.export import BatchLogRecordProcessor
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from prometheus_client import (
    CONTENT_TYPE_LATEST,
    CollectorRegistry,
    Counter,
    Gauge,
    Histogram,
    generate_latest,
)

_START = time.time()
_PROCESS = psutil.Process()
_PROCESS.cpu_percent(interval=None)  # prime the counter; first call always returns 0.0


# --------------------------------------------------------------------------- logging
class JsonFormatter(logging.Formatter):
    """One JSON object per line, including trace context when a span is active."""

    def __init__(self, service_name: str):
        super().__init__()
        self.service_name = service_name

    def format(self, record: logging.LogRecord) -> str:
        ctx = trace.get_current_span().get_span_context()
        payload = {
            "timestamp": self.formatTime(record, "%Y-%m-%dT%H:%M:%S"),
            "level": record.levelname,
            "service": self.service_name,
            "logger": record.name,
            "message": record.getMessage(),
        }
        if ctx.is_valid:
            payload["trace_id"] = format(ctx.trace_id, "032x")
            payload["span_id"] = format(ctx.span_id, "016x")
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload)


def _memory_limit_bytes() -> int:
    """Container memory limit if one exists (cgroup), otherwise total host memory."""
    total = psutil.virtual_memory().total
    for path in ("/sys/fs/cgroup/memory.max", "/sys/fs/cgroup/memory/memory.limit_in_bytes"):
        try:
            raw = open(path).read().strip()
            if raw != "max" and int(raw) < total:
                return int(raw)
        except (OSError, ValueError):
            continue
    return total


def _setup_logging(service_name: str, resource: Resource, otlp_base: str | None) -> None:
    root = logging.getLogger()
    root.setLevel(os.getenv("LOG_LEVEL", "INFO").upper())
    for h in list(root.handlers):
        root.removeHandler(h)

    stdout = logging.StreamHandler(sys.stdout)
    stdout.setFormatter(JsonFormatter(service_name))
    root.addHandler(stdout)

    if otlp_base:
        provider = LoggerProvider(resource=resource)
        provider.add_log_record_processor(
            BatchLogRecordProcessor(OTLPLogExporter(endpoint=f"{otlp_base}/v1/logs"))
        )
        set_logger_provider(provider)
        root.addHandler(LoggingHandler(level=logging.INFO, logger_provider=provider))


# --------------------------------------------------------------------------- tracing
def _setup_tracing(resource: Resource, otlp_base: str | None) -> None:
    provider = TracerProvider(resource=resource)
    if otlp_base:
        provider.add_span_processor(
            BatchSpanProcessor(OTLPSpanExporter(endpoint=f"{otlp_base}/v1/traces"))
        )
    # set_tracer_provider only works once per process; ignore repeat calls (tests).
    trace.set_tracer_provider(provider)


# --------------------------------------------------------------------------- main entry
def setup_telemetry(app: FastAPI, service_name: str, version: str = "1.0.0") -> CollectorRegistry:
    disabled = os.getenv("OTEL_SDK_DISABLED", "false").lower() == "true"
    otlp_base = None if disabled else os.getenv(
        "OTEL_EXPORTER_OTLP_ENDPOINT", "http://otel-collector:4318"
    ).rstrip("/")

    resource = Resource.create({"service.name": service_name, "service.version": version})
    _setup_logging(service_name, resource, otlp_base)
    if not disabled:
        _setup_tracing(resource, otlp_base)
    FastAPIInstrumentor.instrument_app(app, excluded_urls="/metrics,/health", exclude_spans=["receive", "send"])
    HTTPXClientInstrumentor().instrument()

    # --- Prometheus metrics (one registry per app so tests can create many apps)
    registry = CollectorRegistry()
    requests_total = Counter(
        "http_requests_total", "Total HTTP requests", ["method", "path", "status"], registry=registry
    )
    duration = Histogram(
        "http_request_duration_seconds",
        "HTTP request latency in seconds",
        ["method", "path"],
        buckets=(0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2, 5, 10),
        registry=registry,
    )
    active = Gauge("http_active_requests", "Requests currently in flight", registry=registry)
    Gauge("app_uptime_seconds", "Seconds since the service started", registry=registry).set_function(
        lambda: time.time() - _START
    )
    Gauge("app_cpu_usage_percent", "Process CPU usage (percent of one core)", registry=registry).set_function(
        lambda: _PROCESS.cpu_percent(interval=None)
    )
    limit = _memory_limit_bytes()
    Gauge("app_memory_usage_bytes", "Process resident memory in bytes", registry=registry).set_function(
        lambda: _PROCESS.memory_info().rss
    )
    Gauge("app_memory_usage_percent", "Process memory as percent of container limit", registry=registry).set_function(
        lambda: _PROCESS.memory_info().rss / limit * 100
    )

    @app.middleware("http")
    async def metrics_middleware(request: Request, call_next):
        if request.url.path == "/metrics":
            return await call_next(request)
        active.inc()
        start = time.perf_counter()
        status = 500
        try:
            response = await call_next(request)
            status = response.status_code
            return response
        finally:
            route = request.scope.get("route")
            path = getattr(route, "path", "unmatched")
            elapsed = time.perf_counter() - start
            requests_total.labels(request.method, path, str(status)).inc()
            duration.labels(request.method, path).observe(elapsed)
            active.dec()

    @app.get("/metrics", include_in_schema=False)
    def metrics() -> Response:
        return Response(generate_latest(registry), media_type=CONTENT_TYPE_LATEST)

    @app.get("/health", tags=["health"])
    def health() -> dict:
        return {"status": "healthy", "service": service_name, "uptime_seconds": round(time.time() - _START, 1)}

    app.state.metrics_registry = registry
    logging.getLogger(service_name).info("telemetry initialised (otlp=%s)", otlp_base or "disabled")
    return registry
