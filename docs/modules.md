# Module guide

| Path | Responsibility |
|---|---|
| `monitoring/cloudpulse_telemetry/` | One function, `setup_telemetry(app, name)`, that gives a service `/metrics`, `/health`, OTLP traces, OTLP logs and JSON logs with trace ids. All three sample services reuse it. |
| `services/*/app/main.py` | The demo business logic: user lookup, payment, order (which calls the other two). Failures and slowness are injected with `ERROR_RATE` / `SLOW_RATE`. |
| `backend/app/core/` | `config.py` (all settings from env), `security.py` (API-key check), `database.py` (SQLAlchemy engine), `logging.py` (JSON logs). |
| `backend/app/models/` | `db.py` = database tables (applications, alert_rules, alerts). `schemas.py` = request and response validation. |
| `backend/app/services/` | Clients that talk to Prometheus (PromQL), Loki (LogQL) and Jaeger, plus `targets.py`, which writes the Prometheus scrape-target file. |
| `backend/app/alerts/engine.py` | Evaluates every enabled rule against live PromQL results; fires, de-duplicates and resolves alerts. |
| `backend/app/api/` | One router per feature: applications, alerts, logs, traces, dashboard. |
| `frontend/src/pages/` | One React page per dashboard section. `api.ts` is the only file that calls the backend. |
| `prometheus/`, `loki/`, `otel-collector/`, `grafana/` | Configuration for each observability component. |
| `kubernetes/` | Manifests plus `deploy.sh` / `deploy.ps1`. |
| `tests/` | Pytest + HTTPX: API, alerts, logs/traces parsing, sample services, and static checks of infra files. |

## Why each design choice

* **Logs via OTLP, not Promtail.** Promtail's Docker socket discovery is awkward on Docker Desktop for Windows. Sending logs through the same OTLP pipeline as traces means trace ids are attached automatically.
* **`service` label comes from Prometheus, not the app.** Each process exposes metrics for itself only; Prometheus tags them with `service`. This keeps queries simple (`{service="order-service"}`).
* **Registering an app updates Prometheus.** The backend writes `registered.json` (file-based service discovery) into a volume Prometheus watches, so a new app is scraped within about 15 seconds without restarting anything.
* **API key stays out of the browser.** nginx (Docker) and the Vite dev proxy add the `X-API-Key` header.
