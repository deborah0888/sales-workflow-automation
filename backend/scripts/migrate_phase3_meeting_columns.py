"""
One-time migration: add Phase 3 approval columns to the existing `meetings`
table.

Why this script exists:
  This project doesn't use Alembic (see the comment in app/main.py).
  `Base.metadata.create_all()` only creates tables that don't exist yet --
  it does NOT add new columns to a table that's already there. Since the
  `meetings` table already existed before Phase 3, the new columns
  (timezone, approval_reason, approved_at, rejected_at, ics_file,
  download_name, calendar_error, calendar_retry_count) need to be added
  explicitly, once, without touching existing rows.

Usage:
  cd backend
  python scripts/migrate_phase3_meeting_columns.py

Safe to run multiple times: columns that already exist are skipped.
Works for SQLite (dev) and PostgreSQL (prod) via SQLAlchemy's engine.
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy import inspect, text

from app.database.connection import engine

NEW_COLUMNS = [
    ("timezone", "VARCHAR(100) DEFAULT 'UTC'"),
    ("approval_reason", "TEXT"),
    ("approved_at", "TIMESTAMP"),
    ("rejected_at", "TIMESTAMP"),
    ("ics_file", "VARCHAR(500)"),
    ("download_name", "VARCHAR(255)"),
    ("calendar_error", "TEXT"),
    ("calendar_retry_count", "INTEGER DEFAULT 0"),
]


def main():
    inspector = inspect(engine)
    if "meetings" not in inspector.get_table_names():
        print("No 'meetings' table found yet -- nothing to migrate (create_all will create it fresh).")
        return

    existing_columns = {col["name"] for col in inspector.get_columns("meetings")}

    with engine.begin() as conn:
        for column_name, ddl_type in NEW_COLUMNS:
            if column_name in existing_columns:
                print(f"  skip (already exists): {column_name}")
                continue
            print(f"  adding column: {column_name}")
            conn.execute(text(f"ALTER TABLE meetings ADD COLUMN {column_name} {ddl_type}"))

    print("Migration complete.")


if __name__ == "__main__":
    main()
