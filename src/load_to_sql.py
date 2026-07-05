"""
Loads trades, settlements, reference data, and the exception log into SQLite
staging tables, and writes an audit log entry for the pipeline run.
"""
import sqlite3
import pandas as pd
from datetime import datetime

DB_PATH = "db/reconciliation.db"


def main():
    import os
    os.makedirs("db", exist_ok=True)

    conn = sqlite3.connect(DB_PATH)
    with open("sql/create_tables.sql") as f:
        conn.executescript(f.read())

    trades = pd.read_csv("data/raw/trades.csv")
    settlements = pd.read_csv("data/raw/settlements.csv")
    clients = pd.read_csv("data/raw/client_reference.csv")
    instruments = pd.read_csv("data/raw/instrument_reference.csv")
    fx = pd.read_csv("data/raw/fx_rates.csv")
    exceptions = pd.read_csv("data/processed/exception_log.csv")

    trades.to_sql("trades_stg", conn, if_exists="replace", index=False)
    settlements.to_sql("settlements_stg", conn, if_exists="replace", index=False)
    clients.to_sql("client_reference", conn, if_exists="replace", index=False)
    instruments.to_sql("instrument_reference", conn, if_exists="replace", index=False)
    fx.to_sql("fx_rates", conn, if_exists="replace", index=False)
    exceptions.to_sql("exception_log", conn, if_exists="replace", index=False)

    auto_count = len(exceptions[exceptions["decision"] == "auto_resolved"])
    queue_count = len(exceptions[exceptions["decision"] == "analyst_queue"])

    conn.execute("""
        INSERT INTO automation_audit_log
        (run_timestamp, files_processed, trades_loaded, settlements_loaded,
         exceptions_created, auto_resolved, analyst_queue, status)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
    """, (datetime.now().isoformat(), 5, len(trades), len(settlements),
          len(exceptions), auto_count, queue_count, "success"))

    conn.commit()
    conn.close()
    print(f"Loaded into {DB_PATH}: {len(trades)} trades, {len(settlements)} settlements, {len(exceptions)} exceptions.")


if __name__ == "__main__":
    main()
