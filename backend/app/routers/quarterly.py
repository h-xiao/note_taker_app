from __future__ import annotations

from fastapi import APIRouter, HTTPException

from app import crud, schemas
from app.db import get_connection
from app.services.ai_summary import AIConfigError, generate_quarterly_summary
from app.utils import quarter_date_range

router = APIRouter(prefix="/api/quarterly", tags=["quarterly"])


def _normalized_note_ids(values: list[int]) -> list[int]:
    return sorted({int(value) for value in values})


def _validate_portfolio_company(conn, company_id: int) -> dict:
    company = crud.get_company_by_id(conn, company_id)
    if not company:
        raise HTTPException(status_code=404, detail=f"Company {company_id} was not found.")
    if company["company_type"] != schemas.CompanyType.PORTFOLIO.value:
        raise HTTPException(
            status_code=400,
            detail="Quarterly summary is only available for portfolio companies.",
        )
    return company


def _validate_year_quarter(year: int, quarter: int) -> None:
    if year < 2000 or year > 2100:
        raise HTTPException(status_code=400, detail="Year must be between 2000 and 2100.")
    if quarter not in {1, 2, 3, 4}:
        raise HTTPException(status_code=400, detail="Quarter must be 1, 2, 3, or 4.")


@router.get(
    "/{year}/{quarter}/companies/{company_id}",
    response_model=schemas.QuarterlyDetailResponse,
)
def get_quarterly_company_view(
    year: int,
    quarter: int,
    company_id: int,
) -> schemas.QuarterlyDetailResponse:
    _validate_year_quarter(year, quarter)
    start_date, end_date = quarter_date_range(year, quarter)

    with get_connection() as conn:
        company = _validate_portfolio_company(conn, company_id)
        notes = crud.list_quarterly_notes(
            conn, company_id=company_id, start_date=start_date, end_date=end_date
        )
        summary = crud.get_quarterly_summary(
            conn, company_id=company_id, year=year, quarter=quarter
        )

    if summary:
        generated_note_ids = _normalized_note_ids(summary.get("note_ids", []))
        current_note_ids = _normalized_note_ids([int(note["id"]) for note in notes])
        if generated_note_ids != current_note_ids:
            summary = None

    note_models = [schemas.NoteResponse.model_validate(row) for row in notes]
    summary_model = (
        schemas.QuarterlySummaryResponse.model_validate(summary) if summary else None
    )

    return schemas.QuarterlyDetailResponse(
        company_id=company_id,
        company_name=str(company["name"]),
        year=year,
        quarter=quarter,
        notes=note_models,
        summary=summary_model,
    )


@router.post(
    "/{year}/{quarter}/companies/{company_id}/generate",
    response_model=schemas.QuarterlyGenerateResponse,
)
def generate_quarterly_company_summary(
    year: int,
    quarter: int,
    company_id: int,
) -> schemas.QuarterlyGenerateResponse:
    _validate_year_quarter(year, quarter)
    start_date, end_date = quarter_date_range(year, quarter)

    with get_connection() as conn:
        company = _validate_portfolio_company(conn, company_id)
        notes = crud.list_quarterly_notes(
            conn, company_id=company_id, start_date=start_date, end_date=end_date
        )
        if not notes:
            raise HTTPException(
                status_code=400,
                detail="No portfolio notes found for this company and quarter.",
            )

        try:
            generated = generate_quarterly_summary(
                company_name=str(company["name"]),
                year=year,
                quarter=quarter,
                notes=notes,
            )
        except AIConfigError as exc:
            raise HTTPException(
                status_code=503,
                detail="AI summary is unavailable. Set OPENAI_API_KEY and retry.",
            ) from exc
        except Exception as exc:
            raise HTTPException(
                status_code=502,
                detail=f"AI generation failed: {exc}",
            ) from exc

        saved = crud.upsert_quarterly_summary(
            conn,
            company_id=company_id,
            year=year,
            quarter=quarter,
            summary_text=generated["summary_text"],
            sentiment=generated["sentiment"],
            themes=generated["themes"],
            risks=generated["risks"],
            note_ids=[int(note["id"]) for note in notes],
            model_name=generated["model_name"],
        )
        conn.commit()

    return schemas.QuarterlyGenerateResponse(
        summary=schemas.QuarterlySummaryResponse.model_validate(saved),
        notes_used=len(notes),
    )
