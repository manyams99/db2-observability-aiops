from pathlib import Path

import ibm_db
from dotenv import dotenv_values


# Load configuration from the project directory
PROJECT_DIR = Path(__file__).resolve().parent.parent
config = dotenv_values(PROJECT_DIR / ".env", interpolate=False)


def get_connection():
    """Establish and return a Db2 database connection."""

    database = "LABDB"
    hostname = "127.0.0.1"
    port = "50000"

    username = config["DB2INSTANCE"]
    password = config["DB2INST1_PASSWORD"]

    connection_string = (
        f"DATABASE={database};"
        f"HOSTNAME={hostname};"
        f"PORT={port};"
        "PROTOCOL=TCPIP;"
        f"UID={username};"
        f"PWD={password};"
    )

    return ibm_db.connect(connection_string, "", "")


def test_connection():
    """Validate connectivity and available tables."""

    conn = get_connection()

    try:
        print("Connected to Db2 successfully!")

        sql = """
            SELECT TABNAME
            FROM SYSCAT.TABLES
            WHERE TABSCHEMA = 'BANK'
            ORDER BY TABNAME
        """

        stmt = ibm_db.exec_immediate(conn, sql)

        print("\nTables in BANK schema:")

        row = ibm_db.fetch_assoc(stmt)

        while row:
            print(row["TABNAME"])
            row = ibm_db.fetch_assoc(stmt)

    finally:
        ibm_db.close(conn)
        print("\nConnection closed.")


if __name__ == "__main__":
    test_connection()