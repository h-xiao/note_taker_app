from __future__ import annotations

import argparse
from pathlib import Path
import sys

import pyodbc

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.config import get_settings  # noqa: E402


def _split_sql_batches(sql_text: str) -> list[str]:
    batches: list[str] = []
    current: list[str] = []

    for line in sql_text.splitlines():
        if line.strip().upper() == "GO":
            batch = "\n".join(current).strip()
            if batch:
                batches.append(batch)
            current = []
        else:
            current.append(line)

    tail = "\n".join(current).strip()
    if tail:
        batches.append(tail)
    return batches


def _run_sql_file(conn: pyodbc.Connection, path: Path, db_name: str) -> None:
    sql_text = path.read_text(encoding="utf-8").replace("notesapp_db", db_name)
    batches = _split_sql_batches(sql_text)
    cursor = conn.cursor()

    for idx, batch in enumerate(batches, start=1):
        cursor.execute(batch)
        while cursor.nextset():
            pass
        print(f"[ok] {path.name}: batch {idx}/{len(batches)}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Initialize notesapp_db schema and seed data.")
    parser.add_argument(
        "--with-seed",
        action="store_true",
        help="Also execute backend/sql/002_seed_demo_data.sql",
    )
    args = parser.parse_args()

    settings = get_settings()
    master_conn_str = settings.build_connection_string(database="master")

    print("Connecting to SQL Server...")
    with pyodbc.connect(master_conn_str, autocommit=True) as conn:
        _run_sql_file(conn, ROOT / "sql" / "001_create_schema.sql", settings.db_database)
        if args.with_seed:
            _run_sql_file(conn, ROOT / "sql" / "002_seed_demo_data.sql", settings.db_database)

    print("Database initialization complete.")


if __name__ == "__main__":
    main()
