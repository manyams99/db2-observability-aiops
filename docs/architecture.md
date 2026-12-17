# Architecture and design decisions

## Data flow

```mermaid
flowchart LR
    subgraph WIN[Windows host]
      LOAD[Python workload simulator]
      EXP[Db2 exporter :9187]
      ML[ML monitor :9190]
      REPORT[Diagnostic advisor]
    end
    subgraph DOCKER[Docker Desktop / Linux containers]
      DB[(Db2 LABDB :50000)]
      PROM[(Prometheus :9090)]
      GRAF[Grafana :3000]
      VOL[(Named volumes)]
    end
    LOAD -->|Parameterized SQL| DB
    EXP -->|MON_GET_DATABASE| DB
    PROM -->|Scrape /metrics| EXP
    ML -->|Prometheus query API| PROM
    PROM -->|Scrape AI metrics| ML
    GRAF -->|PromQL| PROM
    REPORT -->|Read historical metrics| PROM
    REPORT -. optional package cache .-> DB
    DB --> VOL
    PROM --> VOL
    GRAF --> VOL
```

## Components

| Component | Role |
|---|---|
| Db2 12.1.5.0 Community Edition | Persistent synthetic application database |
| Python data generator | Seed the BANK schema with related fictional data |
| Python workload simulator | Concurrent transactional read/write workload with Db2 sequence IDs |
| Db2 exporter | Exposes native monitor elements as Prometheus metrics on port 9187 |
| Prometheus | Stores periodic time-series observations, including AI metrics |
| Grafana | Performance and AI-specific visualizations |
| Isolation Forest monitor | Scores current feature vectors against an experimentally trained normal profile |
| Local diagnostic advisor | Evidence and rule-based recommendations; optionally reads package-cache aggregate rows |

## Measurement semantics

- Db2 cumulative counters are exposed as Prometheus counters. Use rates or increases, accounting for reset behavior, rather than treating total values as instantaneous measurements.
- Current connections and waiting lock counts are gauges.
- Buffer pool hit ratios are calculated only when the logical-read rate is positive; idle or unavailable intervals are not presented as 100% hit ratios.
- ML decision scores are model-specific; they are not probabilities.
- The AI exporter distinguishes unknown, normal, unusual, idle, and database-monitor unavailable states. Separate operational flags reflect checks for potential contention, rollback or I/O signals.
- Monitoring traffic may itself contribute small amounts of Db2 activity.
- A synthetic workload surge is a deviation, not automatically an incident.

## Storage and access

Db2, Prometheus and Grafana persist data in separate Docker named volumes. The host scripts bind their metrics endpoints to loopback by default; Prometheus uses Docker Desktop's host bridge. Containers publish database and UI ports locally. Do not deploy the privileged Db2 container or unauthenticated metrics endpoints to an untrusted network.

The database password and Grafana password live in the untracked local environment file. The example template contains placeholders only. For production-like deployment a dedicated monitoring identity, TLS and robust secret management are necessary.

## AI scope and privacy

The initial model uses 11 database performance features and an explicitly selected normal workload interval. Training, scoring and reports run locally. The companion advisor does not make LLM API calls. The user may choose to review and manually share the generated aggregate evidence with a conversational AI. SQL literals, production data and credentials should never be shared.
