import random
import time
from datetime import datetime, timedelta
from itertools import islice

import ibm_db
from db_connection import get_connection


BRANCHES = 10
CUSTOMERS = 1000
ACCOUNTS = 2500
TRANSACTIONS = 100000
BATCH_SIZE = 1000

rng = random.Random(42)


def insert_batches(conn, sql, rows, table_name):
    stmt = ibm_db.prepare(conn, sql)
    rows = iter(rows)
    total = 0

    while True:
        batch = tuple(islice(rows, BATCH_SIZE))

        if not batch:
            break

        ibm_db.execute_many(stmt, batch)

        if not ibm_db.commit(conn):
            raise RuntimeError("Commit failed")

        total += len(batch)

        if total % 10000 == 0:
            print(f"{table_name}: {total:,} rows inserted")

    print(f"{table_name}: Completed - {total:,} rows")


def generate_branches():
    cities = [
        "Hyderabad",
        "Bengaluru",
        "Chennai",
        "Mumbai",
        "Pune"
    ]

    for i in range(1, BRANCHES + 1):
        yield (
            i,
            f"Branch_{i:03d}",
            rng.choice(cities)
        )


def generate_customers():
    for i in range(1, CUSTOMERS + 1):
        yield (
            i,
            f"Customer_{i:06d}"
        )


def generate_accounts():
    for i in range(1, ACCOUNTS + 1):
        yield (
            i,
            rng.randint(1, CUSTOMERS),
            rng.randint(1, BRANCHES),
            rng.choice(["SAVINGS", "CURRENT"]),
            rng.randint(1000, 500000)
        )


def generate_transactions():
    now = datetime.now()

    for i in range(1, TRANSACTIONS + 1):

        txn_time = now - timedelta(
            seconds=rng.randint(0, 30 * 86400)
        )

        yield (
            i,
            rng.randint(1, ACCOUNTS),
            rng.choice(["DEBIT", "CREDIT"]),
            rng.randint(10, 50000),
            rng.choices(
                ["SUCCESS", "FAILED", "PENDING"],
                weights=[95, 3, 2]
            )[0],
            txn_time.strftime("%Y-%m-%d %H:%M:%S")
        )


def verify_empty_tables(conn):
    tables = [
        "BRANCHES",
        "CUSTOMERS",
        "ACCOUNTS",
        "TRANSACTIONS"
    ]

    for table in tables:
        stmt = ibm_db.exec_immediate(
            conn,
            f"SELECT COUNT(*) FROM BANK.{table}"
        )

        count = ibm_db.fetch_tuple(stmt)[0]

        if count > 0:
            raise RuntimeError(
                f"BANK.{table} already contains data. "
                "Generation cancelled."
            )


def main():
    start = time.time()
    conn = get_connection()

    try:
        ibm_db.autocommit(
            conn,
            ibm_db.SQL_AUTOCOMMIT_OFF
        )

        verify_empty_tables(conn)

        insert_batches(
            conn,
            """INSERT INTO BANK.BRANCHES
               (BRANCH_ID, BRANCH_NAME, CITY)
               VALUES (?, ?, ?)""",
            generate_branches(),
            "BRANCHES"
        )

        insert_batches(
            conn,
            """INSERT INTO BANK.CUSTOMERS
               (CUSTOMER_ID, CUSTOMER_NAME)
               VALUES (?, ?)""",
            generate_customers(),
            "CUSTOMERS"
        )

        insert_batches(
            conn,
            """INSERT INTO BANK.ACCOUNTS
               (ACCOUNT_ID, CUSTOMER_ID, BRANCH_ID,
                ACCOUNT_TYPE, BALANCE)
               VALUES (?, ?, ?, ?, ?)""",
            generate_accounts(),
            "ACCOUNTS"
        )

        insert_batches(
            conn,
            """INSERT INTO BANK.TRANSACTIONS
               (TXN_ID, ACCOUNT_ID, TXN_TYPE,
                AMOUNT, TXN_STATUS, TXN_TS)
               VALUES (?, ?, ?, ?, ?, ?)""",
            generate_transactions(),
            "TRANSACTIONS"
        )

        print(f"\nCompleted in {time.time() - start:.2f} seconds")

    except (Exception, KeyboardInterrupt):
        ibm_db.rollback(conn)
        raise

    finally:
        ibm_db.close(conn)


if __name__ == "__main__":
    main()