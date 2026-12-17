"""Concurrent synthetic banking workload for the Db2 observability lab."""
import argparse
import random
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import ibm_db
from db_connection import get_connection


def execute(stmt, params):
    if not ibm_db.execute(stmt, params):
        raise RuntimeError(ibm_db.stmt_errormsg(stmt))


def commit(conn):
    if not ibm_db.commit(conn):
        raise RuntimeError("Commit failed")


def worker(worker_id, deadline, delay, account_ids, stop_event):
    conn = get_connection()
    rng = random.Random()
    reads = writes = errors = attempts = 0
    try:
        ibm_db.autocommit(conn, ibm_db.SQL_AUTOCOMMIT_OFF)
        read_stmt = ibm_db.prepare(conn, """
            SELECT BALANCE FROM BANK.ACCOUNTS WHERE ACCOUNT_ID = ?
        """)
        update_stmt = ibm_db.prepare(conn, """
            UPDATE BANK.ACCOUNTS
            SET BALANCE = BALANCE + CAST(? AS DECIMAL(18,2))
            WHERE ACCOUNT_ID = ?
              AND BALANCE + CAST(? AS DECIMAL(18,2)) >= 0
        """)
        insert_stmt = ibm_db.prepare(conn, """
            INSERT INTO BANK.TRANSACTIONS
              (TXN_ID, ACCOUNT_ID, TXN_TYPE, AMOUNT, TXN_STATUS)
            VALUES (NEXT VALUE FOR BANK.TXN_ID_SEQ, ?, ?, ?, ?)
        """)
        while time.monotonic() < deadline and not stop_event.is_set():
            account_id = rng.choice(account_ids)
            attempts += 1
            try:
                if rng.random() < 0.70:
                    execute(read_stmt, (account_id,))
                    while ibm_db.fetch_tuple(read_stmt):
                        pass
                    commit(conn)
                    reads += 1
                else:
                    amount = rng.randint(10, 5000)
                    txn_type = rng.choice(["DEBIT", "CREDIT"])
                    delta = amount if txn_type == "CREDIT" else -amount
                    execute(update_stmt, (delta, account_id, delta))
                    affected = ibm_db.num_rows(update_stmt)
                    if affected not in (0, 1):
                        raise RuntimeError("Unexpected update count")
                    status = "SUCCESS" if affected == 1 else "FAILED"
                    execute(insert_stmt, (account_id, txn_type, amount, status))
                    commit(conn)
                    writes += 1
            except Exception as exc:
                ibm_db.rollback(conn)
                errors += 1
                if errors <= 3:
                    print(f"Worker {worker_id}: {exc}", flush=True)
            if attempts % 100 == 0:
                print(
                    f"Worker {worker_id}: Reads={reads}, "
                    f"Writes={writes}, Errors={errors}", flush=True
                )
            stop_event.wait(delay)
    finally:
        ibm_db.close(conn)
    return reads, writes, errors


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--workers", type=int, default=2)
    parser.add_argument("--duration", type=int, default=120)
    parser.add_argument("--delay", type=float, default=0.1)
    args = parser.parse_args()
    if not 1 <= args.workers <= 4:
        parser.error("Workers must be between 1 and 4")
    if args.duration <= 0 or args.delay < 0:
        parser.error("Invalid duration or delay")

    conn = get_connection()
    try:
        stmt = ibm_db.exec_immediate(conn, """
            SELECT COUNT(*) FROM SYSCAT.SEQUENCES
            WHERE SEQSCHEMA = 'BANK' AND SEQNAME = 'TXN_ID_SEQ'
        """)
        if not ibm_db.fetch_tuple(stmt)[0]:
            raise RuntimeError("Run migrate_txn_sequence.py first")
        stmt = ibm_db.exec_immediate(
            conn, "SELECT ACCOUNT_ID FROM BANK.ACCOUNTS"
        )
        account_ids = []
        row = ibm_db.fetch_tuple(stmt)
        while row:
            account_ids.append(row[0])
            row = ibm_db.fetch_tuple(stmt)
        if not account_ids:
            raise RuntimeError("No accounts available")
    finally:
        ibm_db.close(conn)

    start = time.monotonic()
    deadline = start + args.duration
    stop_event = threading.Event()
    print(f"Starting {args.workers} workload workers...", flush=True)
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures = [
            pool.submit(worker, i, deadline, args.delay, account_ids, stop_event)
            for i in range(1, args.workers + 1)
        ]
        try:
            results = [future.result() for future in futures]
        except KeyboardInterrupt:
            stop_event.set()
            results = [future.result() for future in futures]
        except Exception:
            stop_event.set()
            raise
    reads = sum(r[0] for r in results)
    writes = sum(r[1] for r in results)
    errors = sum(r[2] for r in results)
    elapsed = time.monotonic() - start
    print("\n--- Workload Summary ---")
    print(f"Reads       : {reads}")
    print(f"Writes      : {writes}")
    print(f"Errors      : {errors}")
    print(f"Elapsed     : {elapsed:.2f} seconds")
    print(f"Ops/sec     : {(reads + writes) / elapsed:.2f}")


if __name__ == "__main__":
    main()
