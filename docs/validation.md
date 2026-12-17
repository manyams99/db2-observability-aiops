# Recorded validation — 17 December 2026

These observations were collected in the original Windows/Docker Desktop lab, using Db2 12.1.5.0 and synthetic banking data. They document feasibility, not production benchmark claims.

## Seed data

100,000 synthetic historical transactions were generated.

| Status | Rows |
|---|---:|
| SUCCESS | 94,950 |
| FAILED | 3,013 |
| PENDING | 2,037 |
| Total | 100,000 |

The statuses are fictional business outcomes, not Db2 execution errors.

## Initial workload test

Two concurrent workers, a 120-second duration, 0.1-second per-worker delay.

| Measurement | Result |
|---|---:|
| Reads | 1,489 |
| Writes | 675 |
| Execution errors | 0 |
| Elapsed | 120.08 seconds |
| Total operations | 2,164 |
| Operations per second | 18.02 |

The initial generator allocated transaction IDs in process memory. When independent processes ran in parallel, errors were reported. The exact SQLCODE was not captured in the shared output. The simulator was revised to allocate IDs from a Db2 sequence, and the migration was subsequently reported completed. This removes process-local ID collision risk; it does not eliminate unrelated SQL or concurrency errors.

## Diagnostic evidence window

17 December 2026, 22:11–22:26 IST. The detector trained on 33 usable normal observations.

| Metric | Normal p95 | Window peak |
|---|---:|---:|
| Commits/sec | 18.400 | 36.533 |
| Rows read/sec | 18.676 | 91.444 |
| Data logical reads/sec | 30.730 | 73.701 |
| Index logical reads/sec | 84.588 | 165.733 |
| Physical reads/sec | 0 | 0 |
| Deadlocks/sec | 0 | 0 |
| Lock waits/sec | 0 | 0.084 |

The model reported 43 unusual, 9 normal, 3 idle and 2 unknown state observations in the window. This is consistent with changed workload intensity relative to a small normal baseline, not a confirmed database incident. The collected data showed a temporary lock-wait signal and no measured deadlocks or physical reads in the interval. Application response-time evidence was not collected, so performance degradation cannot be ruled out or confirmed.

The optional package-cache query also succeeded in retrieving statement aggregates. Package-cache totals are cumulative for cached statement sections and do not necessarily correspond to the 15-minute observation window.

## Evidence to include with publication

Use screenshots of the working Grafana Performance Overview and AI Performance Advisor, and the model-training/diagnostic output. Review and crop screenshots to avoid usernames, database identifiers beyond the public lab names, personal browser tabs, credentials or unrelated material. Do not publish raw local reports or model binaries by default.
