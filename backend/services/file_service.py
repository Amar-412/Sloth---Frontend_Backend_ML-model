from pathlib import Path
import shutil
from typing import Dict, Tuple
from uuid import uuid4

from fastapi import UploadFile

ALLOWED_MIME_TYPES = {
    ".pdf": ["application/pdf"],
    ".csv": ["text/csv", "application/vnd.ms-excel"],
    ".docx": [
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ],
    ".txt": ["text/plain"],
}


def get_upload_dir() -> Path:
    return Path(__file__).resolve().parents[1] / "uploads"


def validate_upload(file: UploadFile) -> Tuple[str, str]:
    if not file.filename:
        raise ValueError("Filename is required")

    ext = Path(file.filename).suffix.lower()
    if ext not in ALLOWED_MIME_TYPES:
        raise ValueError("Unsupported file type")

    if file.content_type and file.content_type not in ALLOWED_MIME_TYPES[ext]:
        raise ValueError("Invalid file type")

    return ext, ext.lstrip(".")


def save_upload(file: UploadFile) -> Dict[str, str | int]:
    upload_dir = get_upload_dir()
    upload_dir.mkdir(parents=True, exist_ok=True)

    ext, file_type = validate_upload(file)
    stored_name = f"{uuid4().hex}{ext}"
    file_path = upload_dir / stored_name
    original_name = Path(file.filename).name

    try:
        with file_path.open("wb") as buffer:
            shutil.copyfileobj(file.file, buffer)
    finally:
        file.file.close()

    file_size = file_path.stat().st_size
    return {
        "filename": original_name,
        "stored_name": stored_name,
        "file_type": file_type,
        "file_size": file_size,
        "file_path": str(file_path),
    }
