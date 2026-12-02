# CloudPulse architecture diagrams

## 1. Overall system architecture
```mermaid
flowchart LR
  subgraph Apps["Monitored applications"]
    U[user-service :8001]
    O[order-service :8002]
    P[payment-service :8003]
  end
  subgraph Pipeline["Telemetry pipeline"]
    C[OpenTelemetry Collector]
    J[(Jaeger - traces)]
    L[(Loki - logs)]
    PR[(Prometheus - metrics)]
  end
  subgraph Platform["CloudPulse platform"]
    B[FastAPI backend]
    DB[(PostgreSQL)]
    F[React dashboard]
  end
  G[Grafana]
  O --> U
  O --> P
  Apps -- "OTLP traces + logs" --> C
  C --> J
  C --> L
  PR -- "scrapes /metrics" --> Apps
  B --> DB
  B -- PromQL --> PR
  B -- LogQL --> L
  B -- trace API --> J
  B -- "writes scrape targets" --> PR
  F -- "/api (key added by nginx)" --> B
  G --> PR
  G --> L
  G --> J
```

## 2. Metrics collection workflow
```mermaid
sequenceDiagram
  participant S as Service (prometheus_client)
  participant P as Prometheus
  participant B as CloudPulse backend
  participant E as Alert engine
  participant UI as React dashboard
  S->>S: middleware counts requests, observes latency
  loop every 15 seconds
    P->>S: GET /metrics
    S-->>P: counters, histograms, CPU %, memory %
  end
  UI->>B: GET /applications/{id}/metrics
  B->>P: query_range (PromQL)
  P-->>B: time series
  B-->>UI: JSON for charts
  loop every 30 seconds
    E->>P: instant query per rule and app
    E->>E: compare with threshold, create or resolve alert
  end
```

## 3. Centralized logging workflow
```mermaid
sequenceDiagram
  participant S as Service
  participant C as OTel Collector
  participant L as Loki
  participant B as CloudPulse backend
  participant UI as Logs Explorer
  S->>S: logging handler adds trace_id and span_id
  S->>C: OTLP/HTTP logs
  C->>L: OTLP to /otlp (batched)
  UI->>B: GET /logs?application=...&level=error
  B->>L: LogQL query_range
  L-->>B: streams with labels and trace ids
  B-->>UI: entries, each linking to its trace
```

## 4. Distributed tracing workflow
```mermaid
sequenceDiagram
  participant Client
  participant O as order-service
  participant U as user-service
  participant P as payment-service
  participant C as OTel Collector
  participant J as Jaeger
  Client->>O: POST /orders
  O->>U: GET /users/id (traceparent header)
  U-->>O: user
  O->>P: POST /payments (traceparent header)
  P-->>O: payment
  O-->>Client: 201 or error
  O-->>C: spans (OTLP)
  U-->>C: spans (OTLP)
  P-->>C: spans (OTLP)
  C->>J: export spans
  Note over J: one trace, three services, parent-child spans
```

## 5. Deployment architecture (Kubernetes / Minikube)
```mermaid
flowchart TB
  subgraph NS["namespace: cloudpulse"]
    FE[frontend + nginx] --> BE[backend]
    BE --> PG[(postgres + PVC)]
    BE --> PROM[prometheus]
    BE --> LOKI[loki]
    BE --> JAE[jaeger]
    OT[otel-collector] --> JAE
    OT --> LOKI
    US[user-service] --> OT
    OS[order-service] --> OT
    PS[payment-service] --> OT
    PROM --> US
    PROM --> OS
    PROM --> PS
    GR[grafana] --> PROM
    GR --> LOKI
    GR --> JAE
    SEC{{Secret: cloudpulse-secrets}} -.-> BE
    SEC -.-> FE
    SEC -.-> PG
    CM{{ConfigMaps}} -.-> PROM
    CM -.-> LOKI
    CM -.-> OT
    CM -.-> GR
  end
  USER((Browser)) -- NodePort 30080 --> FE
  USER -- NodePort 30081 --> GR
  USER -- NodePort 30686 --> JAE
```
