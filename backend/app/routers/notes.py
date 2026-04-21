from __future__ import annotations

from datetime import date

from fastapi import APIRouter, File, Form, HTTPException, Query, UploadFile, status

from app import crud, schemas
from app.config import get_settings
from app.db import get_connection
from app.services.text_extract import (
    FileTextExtractionError,
    OcrDependencyError,
    SUPPORTED_UPLOAD_EXTENSIONS,
    extract_text_from_upload,
)

router = APIRouter(prefix="/api/notes", tags=["notes"])


def _note_or_404(conn, note_id: int) -> dict:
    note = crud.get_note_by_id(conn, note_id)
    if not note:
        raise HTTPException(status_code=404, detail=f"Note {note_id} was not found.")
    return note


def _build_note_change_log(existing: dict, *, updated: dict) -> list[dict]:
    pairs = [
        ("category", existing.get("category"), updated["category"]),
        ("note_date", existing.get("note_date"), updated["note_date"]),
        ("content", existing.get("content"), updated["content"]),
        (
            "include_in_weekly_agenda",
            bool(existing.get("include_in_weekly_agenda")),
            bool(updated["include_in_weekly_agenda"]),
        ),
        ("user_id", int(existing.get("user_id")), int(updated["user_id"])),
        (
            "company_id",
            int(existing["company_id"]) if existing.get("company_id") is not None else None,
            updated["company_id"],
        ),
        ("source_type", existing.get("source_type"), updated["source_type"]),
    ]
    changes: list[dict] = []
    for field, old_value, new_value in pairs:
        if old_value != new_value:
            changes.append(
                {
                    "field": field,
                    "old_value": old_value,
                    "new_value": new_value,
                }
            )
    return changes


def _to_note_archive_response(note: dict) -> schemas.NoteArchiveResponse:
    return schemas.NoteArchiveResponse(
        note_id=int(note["id"]),
        is_archived=bool(note.get("is_archived", False)),
        archived_at=note.get("archived_at"),
    )


def _resolve_note_fields(
    conn,
    *,
    category: schemas.NoteCategory,
    note_date: date,
    content: str,
    include_in_weekly_agenda: bool,
    user_id: int | None,
    user_display_name: str | None,
    company_id: int | None,
    company_name: str | None,
    source_type: schemas.SourceType,
) -> tuple[int, int | None, dict]:
    resolved_user_id = crud.resolve_user_id(conn, user_id, user_display_name)
    resolved_company_id = crud.resolve_company_id(conn, category, company_id, company_name)
    return resolved_user_id, resolved_company_id, {
        "category": category,
        "note_date": note_date,
        "content": content,
        "include_in_weekly_agenda": include_in_weekly_agenda,
        "source_type": source_type,
    }


@router.post("", response_model=schemas.NoteResponse, status_code=status.HTTP_201_CREATED)
def create_note(payload: schemas.NoteCreate) -> schemas.NoteResponse:
    with get_connection() as conn:
        try:
            resolved_user_id, resolved_company_id, fields = _resolve_note_fields(
                conn,
                category=payload.category,
                note_date=payload.note_date,
                content=payload.content,
                include_in_weekly_agenda=payload.include_in_weekly_agenda,
                user_id=payload.user_id,
                user_display_name=payload.user_display_name,
                company_id=payload.company_id,
                company_name=payload.company_name,
                source_type=payload.source_type,
            )
            note_id = crud.insert_note(
                conn,
                category=fields["category"],
                note_date=fields["note_date"],
                content=fields["content"],
                include_in_weekly_agenda=fields["include_in_weekly_agenda"],
                user_id=resolved_user_id,
                company_id=resolved_company_id,
                source_type=fields["source_type"],
            )
            conn.commit()
        except ValueError as exc:
            conn.rollback()
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        created = crud.get_note_by_id(conn, note_id)
        if not created:
            raise HTTPException(status_code=500, detail="Failed to load created note.")
    return schemas.NoteResponse.model_validate(created)


@router.post(
    "/upload-text",
    response_model=schemas.NoteResponse,
    status_code=status.HTTP_201_CREATED,
)
async def upload_text_note(
    category: schemas.NoteCategory = Form(...),
    note_date: date = Form(...),
    include_in_weekly_agenda: bool = Form(False),
    user_id: int | None = Form(None),
    user_display_name: str | None = Form(None),
    company_id: int | None = Form(None),
    company_name: str | None = Form(None),
    text_content: str | None = Form(None),
    file: UploadFile | None = File(None),
) -> schemas.NoteResponse:
    parts: list[str] = []
    if text_content and text_content.strip():
        parts.append(text_content.strip())

    if file is not None:
        raw = await file.read()
        filename = (file.filename or "").strip()
        if not filename:
            raise HTTPException(status_code=400, detail="Uploaded file must include a filename.")

        settings = get_settings()
        try:
            extracted = extract_text_from_upload(
                filename=filename,
                raw=raw,
                tesseract_cmd=settings.tesseract_cmd,
            )
            parts.append(extracted)
        except OcrDependencyError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except FileTextExtractionError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    if not parts:
        allowed = ", ".join(sorted(SUPPORTED_UPLOAD_EXTENSIONS))
        raise HTTPException(
            status_code=400,
            detail=f"Provide either text_content or a supported file ({allowed}).",
        )

    payload = schemas.NoteCreate(
        category=category,
        note_date=note_date,
        content="\n\n".join(parts),
        include_in_weekly_agenda=include_in_weekly_agenda,
        user_id=user_id,
        user_display_name=user_display_name,
        company_id=company_id,
        company_name=company_name,
        source_type=schemas.SourceType.UPLOADED_TEXT,
    )
    return create_note(payload)


@router.get("", response_model=list[schemas.NoteResponse])
def get_notes(
    start_date: date | None = Query(None),
    end_date: date | None = Query(None),
    category: schemas.NoteCategory | None = Query(None),
    user_id: int | None = Query(None),
    user_name: str | None = Query(None),
    company_id: int | None = Query(None),
    search: str | None = Query(None),
    note_status: schemas.NoteStatus = Query(schemas.NoteStatus.ACTIVE),
    include_archived_companies: bool = Query(False),
) -> list[schemas.NoteResponse]:
    with get_connection() as conn:
        rows = crud.list_notes(
            conn,
            start_date=start_date,
            end_date=end_date,
            category=category,
            user_id=user_id,
            user_name=user_name,
            company_id=company_id,
            search=search,
            note_status=note_status,
            include_archived_companies=include_archived_companies,
        )
    return [schemas.NoteResponse.model_validate(row) for row in rows]


@router.patch("/{note_id}", response_model=schemas.NoteResponse)
def update_note(note_id: int, payload: schemas.NoteUpdate) -> schemas.NoteResponse:
    with get_connection() as conn:
        existing = _note_or_404(conn, note_id)
        if bool(existing.get("is_archived")):
            raise HTTPException(status_code=400, detail="Archived notes cannot be edited. Unarchive first.")

        category = payload.category or schemas.NoteCategory(existing["category"])
        note_date = payload.note_date or existing["note_date"]
        content = payload.content or existing["content"]
        include_flag = (
            payload.include_in_weekly_agenda
            if payload.include_in_weekly_agenda is not None
            else existing["include_in_weekly_agenda"]
        )
        source_type = payload.source_type or schemas.SourceType(existing["source_type"])

        try:
            user_resolution_needed = payload.user_id is not None or payload.user_display_name is not None
            resolved_user_id = (
                crud.resolve_user_id(conn, payload.user_id, payload.user_display_name)
                if user_resolution_needed
                else int(existing["user_id"])
            )

            company_resolution_needed = (
                payload.category is not None
                or payload.company_id is not None
                or payload.company_name is not None
            )
            if company_resolution_needed:
                resolved_company_id = crud.resolve_company_id(
                    conn,
                    category=category,
                    company_id=payload.company_id,
                    company_name=payload.company_name,
                )
            else:
                if category == schemas.NoteCategory.WEEKLY_GENERIC:
                    resolved_company_id = None
                else:
                    if existing["company_id"] is None:
                        raise ValueError(
                            "A company is required for deal pipeline and portfolio notes."
                        )
                    resolved_company_id = int(existing["company_id"])

            editor_user_id = crud.resolve_user_id(
                conn,
                user_id=None,
                user_display_name=payload.edited_by_display_name,
            )

            updated_values = {
                "category": category.value,
                "note_date": note_date,
                "content": content,
                "include_in_weekly_agenda": bool(include_flag),
                "user_id": resolved_user_id,
                "company_id": resolved_company_id,
                "source_type": source_type.value,
            }
            changes = _build_note_change_log(existing, updated=updated_values)
            if not changes:
                raise ValueError("No changes detected.")

            crud.update_note(
                conn,
                note_id,
                category=category,
                note_date=note_date,
                content=content,
                include_in_weekly_agenda=bool(include_flag),
                user_id=resolved_user_id,
                company_id=resolved_company_id,
                source_type=source_type,
            )
            crud.insert_note_edit_audit(
                conn,
                note_id=note_id,
                edited_by_user_id=editor_user_id,
                changes=changes,
            )
            conn.commit()
        except ValueError as exc:
            conn.rollback()
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        updated = crud.get_note_by_id(conn, note_id)
        if not updated:
            raise HTTPException(status_code=500, detail="Failed to load updated note.")
    return schemas.NoteResponse.model_validate(updated)


@router.get("/{note_id}/history", response_model=list[schemas.NoteEditAuditResponse])
def get_note_history(note_id: int) -> list[schemas.NoteEditAuditResponse]:
    with get_connection() as conn:
        _ = _note_or_404(conn, note_id)
        rows = crud.list_note_edit_history(conn, note_id)
    return [schemas.NoteEditAuditResponse.model_validate(row) for row in rows]


@router.delete("/{note_id}", response_model=schemas.NoteArchiveResponse)
def archive_note(note_id: int) -> schemas.NoteArchiveResponse:
    with get_connection() as conn:
        try:
            archived = crud.archive_note(conn, note_id)
            conn.commit()
        except ValueError as exc:
            conn.rollback()
            raise HTTPException(status_code=404, detail=str(exc)) from exc
    return _to_note_archive_response(archived)


@router.post("/{note_id}/unarchive", response_model=schemas.NoteArchiveResponse)
def unarchive_note(note_id: int) -> schemas.NoteArchiveResponse:
    with get_connection() as conn:
        try:
            unarchived = crud.unarchive_note(conn, note_id)
            conn.commit()
        except ValueError as exc:
            conn.rollback()
            raise HTTPException(status_code=404, detail=str(exc)) from exc
    return _to_note_archive_response(unarchived)
