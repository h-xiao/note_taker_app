from __future__ import annotations

import json
from datetime import date, datetime
from typing import Any

import pyodbc

from app import schemas
from app.db import fetchall_dict, fetchone_dict
from app.utils import parse_json_list

NOTE_SELECT = """
SELECT
    n.id,
    n.category,
    n.note_date,
    n.content,
    n.include_in_weekly_agenda,
    n.user_id,
    u.display_name AS user_display_name,
    n.company_id,
    c.name AS company_name,
    c.company_type AS company_type,
    n.source_type,
    n.is_archived,
    n.archived_at,
    n.created_at,
    n.updated_at
FROM notes AS n
INNER JOIN note_users AS u ON u.id = n.user_id
LEFT JOIN companies AS c ON c.id = n.company_id
"""


def _parse_note_ids_json(value: Any) -> list[int]:
    if value is None:
        return []

    parsed: Any = value
    if isinstance(value, str):
        if not value.strip():
            return []
        try:
            parsed = json.loads(value)
        except json.JSONDecodeError:
            return []

    if not isinstance(parsed, list):
        parsed = [parsed]

    seen: set[int] = set()
    note_ids: list[int] = []
    for item in parsed:
        try:
            note_id = int(item)
        except (TypeError, ValueError):
            continue
        if note_id in seen:
            continue
        seen.add(note_id)
        note_ids.append(note_id)
    return note_ids


def get_user_by_id(conn: pyodbc.Connection, user_id: int) -> dict[str, Any] | None:
    cursor = conn.cursor()
    cursor.execute(
        "SELECT id, display_name, created_at FROM note_users WHERE id = ?",
        user_id,
    )
    return fetchone_dict(cursor)


def list_users(conn: pyodbc.Connection) -> list[dict[str, Any]]:
    cursor = conn.cursor()
    cursor.execute(
        """
        SELECT id, display_name
        FROM note_users
        ORDER BY display_name ASC
        """
    )
    return fetchall_dict(cursor)


def get_or_create_user(conn: pyodbc.Connection, display_name: str) -> int:
    cursor = conn.cursor()
    cursor.execute(
        "SELECT id FROM note_users WHERE display_name = ?",
        display_name,
    )
    row = cursor.fetchone()
    if row:
        return int(row[0])

    cursor.execute(
        """
        INSERT INTO note_users (display_name)
        OUTPUT INSERTED.id
        VALUES (?)
        """,
        display_name,
    )
    inserted = cursor.fetchone()
    if not inserted or inserted[0] is None:
        raise RuntimeError("Failed to create user.")
    return int(inserted[0])


def get_company_by_id(conn: pyodbc.Connection, company_id: int) -> dict[str, Any] | None:
    cursor = conn.cursor()
    cursor.execute(
        """
        SELECT id, name, company_type, is_archived, archived_at, created_at
        FROM companies
        WHERE id = ?
        """,
        company_id,
    )
    return fetchone_dict(cursor)


def list_companies(
    conn: pyodbc.Connection,
    company_type: schemas.CompanyType | None = None,
    *,
    include_archived: bool = False,
) -> list[dict[str, Any]]:
    cursor = conn.cursor()
    if company_type:
        if include_archived:
            cursor.execute(
                """
                SELECT id, name, company_type, is_archived, archived_at
                FROM companies
                WHERE company_type = ?
                ORDER BY is_archived ASC, name ASC
                """,
                company_type.value,
            )
        else:
            cursor.execute(
                """
                SELECT id, name, company_type, is_archived, archived_at
                FROM companies
                WHERE company_type = ? AND is_archived = 0
                ORDER BY name ASC
                """,
                company_type.value,
            )
    else:
        if include_archived:
            cursor.execute(
                """
                SELECT id, name, company_type, is_archived, archived_at
                FROM companies
                ORDER BY company_type ASC, is_archived ASC, name ASC
                """
            )
        else:
            cursor.execute(
                """
                SELECT id, name, company_type, is_archived, archived_at
                FROM companies
                WHERE is_archived = 0
                ORDER BY company_type ASC, name ASC
                """
            )
    return fetchall_dict(cursor)


def get_or_create_company(
    conn: pyodbc.Connection, name: str, company_type: schemas.CompanyType
) -> int:
    cursor = conn.cursor()
    cursor.execute(
        """
        SELECT id, is_archived
        FROM companies
        WHERE name = ? AND company_type = ?
        """,
        name,
        company_type.value,
    )
    row = cursor.fetchone()
    if row:
        company_id = int(row[0])
        is_archived = bool(row[1])
        if is_archived:
            cursor.execute(
                """
                UPDATE companies
                SET is_archived = 0, archived_at = NULL
                WHERE id = ?
                """,
                company_id,
            )
        return company_id

    cursor.execute(
        """
        INSERT INTO companies (name, company_type)
        OUTPUT INSERTED.id
        VALUES (?, ?)
        """,
        name,
        company_type.value,
    )
    inserted = cursor.fetchone()
    if not inserted or inserted[0] is None:
        raise RuntimeError("Failed to create company.")
    return int(inserted[0])


def get_company_usage(conn: pyodbc.Connection, company_id: int) -> dict[str, Any]:
    company = get_company_by_id(conn, company_id)
    if not company:
        raise ValueError(f"Company {company_id} was not found.")

    cursor = conn.cursor()
    cursor.execute("SELECT COUNT(*) FROM notes WHERE company_id = ?", company_id)
    note_count = int(cursor.fetchone()[0])

    cursor.execute(
        "SELECT COUNT(*) FROM quarterly_summaries WHERE company_id = ?",
        company_id,
    )
    quarterly_summary_count = int(cursor.fetchone()[0])

    return {
        "company_id": company_id,
        "company_name": str(company["name"]),
        "company_type": str(company["company_type"]),
        "is_archived": bool(company["is_archived"]),
        "note_count": note_count,
        "quarterly_summary_count": quarterly_summary_count,
        "has_links": (note_count + quarterly_summary_count) > 0,
    }


def archive_company(
    conn: pyodbc.Connection,
    company_id: int,
    *,
    confirm_linked: bool = False,
) -> tuple[dict[str, Any], dict[str, Any]]:
    usage = get_company_usage(conn, company_id)
    if usage["has_links"] and not confirm_linked:
        raise PermissionError(
            "Company has linked notes/summaries and requires explicit confirmation to archive."
        )

    cursor = conn.cursor()
    cursor.execute(
        """
        UPDATE companies
        SET
            is_archived = 1,
            archived_at = COALESCE(archived_at, SYSUTCDATETIME())
        WHERE id = ?
        """,
        company_id,
    )
    if cursor.rowcount == 0:
        raise ValueError(f"Company {company_id} was not found.")

    updated = get_company_by_id(conn, company_id)
    if not updated:
        raise RuntimeError("Failed to reload archived company.")
    return updated, usage


def unarchive_company(conn: pyodbc.Connection, company_id: int) -> dict[str, Any]:
    cursor = conn.cursor()
    cursor.execute(
        """
        UPDATE companies
        SET
            is_archived = 0,
            archived_at = NULL
        WHERE id = ?
        """,
        company_id,
    )
    if cursor.rowcount == 0:
        raise ValueError(f"Company {company_id} was not found.")

    updated = get_company_by_id(conn, company_id)
    if not updated:
        raise RuntimeError("Failed to reload unarchived company.")
    return updated


def category_to_company_type(category: schemas.NoteCategory) -> schemas.CompanyType:
    if category == schemas.NoteCategory.DEAL_PIPELINE:
        return schemas.CompanyType.DEAL_PIPELINE
    if category == schemas.NoteCategory.PORTFOLIO:
        return schemas.CompanyType.PORTFOLIO
    raise ValueError("Weekly generic notes do not map to a company type.")


def resolve_user_id(
    conn: pyodbc.Connection,
    user_id: int | None,
    user_display_name: str | None,
) -> int:
    if user_id is not None:
        existing = get_user_by_id(conn, user_id)
        if not existing:
            raise ValueError(f"User {user_id} was not found.")
        return user_id

    if not user_display_name:
        raise ValueError("user_display_name is required when user_id is not provided.")

    return get_or_create_user(conn, user_display_name)


def resolve_company_id(
    conn: pyodbc.Connection,
    category: schemas.NoteCategory,
    company_id: int | None,
    company_name: str | None,
) -> int | None:
    if category == schemas.NoteCategory.WEEKLY_GENERIC:
        return None

    expected_type = category_to_company_type(category)
    if company_id is not None:
        existing = get_company_by_id(conn, company_id)
        if not existing:
            raise ValueError(f"Company {company_id} was not found.")
        if bool(existing["is_archived"]):
            raise ValueError(f"Company {company_id} is archived and cannot be used for new notes.")
        if existing["company_type"] != expected_type.value:
            raise ValueError(
                f"Company {company_id} type '{existing['company_type']}' does not match note category '{category.value}'."
            )
        return company_id

    if not company_name:
        raise ValueError("company_name is required for deal pipeline or portfolio notes.")

    return get_or_create_company(conn, company_name, expected_type)


def insert_note(
    conn: pyodbc.Connection,
    *,
    category: schemas.NoteCategory,
    note_date: date,
    content: str,
    include_in_weekly_agenda: bool,
    user_id: int,
    company_id: int | None,
    source_type: schemas.SourceType,
) -> int:
    cursor = conn.cursor()
    cursor.execute(
        """
        INSERT INTO notes (
            category,
            note_date,
            content,
            include_in_weekly_agenda,
            user_id,
            company_id,
            source_type
        )
        OUTPUT INSERTED.id
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        category.value,
        note_date,
        content,
        int(include_in_weekly_agenda),
        user_id,
        company_id,
        source_type.value,
    )
    inserted = cursor.fetchone()
    if not inserted or inserted[0] is None:
        raise RuntimeError("Failed to create note.")
    return int(inserted[0])


def get_note_by_id(conn: pyodbc.Connection, note_id: int) -> dict[str, Any] | None:
    cursor = conn.cursor()
    cursor.execute(
        NOTE_SELECT + " WHERE n.id = ?",
        note_id,
    )
    return fetchone_dict(cursor)


def list_notes(
    conn: pyodbc.Connection,
    *,
    start_date: date | None = None,
    end_date: date | None = None,
    category: schemas.NoteCategory | None = None,
    user_id: int | None = None,
    user_name: str | None = None,
    company_id: int | None = None,
    search: str | None = None,
    note_status: schemas.NoteStatus = schemas.NoteStatus.ACTIVE,
    include_archived_companies: bool = False,
) -> list[dict[str, Any]]:
    clauses: list[str] = []
    params: list[Any] = []

    if note_status == schemas.NoteStatus.ACTIVE:
        clauses.append("n.is_archived = 0")
    elif note_status == schemas.NoteStatus.ARCHIVED:
        clauses.append("n.is_archived = 1")

    if start_date:
        clauses.append("n.note_date >= ?")
        params.append(start_date)
    if end_date:
        clauses.append("n.note_date <= ?")
        params.append(end_date)
    if category:
        clauses.append("n.category = ?")
        params.append(category.value)
    if user_id:
        clauses.append("n.user_id = ?")
        params.append(user_id)
    if user_name:
        clauses.append("u.display_name LIKE ?")
        params.append(f"%{user_name}%")
    if company_id:
        clauses.append("n.company_id = ?")
        params.append(company_id)
    if search:
        clauses.append("n.content LIKE ?")
        params.append(f"%{search}%")
    if not include_archived_companies and note_status == schemas.NoteStatus.ACTIVE:
        clauses.append("(n.company_id IS NULL OR c.is_archived = 0)")

    sql = NOTE_SELECT
    if clauses:
        sql += " WHERE " + " AND ".join(clauses)
    sql += " ORDER BY n.note_date DESC, n.created_at DESC"

    cursor = conn.cursor()
    cursor.execute(sql, *params)
    return fetchall_dict(cursor)


def update_note(
    conn: pyodbc.Connection,
    note_id: int,
    *,
    category: schemas.NoteCategory,
    note_date: date,
    content: str,
    include_in_weekly_agenda: bool,
    user_id: int,
    company_id: int | None,
    source_type: schemas.SourceType,
) -> None:
    cursor = conn.cursor()
    cursor.execute(
        """
        UPDATE notes
        SET
            category = ?,
            note_date = ?,
            content = ?,
            include_in_weekly_agenda = ?,
            user_id = ?,
            company_id = ?,
            source_type = ?,
            updated_at = SYSUTCDATETIME()
        WHERE id = ?
        """,
        category.value,
        note_date,
        content,
        int(include_in_weekly_agenda),
        user_id,
        company_id,
        source_type.value,
        note_id,
    )
    if cursor.rowcount == 0:
        raise ValueError(f"Note {note_id} was not found.")


def _json_safe(value: Any) -> Any:
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    return str(value)


def insert_note_edit_audit(
    conn: pyodbc.Connection,
    *,
    note_id: int,
    edited_by_user_id: int,
    changes: list[dict[str, Any]],
) -> int:
    payload = [
        {
            "field": str(change.get("field", "")),
            "old_value": _json_safe(change.get("old_value")),
            "new_value": _json_safe(change.get("new_value")),
        }
        for change in changes
    ]
    cursor = conn.cursor()
    cursor.execute(
        """
        INSERT INTO note_edit_audit (
            note_id,
            edited_by_user_id,
            changes_json
        )
        OUTPUT INSERTED.id
        VALUES (?, ?, ?)
        """,
        note_id,
        edited_by_user_id,
        json.dumps(payload, ensure_ascii=True),
    )
    inserted = cursor.fetchone()
    if not inserted or inserted[0] is None:
        raise RuntimeError("Failed to create note audit entry.")
    return int(inserted[0])


def list_note_edit_history(conn: pyodbc.Connection, note_id: int) -> list[dict[str, Any]]:
    cursor = conn.cursor()
    cursor.execute(
        """
        SELECT
            a.id,
            a.note_id,
            a.edited_at,
            a.edited_by_user_id,
            u.display_name AS edited_by_display_name,
            a.changes_json
        FROM note_edit_audit AS a
        INNER JOIN note_users AS u ON u.id = a.edited_by_user_id
        WHERE a.note_id = ?
        ORDER BY a.edited_at DESC, a.id DESC
        """,
        note_id,
    )
    rows = fetchall_dict(cursor)
    for row in rows:
        raw = row.pop("changes_json", None)
        if isinstance(raw, str) and raw.strip():
            try:
                parsed = json.loads(raw)
                row["changes"] = parsed if isinstance(parsed, list) else []
            except json.JSONDecodeError:
                row["changes"] = []
        else:
            row["changes"] = []
    return rows


def archive_note(conn: pyodbc.Connection, note_id: int) -> dict[str, Any]:
    cursor = conn.cursor()
    cursor.execute(
        """
        UPDATE notes
        SET
            is_archived = 1,
            archived_at = COALESCE(archived_at, SYSUTCDATETIME()),
            updated_at = SYSUTCDATETIME()
        WHERE id = ?
        """,
        note_id,
    )
    if cursor.rowcount == 0:
        raise ValueError(f"Note {note_id} was not found.")

    updated = get_note_by_id(conn, note_id)
    if not updated:
        raise RuntimeError("Failed to reload archived note.")
    return updated


def unarchive_note(conn: pyodbc.Connection, note_id: int) -> dict[str, Any]:
    cursor = conn.cursor()
    cursor.execute(
        """
        UPDATE notes
        SET
            is_archived = 0,
            archived_at = NULL,
            updated_at = SYSUTCDATETIME()
        WHERE id = ?
        """,
        note_id,
    )
    if cursor.rowcount == 0:
        raise ValueError(f"Note {note_id} was not found.")

    updated = get_note_by_id(conn, note_id)
    if not updated:
        raise RuntimeError("Failed to reload unarchived note.")
    return updated


def list_weekly_agenda_notes(
    conn: pyodbc.Connection,
    *,
    start_date: date,
    end_date: date,
) -> list[dict[str, Any]]:
    cursor = conn.cursor()
    cursor.execute(
        NOTE_SELECT
        + """
        WHERE
            n.is_archived = 0
            AND
            n.include_in_weekly_agenda = 1
            AND n.note_date >= ?
            AND n.note_date <= ?
        ORDER BY n.note_date DESC, n.created_at DESC
        """,
        start_date,
        end_date,
    )
    return fetchall_dict(cursor)


def list_quarterly_notes(
    conn: pyodbc.Connection,
    *,
    company_id: int,
    start_date: date,
    end_date: date,
) -> list[dict[str, Any]]:
    cursor = conn.cursor()
    cursor.execute(
        NOTE_SELECT
        + """
        WHERE
            n.is_archived = 0
            AND
            n.category = 'portfolio'
            AND n.company_id = ?
            AND n.note_date >= ?
            AND n.note_date <= ?
        ORDER BY n.note_date ASC, n.created_at ASC
        """,
        company_id,
        start_date,
        end_date,
    )
    return fetchall_dict(cursor)


def get_quarterly_summary(
    conn: pyodbc.Connection,
    *,
    company_id: int,
    year: int,
    quarter: int,
) -> dict[str, Any] | None:
    cursor = conn.cursor()
    cursor.execute(
        """
        SELECT
            qs.id,
            qs.company_id,
            c.name AS company_name,
            qs.[year],
            qs.[quarter],
            qs.summary_text,
            qs.sentiment,
            qs.themes_json,
            qs.risks_json,
            qs.note_ids_json,
            qs.generated_at,
            qs.model_name
        FROM quarterly_summaries AS qs
        INNER JOIN companies AS c ON c.id = qs.company_id
        WHERE qs.company_id = ? AND qs.[year] = ? AND qs.[quarter] = ?
        """,
        company_id,
        year,
        quarter,
    )
    row = fetchone_dict(cursor)
    if not row:
        return None

    row["year"] = int(row["year"])
    row["quarter"] = int(row["quarter"])
    row["themes"] = parse_json_list(row.pop("themes_json", None))
    row["risks"] = parse_json_list(row.pop("risks_json", None))
    row["note_ids"] = _parse_note_ids_json(row.pop("note_ids_json", None))
    return row


def upsert_quarterly_summary(
    conn: pyodbc.Connection,
    *,
    company_id: int,
    year: int,
    quarter: int,
    summary_text: str,
    sentiment: schemas.Sentiment,
    themes: list[str],
    risks: list[str],
    note_ids: list[int],
    model_name: str,
) -> dict[str, Any]:
    cursor = conn.cursor()
    cursor.execute(
        """
        SELECT id
        FROM quarterly_summaries
        WHERE company_id = ? AND [year] = ? AND [quarter] = ?
        """,
        company_id,
        year,
        quarter,
    )
    existing = cursor.fetchone()
    themes_json = json.dumps(themes)
    risks_json = json.dumps(risks)
    normalized_note_ids = [int(note_id) for note_id in note_ids]
    note_ids_json = json.dumps(list(dict.fromkeys(normalized_note_ids)))

    if existing:
        summary_id = int(existing[0])
        cursor.execute(
            """
            UPDATE quarterly_summaries
            SET
                summary_text = ?,
                sentiment = ?,
                themes_json = ?,
                risks_json = ?,
                note_ids_json = ?,
                model_name = ?,
                generated_at = SYSUTCDATETIME()
            WHERE id = ?
            """,
            summary_text,
            sentiment.value,
            themes_json,
            risks_json,
            note_ids_json,
            model_name,
            summary_id,
        )
    else:
        cursor.execute(
            """
            INSERT INTO quarterly_summaries (
                company_id,
                [year],
                [quarter],
                summary_text,
                sentiment,
                themes_json,
                risks_json,
                note_ids_json,
                model_name
            )
            OUTPUT INSERTED.id
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            company_id,
            year,
            quarter,
            summary_text,
            sentiment.value,
            themes_json,
            risks_json,
            note_ids_json,
            model_name,
        )
        inserted = cursor.fetchone()
        if not inserted or inserted[0] is None:
            raise RuntimeError("Failed to create quarterly summary.")
        summary_id = int(inserted[0])

    cursor.execute(
        """
        SELECT
            qs.id,
            qs.company_id,
            c.name AS company_name,
            qs.[year],
            qs.[quarter],
            qs.summary_text,
            qs.sentiment,
            qs.themes_json,
            qs.risks_json,
            qs.note_ids_json,
            qs.generated_at,
            qs.model_name
        FROM quarterly_summaries AS qs
        INNER JOIN companies AS c ON c.id = qs.company_id
        WHERE qs.id = ?
        """,
        summary_id,
    )
    row = fetchone_dict(cursor)
    if not row:
        raise RuntimeError("Failed to load saved quarterly summary.")

    row["year"] = int(row["year"])
    row["quarter"] = int(row["quarter"])
    row["themes"] = parse_json_list(row.pop("themes_json", None))
    row["risks"] = parse_json_list(row.pop("risks_json", None))
    row["note_ids"] = _parse_note_ids_json(row.pop("note_ids_json", None))
    return row
