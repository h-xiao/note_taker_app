from __future__ import annotations

import argparse
from pathlib import Path
import sys
import xml.etree.ElementTree as ET
import zipfile

import pyodbc

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.config import get_settings  # noqa: E402

NS = {
    "x": "http://schemas.openxmlformats.org/spreadsheetml/2006/main",
    "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
}


def _load_shared_strings(zf: zipfile.ZipFile) -> list[str]:
    if "xl/sharedStrings.xml" not in zf.namelist():
        return []

    root = ET.fromstring(zf.read("xl/sharedStrings.xml"))
    values: list[str] = []
    for si in root.findall("x:si", NS):
        text_nodes = [t.text or "" for t in si.findall(".//x:t", NS)]
        values.append("".join(text_nodes))
    return values


def _resolve_sheet_path(zf: zipfile.ZipFile, sheet_name: str | None) -> tuple[str, str]:
    workbook_root = ET.fromstring(zf.read("xl/workbook.xml"))
    rels_root = ET.fromstring(zf.read("xl/_rels/workbook.xml.rels"))
    rel_map = {rel.attrib["Id"]: rel.attrib["Target"] for rel in rels_root}

    available: list[tuple[str, str]] = []
    for sheet in workbook_root.findall("x:sheets/x:sheet", NS):
        name = sheet.attrib.get("name", "")
        rid = sheet.attrib.get(
            "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id", ""
        )
        target = rel_map.get(rid, "")
        if not target.startswith("/"):
            target = "xl/" + target
        available.append((name, target))

    if not available:
        raise RuntimeError("No worksheets found in workbook.")

    if sheet_name:
        for name, path in available:
            if name == sheet_name:
                return name, path
        names = ", ".join(name for name, _ in available)
        raise RuntimeError(f"Sheet '{sheet_name}' not found. Available: {names}")

    return available[0]


def _read_sheet_rows(xlsx_path: Path, sheet_name: str | None) -> tuple[str, list[list[str]]]:
    with zipfile.ZipFile(xlsx_path, "r") as zf:
        shared_strings = _load_shared_strings(zf)
        resolved_sheet_name, sheet_path = _resolve_sheet_path(zf, sheet_name)
        sheet_root = ET.fromstring(zf.read(sheet_path))

    rows: list[list[str]] = []
    for row in sheet_root.findall("x:sheetData/x:row", NS):
        parsed_row: list[str] = []
        for cell in row.findall("x:c", NS):
            cell_type = cell.attrib.get("t")
            inline = cell.find("x:is/x:t", NS)
            value_node = cell.find("x:v", NS)

            value = ""
            if cell_type == "s" and value_node is not None and value_node.text:
                idx = int(value_node.text)
                value = shared_strings[idx] if 0 <= idx < len(shared_strings) else ""
            elif cell_type == "inlineStr" and inline is not None and inline.text:
                value = inline.text
            elif value_node is not None and value_node.text:
                value = value_node.text

            parsed_row.append(value.strip())

        rows.append(parsed_row)

    return resolved_sheet_name, rows


def _extract_company_names(rows: list[list[str]], explicit_column: str | None) -> list[str]:
    if not rows:
        raise RuntimeError("Worksheet is empty.")

    header = rows[0]
    lower_header = [h.strip().lower() for h in header]

    target_idx: int | None = None
    if explicit_column:
        explicit_lower = explicit_column.strip().lower()
        if explicit_lower in lower_header:
            target_idx = lower_header.index(explicit_lower)
        else:
            raise RuntimeError(
                f"Column '{explicit_column}' not found. Available columns: {header}"
            )
    else:
        for idx, col in enumerate(lower_header):
            if "company" in col and "name" in col:
                target_idx = idx
                break
        if target_idx is None:
            for idx, col in enumerate(lower_header):
                if "company" in col:
                    target_idx = idx
                    break
        if target_idx is None:
            target_idx = 0

    names: list[str] = []
    seen: set[str] = set()
    for row in rows[1:]:
        if target_idx >= len(row):
            continue
        name = row[target_idx].strip()
        if not name:
            continue
        key = name.lower()
        if key in seen:
            continue
        seen.add(key)
        names.append(name)

    if not names:
        raise RuntimeError("No company names found in the selected column.")

    return names


def _sync_portfolio_companies(
    conn: pyodbc.Connection,
    incoming_names: list[str],
    *,
    skip_archive_linked: bool = True,
) -> dict[str, int]:
    cursor = conn.cursor()

    cursor.execute("CREATE TABLE #incoming_companies (name NVARCHAR(255) PRIMARY KEY)")
    for name in incoming_names:
        cursor.execute("INSERT INTO #incoming_companies (name) VALUES (?)", name)

    cursor.execute(
        """
        INSERT INTO companies (name, company_type)
        SELECT i.name, 'portfolio'
        FROM #incoming_companies AS i
        WHERE NOT EXISTS (
            SELECT 1
            FROM companies AS c
            WHERE c.company_type = 'portfolio' AND c.name = i.name
        )
        """
    )
    inserted = cursor.rowcount if cursor.rowcount != -1 else 0

    cursor.execute(
        """
        UPDATE c
        SET
            c.is_archived = 0,
            c.archived_at = NULL
        FROM companies AS c
        INNER JOIN #incoming_companies AS i ON i.name = c.name
        WHERE
            c.company_type = 'portfolio'
            AND c.is_archived = 1
        """
    )
    reactivated = cursor.rowcount if cursor.rowcount != -1 else 0

    if skip_archive_linked:
        cursor.execute(
            """
        UPDATE c
        SET
            c.is_archived = 1,
            c.archived_at = COALESCE(c.archived_at, SYSUTCDATETIME())
        FROM companies AS c
        LEFT JOIN #incoming_companies AS i ON i.name = c.name
        WHERE
            c.company_type = 'portfolio'
            AND i.name IS NULL
            AND c.is_archived = 0
            AND NOT EXISTS (
                SELECT 1
                FROM notes AS n
                WHERE n.company_id = c.id
            )
            AND NOT EXISTS (
                SELECT 1
                FROM quarterly_summaries AS qs
                WHERE qs.company_id = c.id
            )
        """
        )
        archived = cursor.rowcount if cursor.rowcount != -1 else 0

        cursor.execute(
            """
            SELECT COUNT(*)
            FROM companies AS c
            LEFT JOIN #incoming_companies AS i ON i.name = c.name
            WHERE
                c.company_type = 'portfolio'
                AND i.name IS NULL
                AND c.is_archived = 0
                AND (
                    EXISTS (SELECT 1 FROM notes AS n WHERE n.company_id = c.id)
                    OR EXISTS (SELECT 1 FROM quarterly_summaries AS qs WHERE qs.company_id = c.id)
                )
            """
        )
        linked_skipped = int(cursor.fetchone()[0])
    else:
        cursor.execute(
            """
            UPDATE c
            SET
                c.is_archived = 1,
                c.archived_at = COALESCE(c.archived_at, SYSUTCDATETIME())
            FROM companies AS c
            LEFT JOIN #incoming_companies AS i ON i.name = c.name
            WHERE
                c.company_type = 'portfolio'
                AND i.name IS NULL
                AND c.is_archived = 0
            """
        )
        archived = cursor.rowcount if cursor.rowcount != -1 else 0
        linked_skipped = 0

    cursor.execute(
        "SELECT COUNT(*) FROM companies WHERE company_type = 'portfolio' AND is_archived = 0"
    )
    final_active_count = int(cursor.fetchone()[0])

    cursor.execute("SELECT COUNT(*) FROM companies WHERE company_type = 'portfolio'")
    final_total_count = int(cursor.fetchone()[0])

    return {
        "inserted": int(inserted),
        "reactivated": int(reactivated),
        "archived": int(archived),
        "linked_skipped": int(linked_skipped),
        "final_active_count": final_active_count,
        "final_total_count": final_total_count,
    }


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Replace portfolio company list from an Excel workbook."
    )
    parser.add_argument("xlsx_path", help="Path to .xlsx file")
    parser.add_argument(
        "--sheet",
        default=None,
        help="Worksheet name (defaults to first sheet)",
    )
    parser.add_argument(
        "--column",
        default=None,
        help="Header name for company column (defaults to best-match)",
    )
    parser.add_argument(
        "--archive-linked",
        action="store_true",
        help="Archive stale companies even if they have linked notes/summaries.",
    )
    args = parser.parse_args()

    xlsx_path = Path(args.xlsx_path)
    if not xlsx_path.exists():
        raise SystemExit(f"File not found: {xlsx_path}")

    sheet_name, rows = _read_sheet_rows(xlsx_path, args.sheet)
    companies = _extract_company_names(rows, args.column)

    settings = get_settings()
    conn_str = settings.build_connection_string()

    with pyodbc.connect(conn_str) as conn:
        try:
            stats = _sync_portfolio_companies(
                conn,
                companies,
                skip_archive_linked=not args.archive_linked,
            )
            conn.commit()
        except Exception:
            conn.rollback()
            raise

    print(f"Workbook: {xlsx_path}")
    print(f"Sheet: {sheet_name}")
    print(f"Incoming portfolio companies: {len(companies)}")
    print(f"Inserted: {stats['inserted']}")
    print(f"Reactivated: {stats['reactivated']}")
    print(f"Archived stale: {stats['archived']}")
    print(f"Stale with links skipped: {stats['linked_skipped']}")
    print(f"Final active portfolio companies: {stats['final_active_count']}")
    print(f"Final total portfolio companies: {stats['final_total_count']}")


if __name__ == "__main__":
    main()
