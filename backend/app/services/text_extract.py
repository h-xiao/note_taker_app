from __future__ import annotations

from io import BytesIO
from pathlib import Path

import pypdfium2 as pdfium
import pytesseract
from docx import Document
from pypdf import PdfReader


SUPPORTED_UPLOAD_EXTENSIONS = {".txt", ".md", ".docx", ".pdf"}


class FileTextExtractionError(ValueError):
    pass


class OcrDependencyError(FileTextExtractionError):
    pass


def _extract_plain_text(raw: bytes) -> str:
    return raw.decode("utf-8", errors="ignore").strip()


def _extract_docx(raw: bytes) -> str:
    try:
        document = Document(BytesIO(raw))
    except Exception as exc:  # pragma: no cover - defensive parse error guard
        raise FileTextExtractionError(
            "Failed to read .docx file. Please upload a valid Word document."
        ) from exc

    parts: list[str] = []

    for paragraph in document.paragraphs:
        text = (paragraph.text or "").strip()
        if text:
            parts.append(text)

    for table in document.tables:
        for row in table.rows:
            cells = []
            for cell in row.cells:
                text = (cell.text or "").strip()
                if text:
                    cells.append(text)
            if cells:
                parts.append(" | ".join(cells))

    return "\n".join(parts).strip()


def _extract_pdf_text(raw: bytes) -> str:
    try:
        reader = PdfReader(BytesIO(raw))
    except Exception as exc:  # pragma: no cover - defensive parse error guard
        raise FileTextExtractionError("Failed to read .pdf file.") from exc

    parts: list[str] = []
    for page in reader.pages:
        text = (page.extract_text() or "").strip()
        if text:
            parts.append(text)

    return "\n\n".join(parts).strip()


def _extract_pdf_ocr_text(raw: bytes, *, tesseract_cmd: str | None = None) -> str:
    if tesseract_cmd:
        pytesseract.pytesseract.tesseract_cmd = tesseract_cmd

    try:
        _ = pytesseract.get_tesseract_version()
    except Exception as exc:
        raise OcrDependencyError(
            "OCR is required for this PDF, but Tesseract is not available. "
            "Install Tesseract OCR and set TESSERACT_CMD in backend/.env if needed."
        ) from exc

    try:
        document = pdfium.PdfDocument(raw)
    except Exception as exc:  # pragma: no cover - defensive parse error guard
        raise FileTextExtractionError("Failed to render PDF for OCR.") from exc

    parts: list[str] = []
    try:
        for index in range(len(document)):
            page = document[index]
            bitmap = page.render(scale=2.0)
            image = bitmap.to_pil()
            text = (pytesseract.image_to_string(image) or "").strip()
            if text:
                parts.append(text)
    finally:
        document.close()

    return "\n\n".join(parts).strip()


def extract_text_from_upload(
    *,
    filename: str,
    raw: bytes,
    tesseract_cmd: str | None = None,
) -> str:
    suffix = Path(filename).suffix.lower()
    if suffix not in SUPPORTED_UPLOAD_EXTENSIONS:
        raise FileTextExtractionError(
            "Unsupported file type. Allowed formats: .txt, .md, .docx, .pdf."
        )

    if suffix in {".txt", ".md"}:
        extracted = _extract_plain_text(raw)
    elif suffix == ".docx":
        extracted = _extract_docx(raw)
    else:
        extracted = _extract_pdf_text(raw)
        if not extracted:
            extracted = _extract_pdf_ocr_text(raw, tesseract_cmd=tesseract_cmd)

    if not extracted:
        raise FileTextExtractionError(
            "No text could be extracted from the uploaded file."
        )
    return extracted
