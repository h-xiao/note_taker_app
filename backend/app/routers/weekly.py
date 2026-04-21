from __future__ import annotations

from collections import defaultdict
from datetime import date, timedelta
from typing import Literal

from fastapi import APIRouter, Query

from app import crud, schemas
from app.db import get_connection

router = APIRouter(prefix="/api/weekly-agenda", tags=["weekly"])


@router.get("", response_model=schemas.WeeklyAgendaResponse)
def get_weekly_agenda(
    group_by: Literal["category", "user"] = Query("category"),
) -> schemas.WeeklyAgendaResponse:
    end_date = date.today()
    start_date = end_date - timedelta(days=6)

    with get_connection() as conn:
        rows = crud.list_weekly_agenda_notes(conn, start_date=start_date, end_date=end_date)

    grouped: dict[str, list[schemas.NoteResponse]] = defaultdict(list)
    for row in rows:
        key = row["category"] if group_by == "category" else row["user_display_name"]
        grouped[str(key)].append(schemas.NoteResponse.model_validate(row))

    groups = [
        schemas.WeeklyGroup(key=group_key, notes=notes)
        for group_key, notes in sorted(grouped.items(), key=lambda item: item[0].lower())
    ]

    return schemas.WeeklyAgendaResponse(
        group_by=group_by,
        start_date=start_date,
        end_date=end_date,
        groups=groups,
    )

