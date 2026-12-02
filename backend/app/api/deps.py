from functools import lru_cache

from ..core.config import get_settings
from ..services.jaeger import JaegerClient
from ..services.loki import LokiClient
from ..services.prometheus import PrometheusClient


@lru_cache
def get_prometheus() -> PrometheusClient:
    return PrometheusClient(get_settings().prometheus_url)


@lru_cache
def get_loki() -> LokiClient:
    return LokiClient(get_settings().loki_url)


@lru_cache
def get_jaeger() -> JaegerClient:
    return JaegerClient(get_settings().jaeger_url)
