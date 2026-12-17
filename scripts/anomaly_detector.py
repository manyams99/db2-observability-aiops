"""Read-only Db2 AIOps prototype: train and score an Isolation Forest.

Train only against a deliberately generated normal workload. The model
reports unusual observations, not diagnoses or automatic remediation.
"""
import argparse
import json
import math
import time
from datetime import datetime
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import urlopen

import joblib
import numpy as np
import sklearn
from sklearn.ensemble import IsolationForest


PROJECT_DIR = Path(__file__).resolve().parent.parent
MODEL_FILE = PROJECT_DIR / "models" / "db2_isolation_forest.joblib"
JOB = '{job="db2"}'

FEATURES = {
    "commits_per_s": f"sum(rate(db2_commits_total{JOB}[1m]))",
    "rollbacks_per_s": f"sum(rate(db2_rollbacks_total{JOB}[1m]))",
    "rows_read_per_s": f"sum(rate(db2_rows_read_total{JOB}[1m]))",
    "rows_returned_per_s": f"sum(rate(db2_rows_returned_total{JOB}[1m]))",
    "data_reads_per_s": f"sum(rate(db2_data_logical_reads_total{JOB}[1m]))",
    "index_reads_per_s": f"sum(rate(db2_index_logical_reads_total{JOB}[1m]))",
    "physical_reads_per_s": (
        f"sum(rate(db2_data_physical_reads_total{JOB}[1m])) + "
        f"sum(rate(db2_index_physical_reads_total{JOB}[1m]))"
    ),
    "lock_waits_per_s": f"sum(rate(db2_lock_waits_total{JOB}[1m]))",
    "deadlocks_per_s": f"sum(rate(db2_deadlocks_total{JOB}[1m]))",
    "connections": f"sum(db2_connections{JOB})",
    "current_lock_waiters": f"sum(db2_locks_waiting{JOB})",
}
HEALTH = {
    "scrape_up": f"min(up{JOB})",
    "db2_up": f"min(db2_up{JOB})",
}
STATE_CODES = {"UNKNOWN": 0, "NORMAL": 1, "UNUSUAL": 2, "IDLE": 3,
               "DB2_UNAVAILABLE": 4}


def api(url, endpoint, params):
    address = url.rstrip("/") + "/api/v1/" + endpoint + "?" + urlencode(params)
    with urlopen(address, timeout=10) as response:
        payload = json.load(response)
    if payload.get("status") != "success":
        raise RuntimeError(payload.get("error", "Prometheus API error"))
    return payload["data"]["result"]


def get_range(url, expr, start, end, step):
    result = api(url, "query_range", {
        "query": expr, "start": start, "end": end, "step": step
    })
    if len(result) != 1:
        return {}
    values = {}
    for timestamp, value in result[0]["values"]:
        value = float(value)
        if math.isfinite(value):
            values[float(timestamp)] = value
    return values


def get_value(url, expr, timestamp):
    result = api(url, "query", {"query": expr, "time": timestamp})
    if len(result) != 1:
        raise RuntimeError("Missing or ambiguous Prometheus series")
    value = float(result[0]["value"][1])
    if not math.isfinite(value):
        raise RuntimeError("Non-finite Prometheus value")
    return value


def collect_baseline(url, start, end, step):
    series = {
        name: get_range(url, expr, start, end, step)
        for name, expr in {**HEALTH, **FEATURES}.items()
    }
    timestamps = set.intersection(*(set(values) for values in series.values()))
    rows = []
    for timestamp in sorted(timestamps):
        if not all(series[name][timestamp] == 1 for name in HEALTH):
            continue
        # Exclude idle, unavailable and deadlock intervals from the normal profile.
        if series["commits_per_s"][timestamp] < 1:
            continue
        if series["deadlocks_per_s"][timestamp] > 0:
            continue
        rows.append([series[name][timestamp] for name in FEATURES])
    return np.asarray(rows, dtype=float)


def fit_model(data, start, end):
    if len(data) < 24:
        raise RuntimeError(
            f"Only {len(data)} usable baseline samples; need at least 24. "
            "Run a longer normal workload and ensure Prometheus is UP."
        )
    model = IsolationForest(
        n_estimators=100, contamination=0.05, random_state=42, n_jobs=1
    )
    model.fit(data)
    p05, median, p95 = np.quantile(data, [0.05, 0.5, 0.95], axis=0)
    return {
        "model": model,
        "features": list(FEATURES),
        "baseline": {
            name: {"p05": float(p05[i]), "median": float(median[i]),
                   "p95": float(p95[i])}
            for i, name in enumerate(FEATURES)
        },
        "samples": len(data),
        "start": start,
        "end": end,
        "sklearn_version": sklearn.__version__,
    }


def train(args):
    end = int((time.time() - args.end_offset * 60) // args.step) * args.step
    start = end - args.minutes * 60
    print("Baseline window:",
          datetime.fromtimestamp(start).isoformat(timespec="seconds"), "to",
          datetime.fromtimestamp(end).isoformat(timespec="seconds"))
    data = collect_baseline(args.url, start, end, args.step)
    artifact = fit_model(data, start, end)
    MODEL_FILE.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(artifact, MODEL_FILE)
    print(f"Model trained: {artifact['samples']} usable normal observations")
    print("Feature baseline (median / 95th percentile):")
    for name, stats in artifact["baseline"].items():
        print(f"  {name:24s} {stats['median']:.3f} / {stats['p95']:.3f}")
    print(f"Saved model: {MODEL_FILE}")
    print("Demo model only: validate with additional clean normal runs.")


def evaluate(artifact, values):
    baseline = artifact["baseline"]

    def elevated(name, floor=0.5):
        limit = baseline[name]["p95"] + max(
            floor, 0.25 * abs(baseline[name]["median"])
        )
        return values[name] > limit

    warnings = []
    if values["deadlocks_per_s"] > 0:
        warnings.append("Deadlock activity observed; inspect deadlock diagnostics.")
    if values["current_lock_waiters"] > 0 or elevated("lock_waits_per_s", 0.02):
        warnings.append("Lock contention signal; inspect db2pd -db LABDB -locks.")
    if elevated("rollbacks_per_s", 0.5):
        warnings.append("Rollback rate exceeds baseline; check workload errors and db2diag.log.")
    if elevated("physical_reads_per_s", 2):
        warnings.append("Physical read rate elevated; check buffer pools and I/O.")

    if (values["commits_per_s"] < 0.5
            and values["rows_read_per_s"] < 10
            and values["data_reads_per_s"] + values["index_reads_per_s"] < 10
            and not warnings):
        return "IDLE", math.nan, math.nan, warnings, "No significant workload."

    sample = np.array([[values[name] for name in FEATURES]], dtype=float)
    score = float(artifact["model"].decision_function(sample)[0])
    flagged = int(score < 0)
    state = "UNUSUAL" if flagged or warnings else "NORMAL"

    if elevated("commits_per_s") and not warnings:
        explanation = (
            "Throughput is above the normal profile; this may be a load increase "
            "rather than a database failure."
        )
    elif warnings:
        explanation = "Operational signals require investigation; cause not established."
    elif flagged:
        explanation = "One or more features differ from the trained normal profile."
    else:
        explanation = "Observed metrics are within the learned profile."

    return state, score, flagged, warnings, explanation


def monitor(args):
    if not MODEL_FILE.exists():
        raise RuntimeError("Train the model first.")
    # Only load the model produced by this trusted local script.
    artifact = joblib.load(MODEL_FILE)
    if artifact["features"] != list(FEATURES) or artifact["sklearn_version"] != sklearn.__version__:
        raise RuntimeError("Model schema or scikit-learn version changed; retrain.")

    from prometheus_client import CollectorRegistry, Gauge, start_http_server
    registry = CollectorRegistry()
    state_gauge = Gauge("db2_ai_state", "0 unknown, 1 normal, 2 unusual, 3 idle, 4 DB unavailable", registry=registry)
    score_gauge = Gauge("db2_ai_score", "Isolation Forest decision score; negative indicates an outlier", registry=registry)
    anomaly_gauge = Gauge("db2_ai_anomaly", "ML outlier flag; NaN when unscored", registry=registry)
    rule_gauge = Gauge("db2_ai_rule_warning", "Rule-based operational warning flag; NaN when unavailable", registry=registry)
    samples_gauge = Gauge("db2_ai_training_samples", "Number of usable training observations", registry=registry)
    samples_gauge.set(artifact["samples"])

    # Do not advertise a normal observation until the first collection succeeds.
    state_gauge.set(0)
    for gauge in (score_gauge, anomaly_gauge, rule_gauge):
        gauge.set(math.nan)
    start_http_server(args.port, addr=args.listen, registry=registry)
    print(f"AI metrics: http://{args.listen}:{args.port}/metrics")
    print("Monitoring Db2 (Ctrl+C to stop)...", flush=True)

    try:
        while True:
            timestamp = time.time()
            state, score, flag = "UNKNOWN", math.nan, math.nan
            warnings = []
            warning_value = math.nan
            explanation = ""
            try:
                if get_value(args.url, HEALTH["scrape_up"], timestamp) != 1:
                    state, explanation = "DB2_UNAVAILABLE", "Exporter scrape is down."
                elif get_value(args.url, HEALTH["db2_up"], timestamp) != 1:
                    state, explanation = "DB2_UNAVAILABLE", "Db2 monitor query failed."
                else:
                    values = {name: get_value(args.url, expr, timestamp)
                              for name, expr in FEATURES.items()}
                    state, score, flag, warnings, explanation = evaluate(artifact, values)
                    warning_value = int(bool(warnings))
            except Exception as exc:
                explanation = f"Monitoring data unavailable: {exc}"

            state_gauge.set(STATE_CODES[state])
            score_gauge.set(score)
            anomaly_gauge.set(flag)
            rule_gauge.set(warning_value)
            score_text = "n/a" if not math.isfinite(score) else f"{score:.4f}"
            print(f"{datetime.now():%Y-%m-%d %H:%M:%S} | {state:16s} | "
                  f"score={score_text} | {explanation}", flush=True)
            for warning in warnings:
                print(f"  WARNING: {warning}", flush=True)
            time.sleep(args.interval)
    except KeyboardInterrupt:
        print("AI monitor stopped.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="http://127.0.0.1:9090")
    sub = parser.add_subparsers(dest="command", required=True)

    train_parser = sub.add_parser("train")
    train_parser.add_argument("--minutes", type=int, default=8)
    train_parser.add_argument("--end-offset", type=float, default=1)
    train_parser.add_argument("--step", type=int, default=15)
    monitor_parser = sub.add_parser("monitor")
    monitor_parser.add_argument("--interval", type=int, default=15)
    monitor_parser.add_argument("--listen", default="127.0.0.1")
    monitor_parser.add_argument("--port", type=int, default=9190)

    args = parser.parse_args()
    if args.command == "train":
        if args.minutes <= 0 or args.end_offset < 0 or args.step < 15:
            parser.error("Use minutes > 0, offset >= 0, step >= 15")
        train(args)
    else:
        if args.interval < 15:
            parser.error("Monitoring interval must be at least 15 seconds")
        monitor(args)


if __name__ == "__main__":
    main()
