# CloudPulse: Cloud-Native Observability and Application Performance Monitoring Platform

CloudPulse is a centralized dashboard that shows the health, performance, logs and request traces of several applications in one place. It is built from open standards (OpenTelemetry, Prometheus, Loki, Jaeger, Grafana) with a FastAPI backend and a React dashboard on top.

## 1. Problem statement

When a system is split into several services, a single user request touches many processes. When something fails, developers have to open separate tools for metrics, logs and traces and manually connect them. Failures are found late, and finding the slow or broken service takes a long time.

## 2. Objectives

* Collect **metrics**, **logs** and **traces** from many applications into one platform.
* Detect failures, high resource use, high error rates and slow responses automatically, with configurable alert rules.
* Let a developer jump from an error log to the exact distributed trace that produced it.
* Run locally with Docker Compose and on Kubernetes (Minikube) with minimal infrastructure.

## 3. Existing system limitations

* Metrics, logs and traces usually live in three separate tools with three separate UIs.
* Alert thresholds are often hard-coded in config files and need a redeploy to change.
* Logs and traces are rarely linked, so correlating them is manual.
* Full commercial APM suites are costly and heavy for small teams and students.

## 4. Proposed solution

Services emit telemetry through one small shared package. Prometheus scrapes metrics; an OpenTelemetry Collector receives traces and logs and forwards them to Jaeger and Loki. The CloudPulse backend queries all three through their HTTP APIs, stores application registrations and alert rules in PostgreSQL, evaluates alert rules on a schedule, and serves everything to a React dashboard. Grafana is provisioned as a second, more detailed view.

## 5. Research and technical gap

Each signal has a mature open-source tool, but they are not integrated out of the box. CloudPulse's contribution is the integration layer: (1) trace ids written into every log line so logs link to traces; (2) runtime-configurable alert rules stored in a database instead of config files; (3) self-service application registration that automatically updates Prometheus scrape targets; (4) a single API that hides three query languages (PromQL, LogQL, Jaeger API) from the frontend.

## 6. System architecture

```mermaid
flowchart LR
  subgraph Apps["Monitored applications"]
    U[user-service] 
    O[order-service]
    P[payment-service]
  end
  C[OTel Collector] --> J[(Jaeger)]
  C --> L[(Loki)]
  PR[(Prometheus)] -- scrapes --> Apps
  Apps -- "OTLP traces + logs" --> C
  B[FastAPI backend] --> DB[(PostgreSQL)]
  B --> PR
  B --> L
  B --> J
  F[React dashboard] --> B
  G[Grafana] --> PR
  G --> L
  G --> J
```

More diagrams (metrics, logging, tracing workflows and Kubernetes deployment) are in [docs/diagrams.md](docs/diagrams.md). A guide to every module is in [docs/modules.md](docs/modules.md).

## 7. Technology stack

| Area | Technology |
|---|---|
| Backend | Python 3.12, FastAPI, SQLAlchemy, REST |
| Observability | OpenTelemetry, OTel Collector, Prometheus, Loki, Jaeger, Grafana |
| Data | PostgreSQL (SQLite in tests) |
| Frontend | React, TypeScript, Tailwind CSS, Recharts, Vite |
| Containers | Docker, Docker Compose |
| Orchestration | Kubernetes, Minikube |
| Testing | Pytest, HTTPX, pytest-asyncio |
| DevOps | Git, GitHub Actions, ruff |

## 8. Features

1. Centralized monitoring and multiple application registration
2. Health monitoring (HTTP probe plus Prometheus `up`) and status tracking
3. CPU, memory, request count, requests per second, average and p95 response time, error rate, uptime, active requests
4. Centralized logs with ERROR/WARNING detection, filtering by application, level, text and time
5. Distributed tracing with service timeline, slow-request flags, errors-only filter and a service call graph
6. Configurable alert rules (CPU, memory, error rate, response time, health), severity levels, history and acknowledgement
7. Historical analysis (15 minutes to 7 days) on the Metrics page
8. Real-time dashboard that refreshes every 10 to 15 seconds

## 9. Folder structure

```
backend/        FastAPI app (api, core, models, services, alerts)
frontend/       React + TypeScript dashboard
services/       user-service, order-service, payment-service
monitoring/     shared telemetry package used by the services
prometheus/  loki/  grafana/  otel-collector/     component configuration
kubernetes/     manifests and deploy scripts
tests/          pytest suite
docs/           diagrams and module guide
scripts/        generate_traffic.py
.github/workflows/ci.yml
```

## 10. Installation (Windows, VS Code)

Prerequisites: Docker Desktop (running), Git, Python 3.12, Node.js 20 (only needed for frontend development).

```powershell
git clone <your-repo-url> cloudpulse
cd cloudpulse
copy .env.example .env
```

Open `.env` and **change** `API_KEY`, `POSTGRES_PASSWORD` and `GRAFANA_ADMIN_PASSWORD`. Never commit `.env`.

## 11. Execution (Docker Compose)

```powershell
docker compose up -d --build
```

The first build takes a few minutes. Then generate real traffic through the demo services:

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install httpx
python scripts\generate_traffic.py --count 300 --delay 0.2
```

| UI | URL |
|---|---|
| CloudPulse dashboard | http://localhost:3000 |
| Backend API docs (Swagger) | http://localhost:8000/docs |
| Grafana (login from `.env`) | http://localhost:3001 |
| Jaeger | http://localhost:16686 |
| Prometheus | http://localhost:9090 |

Within about a minute the Overview shows the three demo services, the Metrics page fills with charts, and alerts appear once a threshold is crossed (the payment service fails about 8% of requests by default, which exceeds the 5% error-rate rule).

Useful commands: `docker compose logs -f backend`, `docker compose ps`, `docker compose down` (add `-v` to also delete stored data).

## 12. API documentation

All endpoints except `/health` and `/metrics` require the header `X-API-Key: <API_KEY>`. Interactive docs: `/docs`.

| Method and path | Purpose |
|---|---|
| `POST /applications/register` | Register an app (`name`, `service_name`, `base_url`, optional `description`). Updates Prometheus targets. |
| `GET /applications` | List apps with live status, CPU, memory, response time, requests |
| `GET /applications/{id}` | One application with live snapshot |
| `GET /applications/{id}/health` | Direct HTTP probe of the app's `/health` plus Prometheus `up` |
| `GET /applications/{id}/metrics?range=1h` | Chart series; `range` is `15m`, `1h`, `6h`, `24h` or `7d` |
| `DELETE /applications/{id}` | Remove an app, its rules and alerts |
| `GET /metrics` | The backend's own Prometheus metrics (no auth) |
| `GET /alerts?status=&severity=` | Alert history |
| `POST /alerts/{id}/acknowledge` | Acknowledge an alert |
| `GET/POST /alerts/rules`, `PATCH/DELETE /alerts/rules/{id}` | Manage alert rules and thresholds |
| `GET /logs?application=&level=&search=&start=&end=&limit=` | Query logs (`level`: `all`, `error`, `warning`) |
| `GET /traces?service=&lookback=&min_duration_ms=&only_errors=` | Search traces |
| `GET /traces/{trace_id}` | Span timeline of one trace |
| `GET /traces/service-graph?service=` | Caller to callee service pairs |
| `GET /dashboard/overview` | Totals for the Overview page |
| `GET /health` | Backend health (no auth) |

Example (PowerShell):

```powershell
$h = @{ "X-API-Key" = "YOUR_KEY" }
Invoke-RestMethod http://localhost:8000/applications -Headers $h
Invoke-RestMethod -Method Post http://localhost:8000/applications/register -Headers $h -ContentType "application/json" `
  -Body '{"name":"Billing","service_name":"billing-service","base_url":"http://host.docker.internal:8004"}'
```

To monitor your own app it must expose `GET /health` and Prometheus metrics on `GET /metrics` with the names listed in [docs/modules.md](docs/modules.md) (`http_requests_total`, `http_request_duration_seconds`, `app_cpu_usage_percent`, ...). The easiest route is a FastAPI app that calls `setup_telemetry` from `monitoring/`.

### Alert rules

Defaults are seeded from `.env` (CPU 80, memory 85, error rate 5, response time 2 s, health) and can then be edited on the Alerts page (Rules and thresholds) or through `/alerts/rules`. A rule fires once per application while its condition holds, resolves automatically when it clears, and stays in history. "Response time" uses the 95th percentile. Memory is the process's share of its container memory limit (the Compose file sets 256 MB per demo service).

## 13. Kubernetes deployment (Minikube)

```powershell
minikube start --memory 6144 --cpus 4
.\kubernetes\deploy.ps1      # Windows;  on Linux/macOS: bash kubernetes/deploy.sh
minikube service frontend -n cloudpulse --url
```

The script builds the images inside Minikube, creates the Secret from your `.env`, creates ConfigMaps from the same config files Compose uses, and applies the manifests. All Deployments have resource requests and limits plus readiness and liveness probes. `kubernetes/secrets.template.yaml` shows the Secret shape if you prefer to apply it by hand. In Kubernetes the demo services are scraped through static targets in the Prometheus ConfigMap (the shared-file discovery used by Compose needs a shared volume).

## 14. Testing

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r backend\requirements-dev.txt
pip install .\monitoring httpx uvicorn
pytest -q
ruff check .
cd frontend; npm ci; npm run build
```

The suite (44 tests) covers: registration and validation, authentication, health probing, metrics series, dashboard totals, alert fire/dedupe/resolve/acknowledge, rule CRUD, log query building and parsing, trace summaries and service graph, the sample services (including the order to user to payment chain over ASGI), JSON logs carrying trace ids, and static checks of the Docker, Prometheus, Collector, Grafana and Kubernetes files. Unit tests replace Prometheus, Loki and Jaeger with small fakes; they test CloudPulse's own logic, not those products.

## 15. CI/CD

`.github/workflows/ci.yml` runs on every push and pull request: ruff + pytest, frontend type-check and build, then `docker compose config` and `docker compose build`.

## 16. Screenshots

Add your own after running the stack (suggested names):

| Page | File |
|---|---|
| Overview | `docs/screenshots/overview.png` |
| Metrics | `docs/screenshots/metrics.png` |
| Logs Explorer | `docs/screenshots/logs.png` |
| Trace timeline | `docs/screenshots/trace.png` |
| Alerts | `docs/screenshots/alerts.png` |
| Grafana dashboard | `docs/screenshots/grafana.png` |

## 17. What has been verified, and what has not

Verified by running real software (not mocks):

* The three services, the backend and the real Prometheus 2.54.1, Loki 3.2.0, Jaeger 1.62.0 and OTel Collector 0.110.0 binaries were run together (natively, same configs apart from host names). Prometheus scraped all services; every PromQL query in the backend and every Grafana panel query returned correct data; error rates matched the traffic generator's own counts; logs reached Loki with `trace_id`; one trace spanned all three services; alerts fired and resolved on real thresholds; the Vite proxy added the API key.
* 44 automated tests pass; ruff is clean; the frontend type-checks and builds; all 26 Kubernetes resources pass strict schema validation (kubeconform).

Not verified, so expect to check these on your machine:

* The Docker images and Compose file were not built or run (no Docker in the authoring environment). Compose and Dockerfiles are statically validated only.
* Kubernetes on Minikube was not run, and the nginx API-key template and the PowerShell script were not executed.
* The Grafana UI itself was not run; its dashboard queries were checked against Prometheus and Loki directly, but the provisioning files have not been loaded by Grafana.
* The React UI was built and its API calls checked, but it has not been looked at in a browser. Expect small visual tweaks.

If something fails on first run, `docker compose logs <service>` is the first place to look.

## 18. Future scope

* Notification channels for alerts (email, Slack, webhook)
* Per-user accounts and roles instead of a single API key; database migrations with Alembic
* Persistent storage for Loki and Jaeger (object store, Elasticsearch/Cassandra)
* Service-level objectives and error budgets; anomaly detection on metrics
* Auto-instrumentation agents for non-Python apps; Prometheus Operator and Helm chart
