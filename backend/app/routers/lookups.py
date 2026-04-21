from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query

from app import crud, schemas
from app.db import get_connection

router = APIRouter(prefix="/api", tags=["lookups"])


def _to_archive_response(company: dict) -> schemas.CompanyArchiveResponse:
    return schemas.CompanyArchiveResponse(
        company_id=int(company["id"]),
        company_name=str(company["name"]),
        company_type=schemas.CompanyType(str(company["company_type"])),
        is_archived=bool(company.get("is_archived", False)),
        archived_at=company.get("archived_at"),
    )


@router.get("/users", response_model=list[schemas.UserSummary])
def get_users() -> list[schemas.UserSummary]:
    with get_connection() as conn:
        rows = crud.list_users(conn)
    return [schemas.UserSummary.model_validate(row) for row in rows]


@router.get("/companies", response_model=list[schemas.CompanySummary])
def get_companies(
    company_type: schemas.CompanyType | None = None,
    include_archived: bool = Query(False),
) -> list[schemas.CompanySummary]:
    with get_connection() as conn:
        rows = crud.list_companies(
            conn,
            company_type=company_type,
            include_archived=include_archived,
        )
    return [schemas.CompanySummary.model_validate(row) for row in rows]


@router.get("/companies/{company_id}/usage", response_model=schemas.CompanyUsageResponse)
def get_company_usage(company_id: int) -> schemas.CompanyUsageResponse:
    with get_connection() as conn:
        try:
            usage = crud.get_company_usage(conn, company_id)
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
    return schemas.CompanyUsageResponse.model_validate(usage)


@router.delete("/companies/{company_id}", response_model=schemas.CompanyArchiveResponse)
def archive_company(
    company_id: int,
    confirm_linked: bool = Query(False),
) -> schemas.CompanyArchiveResponse:
    with get_connection() as conn:
        try:
            archived, _usage = crud.archive_company(
                conn,
                company_id,
                confirm_linked=confirm_linked,
            )
            conn.commit()
            return _to_archive_response(archived)
        except PermissionError as exc:
            conn.rollback()
            try:
                usage = crud.get_company_usage(conn, company_id)
            except ValueError as usage_exc:
                raise HTTPException(status_code=404, detail=str(usage_exc)) from usage_exc
            raise HTTPException(
                status_code=409,
                detail={
                    "message": str(exc),
                    "note_count": usage["note_count"],
                    "quarterly_summary_count": usage["quarterly_summary_count"],
                    "has_links": usage["has_links"],
                },
            ) from exc
        except ValueError as exc:
            conn.rollback()
            raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/companies/{company_id}/unarchive", response_model=schemas.CompanyArchiveResponse)
def unarchive_company(company_id: int) -> schemas.CompanyArchiveResponse:
    with get_connection() as conn:
        try:
            company = crud.unarchive_company(conn, company_id)
            conn.commit()
            return _to_archive_response(company)
        except ValueError as exc:
            conn.rollback()
            raise HTTPException(status_code=404, detail=str(exc)) from exc
