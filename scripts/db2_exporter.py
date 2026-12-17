import argparse
import time

import ibm_db

from prometheus_client import CollectorRegistry, start_http_server
from prometheus_client.core import CounterMetricFamily, GaugeMetricFamily

from db_connection import get_connection


COUNTERS = {
    "TOTAL_APP_COMMITS": "db2_commits_total",
    "TOTAL_APP_ROLLBACKS": "db2_rollbacks_total",
    "ROWS_READ": "db2_rows_read_total",
    "ROWS_RETURNED": "db2_rows_returned_total",
    "LOCK_WAITS": "db2_lock_waits_total",
    "DEADLOCKS": "db2_deadlocks_total",
    "POOL_DATA_L_READS": "db2_data_logical_reads_total",
    "POOL_DATA_P_READS": "db2_data_physical_reads_total",
    "POOL_INDEX_L_READS": "db2_index_logical_reads_total",
    "POOL_INDEX_P_READS": "db2_index_physical_reads_total",
}

GAUGES = {
    "APPLS_CUR_CONS": "db2_connections",
    "NUM_LOCKS_WAITING": "db2_locks_waiting",
}


class Db2Collector:

    def collect(self):
        conn = None

        try:
            conn = get_connection()

            columns = ", ".join(
                list(COUNTERS.keys()) + list(GAUGES.keys())
            )

            sql = f"""
                SELECT {columns}
                FROM TABLE(MON_GET_DATABASE(-1)) AS T
            """

            stmt = ibm_db.exec_immediate(conn, sql)
            row = ibm_db.fetch_assoc(stmt)

            if not row:
                raise RuntimeError("No monitoring data returned")

        except Exception as exc:
            print(f"Metrics collection failed: {exc}")

            yield GaugeMetricFamily(
                "db2_up",
                "Db2 monitoring availability",
                value=0
            )

            return

        finally:
            if conn:
                ibm_db.close(conn)

        yield GaugeMetricFamily(
            "db2_up",
            "Db2 monitoring availability",
            value=1
        )

        for column, metric_name in COUNTERS.items():
            if row[column] is not None:
                yield CounterMetricFamily(
                    metric_name,
                    f"Db2 monitor element {column}",
                    value=int(row[column])
                )

        for column, metric_name in GAUGES.items():
            if row[column] is not None:
                yield GaugeMetricFamily(
                    metric_name,
                    f"Db2 monitor element {column}",
                    value=int(row[column])
                )


def main():

    parser = argparse.ArgumentParser()
    parser.add_argument("--listen", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=9187)
    args = parser.parse_args()

    registry = CollectorRegistry()
    registry.register(Db2Collector())

    start_http_server(
        args.port,
        addr=args.listen,
        registry=registry
    )

    print("Db2 Prometheus Exporter started")
    print(f"Metrics: http://{args.listen}:{args.port}/metrics")

    try:
        while True:
            time.sleep(1)

    except KeyboardInterrupt:
        print("Exporter stopped")


if __name__ == "__main__":
    main()