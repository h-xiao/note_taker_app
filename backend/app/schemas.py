from __future__ import annotations

from datetime import date, datetime
from enum import Enum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class NoteCategory(str, Enum):
    WEEKLY_GENERIC = "weekly_generic"
    DEAL_PIPELINE = "deal_pipeline"
    PORTFOLIO = "portfolio"


class CompanyType(str, Enum):
    DEAL_PIPELINE = "deal_pipeline"
    PORTFOLIO = "portfolio"


class SourceType(str, Enum):
    MANUAL = "manual"
    UPLOADED_TEXT = "uploaded_text"


class NoteStatus(str, Enum):
    ACTIVE = "active"
    ARCHIVED = "archived"
    ALL = "all"


class Sentiment(str, Enum):
    POSITIVE = "positive"
    NEUTRAL = "neutral"
    NEGATIVE = "negative"


class UserSummary(BaseModel):
    id: int
    display_name: str


class CompanySummary(BaseModel):
    id: int
    name: str
    company_type: CompanyType
    is_archived: bool = False
    archived_at: datetime | None = None


class CompanyUsageResponse(BaseModel):
    company_id: int
    company_name: str
    company_type: CompanyType
    is_archived: bool
    note_count: int
    quarterly_summary_count: int
    has_links: bool


class CompanyArchiveResponse(BaseModel):
    company_id: int
    company_name: str
    company_type: CompanyType
    is_archived: bool
    archived_at: datetime | None = None


class NoteCreate(BaseModel):
    category: NoteCategory
    note_date: date
    content: str = Field(min_length=1)
    include_in_weekly_agenda: bool = False
    user_id: int | None = None
    user_display_name: str | None = None
    company_id: int | None = None
    company_name: str | None = None
    source_type: SourceType = SourceType.MANUAL

    @field_validator("content")
    @classmethod
    def content_not_blank(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Content cannot be empty.")
        return value

    @field_validator("user_display_name")
    @classmethod
    def trim_user_display_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        return value or None

    @field_validator("company_name")
    @classmethod
    def trim_company_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        return value or None


class NoteUpdate(BaseModel):
    edited_by_display_name: str
    category: NoteCategory | None = None
    note_date: date | None = None
    content: str | None = None
    include_in_weekly_agenda: bool | None = None
    user_id: int | None = None
    user_display_name: str | None = None
    company_id: int | None = None
    company_name: str | None = None
    source_type: SourceType | None = None

    @field_validator("content")
    @classmethod
    def content_not_blank(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        if not value:
            raise ValueError("Content cannot be empty.")
        return value

    @field_validator("user_display_name")
    @classmethod
    def trim_user_display_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        return value or None

    @field_validator("edited_by_display_name")
    @classmethod
    def validate_edited_by_display_name(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("edited_by_display_name is required.")
        return value

    @field_validator("company_name")
    @classmethod
    def trim_company_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        return value or None


class NoteResponse(BaseModel):
    id: int
    category: NoteCategory
    note_date: date
    content: str
    include_in_weekly_agenda: bool
    user_id: int
    user_display_name: str
    company_id: int | None
    company_name: str | None
    company_type: CompanyType | None
    source_type: SourceType
    is_archived: bool = False
    archived_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class NoteAuditChange(BaseModel):
    field: str
    old_value: Any = None
    new_value: Any = None


class NoteEditAuditResponse(BaseModel):
    id: int
    note_id: int
    edited_at: datetime
    edited_by_user_id: int
    edited_by_display_name: str
    changes: list[NoteAuditChange]


class NoteArchiveResponse(BaseModel):
    note_id: int
    is_archived: bool
    archived_at: datetime | None = None


class WeeklyGroup(BaseModel):
    key: str
    notes: list[NoteResponse]


class WeeklyAgendaResponse(BaseModel):
    group_by: Literal["category", "user"]
    start_date: date
    end_date: date
    groups: list[WeeklyGroup]


class QuarterlySummaryResponse(BaseModel):
    model_config = ConfigDict(protected_namespaces=())

    id: int
    company_id: int
    company_name: str
    year: int
    quarter: int
    summary_text: str
    sentiment: Sentiment
    themes: list[str]
    risks: list[str]
    generated_at: datetime
    model_name: str


class QuarterlyDetailResponse(BaseModel):
    company_id: int
    company_name: str
    year: int
    quarter: int
    notes: list[NoteResponse]
    summary: QuarterlySummaryResponse | None


class QuarterlyGenerateResponse(BaseModel):
    summary: QuarterlySummaryResponse
    notes_used: int
