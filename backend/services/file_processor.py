import logging
from pathlib import Path

import csv

from utils.retrieval_debug import log_stage

logger = logging.getLogger("file_processor")

MAX_CONTENT_CHARS = 50000


def _truncate(text: str) -> str:
    if len(text) <= MAX_CONTENT_CHARS:
        return text
    return text[:MAX_CONTENT_CHARS]


def _extract_pdf(file_path: Path) -> str:
    try:
        import pdfplumber
    except ImportError as error:
        raise RuntimeError("pdfplumber is not installed") from error

    extracted = []
    with pdfplumber.open(file_path) as pdf:
        for page in pdf.pages:
            extracted.append(page.extract_text() or "")

    return "\n".join(extracted)


def _extract_docx(file_path: Path) -> str:
    try:
        import docx
    except ImportError as error:
        raise RuntimeError("python-docx is not installed") from error

    document = docx.Document(file_path)
    return "\n".join(paragraph.text for paragraph in document.paragraphs)


def _extract_txt(file_path: Path) -> str:
    return file_path.read_text(encoding="utf-8", errors="ignore")


def _extract_csv(file_path: Path) -> str:
    rows = []
    with file_path.open("r", encoding="utf-8", errors="ignore", newline="") as handle:
        reader = csv.reader(handle)
        for row in reader:
            rows.append(",".join(row))
    return "\n".join(rows)


def extract_content(file_path: str, file_type: str) -> str:
    path = Path(file_path)
    file_type = file_type.lower()

    if file_type == "pdf":
        text = _extract_pdf(path)
    elif file_type == "docx":
        text = _extract_docx(path)
    elif file_type == "csv":
        text = _extract_csv(path)
    elif file_type == "txt":
        text = _extract_txt(path)
    else:
        raise ValueError("Unsupported file type")

    text = _truncate(text)
    log_stage(
        "extract_content",
        file_type=file_type,
        path=str(path),
        extracted_chars=len(text),
        preview=_preview(text),
    )
    return text


def _preview(text: str, limit: int = 400) -> str:
    cleaned = (text or "").replace("\n", "\\n")
    if len(cleaned) <= limit:
        return cleaned
    return cleaned[: limit - 3].rstrip() + "..."
