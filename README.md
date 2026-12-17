# Db2 LUW Observability & AIOps Lab

A reproducible, hands-on database platform engineering project that combines IBM Db2 LUW, Docker, Python, Prometheus, Grafana, and machine learning to monitor a synthetic banking database, detect deviations from a normal workload, and generate evidence-based DBA diagnostic reports.

**Scope:** a local, non-production laboratory with fictional data. No paid LLM API is required. The model detects unusual observations; it does not establish root causes or automatically modify the database.

## Architecture

```mermaid
flowchart LR
    W[Python workload generator] --> D[(Db2 LUW 12.1.5.0)]
    D --> E[Python Db2 exporter :9187]
    E --> P[(Prometheus :9090)]
    P --> G[Grafana :3000]
    P --> A[Isolation Forest monitor :9190]
    A --> P
    P --> R[Local diagnostic advisor]
    D -. optional package-cache metrics .-> R
    R --> M[Markdown evidence report]
    M -. manual review .-> L[Optional conversational AI]
```

See [architecture and data flow](docs/architecture.md) and [recorded lab validation](docs/validation.md).

## What this project demonstrates

- Db2 Community Edition in a persistent Docker volume.
- Synthetic banking schema with branches, customers, accounts and transactions.
- Batched data generation and concurrent read/write workload simulation.
- Database-managed transaction IDs, safe across independent simulator processes.
- A custom Python exporter that translates native Db2 monitor elements into Prometheus counters and gauges.
- Two Grafana dashboards: Db2 Performance Overview and AI Performance Advisor.
- Unsupervised anomaly detection with scikit-learn Isolation Forest trained on a controlled normal workload.
- Independent rule-based operational warnings and a diagnostic report generator; optional local package-cache evidence.
- Optional manual generative AI interpretation of a reviewed report, with no external API calls by the project itself.

## Recorded lab results

| Experiment | Observed result |
|---|---:|
| Initial synthetic transaction rows | 100,000 |
| Initial concurrent workload | 2,164 operations in 120.08 seconds |
| Initial workload throughput | 18.02 operations/sec |
| Initial workload execution errors | 0 |
| Later workload peak commit rate | 36.533 commits/sec |
| Learned normal p95 commit rate | 18.400 commits/sec |
| Initial usable model training observations | 33 |

These are measurements from the local experiment, not performance guarantees or production benchmarks. Application operations/sec and database commits/sec are distinct measurements.

## Repository structure

```text
db2-observability/
├── .env.example
├── .gitignore
├── README.md
├── docker-compose.yml
├── compose.monitoring.yml
├── compose.dashboard-provisioning.yml
├── requirements.txt
├── sql/
│   ├── 01_create_schema.sql
│   └── 02_runstats.sql
├── scripts/
│   ├── db_connection.py
│   ├── generate_data.py
│   ├── migrate_txn_sequence.py
│   ├── workload.py
│   ├── db2_exporter.py
│   ├── anomaly_detector.py
│   └── ai_advisor.py
├── monitoring/
│   ├── prometheus.yml
│   └── grafana/provisioning/
│       ├── datasources/prometheus.yml
│       └── dashboards/db2.yml
├── dashboards/
│   ├── db2-overview.json
│   └── db2-ai-advisor.json
└── docs/
    ├── architecture.md
    ├── validation.md
    └── publishing.md
```

Local `.env`, virtual environments, trained model binaries, reports and logs are intentionally excluded from Git.

## Prerequisites

- Windows with Docker Desktop in Linux/AMD64 container mode; commands below use Windows Command Prompt. Equivalent Linux commands can be adapted, but this project was exercised on Windows.
- Docker Compose and Python with pip; use a Python version for which the pinned Python dependencies have compatible wheels.
- Sufficient storage for the Db2 image and persistent volumes. The Db2 image occupied approximately 7.31 GB on the original lab system.
- Workload and container limits should be adjusted to available hardware. The original lab used about 3.79 GiB available to Docker; monitor usage carefully. More memory is recommended when running all services.

## Quick start

Run commands from the project root.

### 1. Configure local credentials

Copy the template:

```cmd
copy .env.example .env
```

Edit `.env` and replace both placeholder passwords with unique strong local lab passwords. Review the IBM Community Edition terms before accepting the license. Do not use employer or production credentials. Never commit the actual `.env` file.

### 2. Start the Db2 instance

```cmd
docker compose up -d db2
docker logs -f db2-lab
```

Wait for successful setup. Exit log following with Ctrl+C. Verify the instance:

```cmd
docker exec -it db2-lab su - db2inst1
```

In the Db2 container:

```bash
db2level
db2 get dbm cfg | grep -i DFTDBPATH
```

Confirm the database path is within the persistent `/database` volume. Create the database **once**, on a fresh lab only:

```bash
db2 "create database LABDB using codeset UTF-8 territory US"
db2 activate db LABDB
db2 connect to LABDB
db2 connect reset
exit
```

### 3. Create the schema and configure Python

```cmd
docker cp sql\01_create_schema.sql db2-lab:/tmp/01_create_schema.sql
docker exec -it db2-lab su - db2inst1 -c "db2 -stvf /tmp/01_create_schema.sql"
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe scripts\db_connection.py
```

### 4. Generate data and initialize the database sequence

Run the generator once against empty BANK tables. It refuses to load a nonempty schema.

```cmd
.venv\Scripts\python.exe scripts\generate_data.py
docker cp sql\02_runstats.sql db2-lab:/tmp/02_runstats.sql
docker exec -it db2-lab su - db2inst1 -c "db2 -stvf /tmp/02_runstats.sql"
.venv\Scripts\python.exe scripts\migrate_txn_sequence.py
```

Stop all workload simulators before migrating the sequence. The migration starts above the highest existing transaction ID and does not reseed an existing sequence.

### 5. Start metrics collection

In a dedicated terminal, keep the Db2 exporter running:

```cmd
.venv\Scripts\python.exe scripts\db2_exporter.py
```

In a second terminal, start the monitoring services:

```cmd
docker compose -f docker-compose.yml -f compose.monitoring.yml up -d prometheus grafana
```

| Local endpoint | Purpose |
|---|---|
| http://127.0.0.1:9187/metrics | Raw Db2 metrics |
| http://127.0.0.1:9090/targets | Prometheus target status |
| http://127.0.0.1:3000 | Grafana |
| http://127.0.0.1:9190/metrics | ML monitor metrics (after training and start) |

The internal Docker hostname `host.docker.internal` is used by Prometheus to reach the host Python exporters in the tested Windows setup. If target access fails, diagnose Docker Desktop networking and Windows firewall configuration; do not expose the unauthenticated exporter to an untrusted network.

The `db2` job should be UP. The `db2-ai` job may remain DOWN until the model is trained and its monitor is started.

### 6. Import the Grafana dashboards

Login as `admin` with the password set in your local `.env`. The Prometheus data source is configured by the provided provisioning file.

In Grafana, select Dashboards > New > Import dashboard. Import both JSON files from the `dashboards/` folder, selecting the provisioned Prometheus data source if prompted:

- `db2-overview.json`
- `db2-ai-advisor.json`

**Optional automatic provisioning for a fresh Grafana instance:**

```cmd
docker compose -f docker-compose.yml -f compose.monitoring.yml -f compose.dashboard-provisioning.yml up -d prometheus grafana
```

Use that optional Compose file consistently for the fresh deployment. Do not enable it over manually edited dashboards without exporting/backing up the originals; file provisioning can overwrite UI edits. The manual import workflow was tested in the original lab; automatic dashboard provisioning is provided as an optional configuration and needs an end-to-end fresh-instance test.

### 7. Simulate and train on a normal workload

Generate a controlled ten-minute workload with two workers. Keep the exporter and Prometheus running and avoid other workload processes during training.

```cmd
.venv\Scripts\python.exe scripts\workload.py --workers 2 --duration 600 --delay 0.1
```

Immediately after it completes, train the model using the central eight-minute history:

```cmd
.venv\Scripts\python.exe scripts\anomaly_detector.py train --minutes 8 --end-offset 1
```

There must be at least 24 usable samples. If the training window is wrong, start a fresh normal run rather than training indiscriminately on mixed activity. A longer, representative baseline is necessary for reliable operational use.

Start the AI monitor in its own terminal:

```cmd
.venv\Scripts\python.exe scripts\anomaly_detector.py monitor
```

Check both Prometheus targets and the AI Performance Advisor dashboard.

### 8. Test a changed workload

In another terminal:

```cmd
.venv\Scripts\python.exe scripts\workload.py --workers 3 --duration 180 --delay 0.05
```

Observe the database throughput, logical and physical reads, decision score, and operational warning flags. The sequence enables independent simulator processes to coexist without allocating duplicate IDs; keep total concurrency within the host's resources.

The ML model may flag deviations without an operational warning. Unusual activity is not necessarily a performance incident.

### 9. Generate a diagnostic report

```cmd
.venv\Scripts\python.exe scripts\ai_advisor.py --minutes 15
```

Optional read-only package-cache evidence:

```cmd
.venv\Scripts\python.exe scripts\ai_advisor.py --minutes 15 --top-sql
```

The Markdown report is stored locally under `reports/`. It includes metrics, baseline comparisons, observed signals, and recommended read-only diagnostics. Package-cache values are cumulative cached-section aggregates, not limited to the report window. Raw SQL text is excluded by default.

Review the report before optionally providing it to a conversational AI for natural-language analysis. The project itself does not send telemetry to any LLM service.

### 10. Stop the lab safely

Stop the workload, AI monitor and exporter with Ctrl+C in their respective windows. Then stop the Compose services:

```cmd
docker compose -f docker-compose.yml -f compose.monitoring.yml stop
```

Include the optional dashboard Compose file if used. Do not remove named volumes if you want to retain database contents, Prometheus history and Grafana settings.

## Operational and security limitations

- IBM Db2 Community Edition for Docker is intended for non-production use. The Db2 container uses privileged mode as part of the lab setup.
- The first implementation uses the instance owner for database connectivity. A restricted workload/monitoring identity, tighter network controls and secure secret management are necessary before use beyond this isolated lab.
- The workload is synthetic; starting account balances are not reconciled against historical synthetic transactions.
- The model was trained on a small controlled baseline. It is not a production-grade incident classifier and does not measure causal attribution.
- Alerting, richer statement-level time-series metrics, application latency measurements and independent validation under varied workload profiles are future improvements.
- The local report generator gives deterministic recommendations; generative analysis is optional and manual.
- Package-cache data and screenshots should be reviewed for sensitive information before sharing. Never use employer data, credentials or internal configuration in a public repository.

## References

- [IBM Db2 Community Edition for Docker](https://www.ibm.com/docs/en/db2/12.1.x?topic=deployments-db2-community-edition-docker)
- [IBM Python Db2 driver](https://github.com/ibmdb/python-ibmdb)
- [Prometheus HTTP API](https://prometheus.io/docs/prometheus/latest/querying/api/)
- [Grafana dashboard provisioning](https://grafana.com/docs/grafana/latest/administration/provisioning/)
- [Isolation Forest documentation](https://scikit-learn.org/stable/modules/generated/sklearn.ensemble.IsolationForest.html)
