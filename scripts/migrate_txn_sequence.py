"""One-time migration: allocate transaction IDs in Db2, not in Python.

Stop every workload generator before running this migration. It never
drops or restarts an existing sequence and does not modify existing rows.
"""
import ibm_db
from db_connection import get_connection


def scalar(conn, sql):
    stmt = ibm_db.exec_immediate(conn, sql)
    row = ibm_db.fetch_tuple(stmt)
    if not row:
        raise RuntimeError("Expected a single SQL result")
    return row[0]


def main():
    conn = get_connection()
    try:
        ibm_db.autocommit(conn, ibm_db.SQL_AUTOCOMMIT_OFF)
        exists = scalar(conn, """
            SELECT COUNT(*) FROM SYSCAT.SEQUENCES
            WHERE SEQSCHEMA = 'BANK' AND SEQNAME = 'TXN_ID_SEQ'
        """)
        if exists:
            print("BANK.TXN_ID_SEQ already exists; left unchanged.")
            ibm_db.commit(conn)
            return

        max_id = int(scalar(conn, """
            SELECT COALESCE(MAX(TXN_ID), 0) FROM BANK.TRANSACTIONS
        """))
        first_id = max_id + 1
        if not 1 <= first_id <= 9223372036854775807:
            raise RuntimeError("Next transaction ID is outside BIGINT range")

        # first_id is a validated integer read from the database.
        ibm_db.exec_immediate(conn, f"""
            CREATE SEQUENCE BANK.TXN_ID_SEQ
            AS BIGINT
            START WITH {first_id}
            INCREMENT BY 1
            NO CYCLE
            CACHE 20
        """)
        if not ibm_db.commit(conn):
            raise RuntimeError("Sequence creation commit failed")
        print(f"Existing maximum TXN_ID: {max_id}")
        print(f"BANK.TXN_ID_SEQ created; first ID: {first_id}")
    except (Exception, KeyboardInterrupt):
        ibm_db.rollback(conn)
        raise
    finally:
        ibm_db.close(conn)


if __name__ == "__main__":
    main()
