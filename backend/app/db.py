from __future__ import annotations

from contextlib import contextmanager
from threading import Lock
from typing import Any, Iterator

import pyodbc

from app.config import get_settings

_schema_ready = False
_schema_lock = Lock()


def _row_to_dict(cursor: pyodbc.Cursor, row: pyodbc.Row) -> dict[str, Any]:
    return {col[0]: row[idx] for idx, col in enumerate(cursor.description or [])}


def fetchone_dict(cursor: pyodbc.Cursor) -> dict[str, Any] | None:
    row = cursor.fetchone()
    if row is None:
        return None
    return _row_to_dict(cursor, row)


def fetchall_dict(cursor: pyodbc.Cursor) -> list[dict[str, Any]]:
    rows = cursor.fetchall()
    return [_row_to_dict(cursor, row) for row in rows]


def _ensure_runtime_schema(conn: pyodbc.Connection) -> None:
    global _schema_ready
    if _schema_ready:
        return

    with _schema_lock:
        if _schema_ready:
            return

        cursor = conn.cursor()
        cursor.execute(
            """
            IF COL_LENGTH('dbo.companies', 'is_archived') IS NULL
            BEGIN
                ALTER TABLE dbo.companies
                    ADD is_archived BIT NOT NULL CONSTRAINT DF_companies_is_archived DEFAULT 0;
            END;

            IF COL_LENGTH('dbo.companies', 'archived_at') IS NULL
            BEGIN
                ALTER TABLE dbo.companies
                    ADD archived_at DATETIME2 NULL;
            END;

            IF NOT EXISTS (
                SELECT 1
                FROM sys.indexes
                WHERE name = N'IX_companies_type_archived_name'
                  AND object_id = OBJECT_ID(N'dbo.companies')
            )
            BEGIN
                CREATE INDEX IX_companies_type_archived_name
                    ON dbo.companies (company_type, is_archived, name);
            END;

            IF OBJECT_ID(N'dbo.note_edit_audit', N'U') IS NULL
            BEGIN
                CREATE TABLE dbo.note_edit_audit (
                    id BIGINT IDENTITY(1,1) PRIMARY KEY,
                    note_id BIGINT NOT NULL,
                    edited_at DATETIME2 NOT NULL CONSTRAINT DF_note_edit_audit_edited_at DEFAULT SYSUTCDATETIME(),
                    edited_by_user_id INT NOT NULL,
                    changes_json NVARCHAR(MAX) NOT NULL,
                    CONSTRAINT FK_note_edit_audit_note FOREIGN KEY (note_id) REFERENCES dbo.notes(id),
                    CONSTRAINT FK_note_edit_audit_user FOREIGN KEY (edited_by_user_id) REFERENCES dbo.note_users(id)
                );
            END;

            IF NOT EXISTS (
                SELECT 1
                FROM sys.indexes
                WHERE name = N'IX_note_edit_audit_note_edited_at'
                  AND object_id = OBJECT_ID(N'dbo.note_edit_audit')
            )
            BEGIN
                CREATE INDEX IX_note_edit_audit_note_edited_at
                    ON dbo.note_edit_audit (note_id, edited_at DESC);
            END;

            IF COL_LENGTH('dbo.notes', 'is_archived') IS NULL
            BEGIN
                ALTER TABLE dbo.notes
                    ADD is_archived BIT NOT NULL CONSTRAINT DF_notes_is_archived DEFAULT 0;
            END;

            IF COL_LENGTH('dbo.notes', 'archived_at') IS NULL
            BEGIN
                ALTER TABLE dbo.notes
                    ADD archived_at DATETIME2 NULL;
            END;

            IF NOT EXISTS (
                SELECT 1
                FROM sys.indexes
                WHERE name = N'IX_notes_archived_date'
                  AND object_id = OBJECT_ID(N'dbo.notes')
            )
            BEGIN
                CREATE INDEX IX_notes_archived_date
                    ON dbo.notes (is_archived, note_date DESC, created_at DESC);
            END;

            IF COL_LENGTH('dbo.quarterly_summaries', 'note_ids_json') IS NULL
            BEGIN
                ALTER TABLE dbo.quarterly_summaries
                    ADD note_ids_json NVARCHAR(MAX) NULL;
            END;
            """
        )
        conn.commit()
        _schema_ready = True


@contextmanager
def get_connection(database: str | None = None) -> Iterator[pyodbc.Connection]:
    settings = get_settings()
    conn = pyodbc.connect(settings.build_connection_string(database=database))
    try:
        _ensure_runtime_schema(conn)
        yield conn
    finally:
        conn.close()
