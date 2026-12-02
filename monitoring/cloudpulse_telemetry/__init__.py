"""CloudPulse telemetry helper.

One call -- ``setup_telemetry(app, "user-service")`` -- gives a FastAPI service:
  * Prometheus metrics at GET /metrics (requests, latency histogram, active
    requests, uptime, CPU %, memory %)
  * GET /health
  * OpenTelemetry traces (OTLP/HTTP -> OTel Collector -> Jaeger)
  * OpenTelemetry logs  (OTLP/HTTP -> OTel Collector -> Loki), plus JSON logs on stdout
    that carry trace_id / span_id for log <-> trace correlation.
"""
from .telemetry import setup_telemetry

__all__ = ["setup_telemetry"]
