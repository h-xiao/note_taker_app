from __future__ import annotations

import json
from typing import Any

from openai import OpenAI

from app.config import get_settings
from app.schemas import Sentiment


class AIConfigError(RuntimeError):
    """Raised when AI is requested but not configured."""


def _normalize_sentiment(value: str | None) -> Sentiment:
    if not value:
        return Sentiment.NEUTRAL
    normalized = value.strip().lower()
    if normalized in {"positive", "neutral", "negative"}:
        return Sentiment(normalized)
    return Sentiment.NEUTRAL


def _normalize_string_list(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, list):
        result = [str(item).strip() for item in value if str(item).strip()]
        return result[:8]
    if isinstance(value, str):
        text = value.strip()
        return [text] if text else []
    return [str(value)]


def _build_notes_context(notes: list[dict[str, Any]]) -> str:
    chunks: list[str] = []
    for idx, note in enumerate(notes, start=1):
        chunks.append(
            (
                f"Note {idx}\n"
                f"- Date: {note['note_date']}\n"
                f"- User: {note['user_display_name']}\n"
                f"- Content: {note['content']}\n"
            )
        )
    return "\n".join(chunks)


def generate_quarterly_summary(
    *,
    company_name: str,
    year: int,
    quarter: int,
    notes: list[dict[str, Any]],
) -> dict[str, Any]:
    settings = get_settings()
    if not settings.openai_api_key:
        raise AIConfigError("OPENAI_API_KEY is not configured.")

    client = OpenAI(api_key=settings.openai_api_key)
    notes_context = _build_notes_context(notes)

    system_prompt = (
        "You summarize portfolio company notes for an investment team. "
        "Return JSON only with keys: summary_text, sentiment, themes, risks. "
        "sentiment must be one of: positive, neutral, negative. "
        "themes and risks must be short string arrays."
    )
    user_prompt = (
        f"Company: {company_name}\n"
        f"Quarter: Q{quarter} {year}\n"
        "Create a concise quarterly summary for internal reporting. "
        "Highlight key developments and risk signals.\n\n"
        f"{notes_context}"
    )

    response = client.chat.completions.create(
        model=settings.openai_model,
        temperature=0.2,
        response_format={"type": "json_object"},
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
    )

    content = response.choices[0].message.content or "{}"
    try:
        parsed = json.loads(content)
    except json.JSONDecodeError as exc:
        raise RuntimeError("AI response was not valid JSON.") from exc

    summary_text = str(parsed.get("summary_text") or "").strip()
    if not summary_text:
        summary_text = "No summary generated."

    sentiment = _normalize_sentiment(parsed.get("sentiment"))
    themes = _normalize_string_list(parsed.get("themes"))
    risks = _normalize_string_list(parsed.get("risks"))

    return {
        "summary_text": summary_text,
        "sentiment": sentiment,
        "themes": themes,
        "risks": risks,
        "model_name": settings.openai_model,
    }

