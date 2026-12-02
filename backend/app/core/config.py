"""All configuration lives here and is read from environment variables / .env.
Alert thresholds are *defaults used to seed the database*; after that they are
edited through the /alerts/rules API, so nothing is hardcoded in the alert engine."""
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    api_key: str  # required: no default so a credential is never hardcoded
    database_url: str = "sqlite:///./cloudpulse.db"

    prometheus_url: str = "http://prometheus:9090"
    loki_url: str = "http://loki:3100"
    jaeger_url: str = "http://jaeger:16686"
    prometheus_sd_file: str | None = None  # file_sd JSON written on app registration

    alert_eval_interval_seconds: int = 30
    slow_trace_ms: int = 1000
    cors_origins: str = "http://localhost:3000,http://localhost:5173"

    default_cpu_threshold: float = 80.0
    default_memory_threshold: float = 85.0
    default_error_rate_threshold: float = 5.0
    default_response_time_threshold: float = 2.0

    auto_register_demo: bool = False
    demo_user_url: str = "http://user-service:8001"
    demo_order_url: str = "http://order-service:8002"
    demo_payment_url: str = "http://payment-service:8003"


@lru_cache
def get_settings() -> Settings:
    return Settings()
