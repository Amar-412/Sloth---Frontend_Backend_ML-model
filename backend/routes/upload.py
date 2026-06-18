import logging

from fastapi import APIRouter, Depends, File, Form, UploadFile
from fastapi.responses import JSONResponse
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from database import get_db
from models import File as StoredFile
from models import User
from services.file_service import save_upload

router = APIRouter(prefix="/upload", tags=["upload"])
logger = logging.getLogger("upload")


def _error(message: str, status_code: int) -> JSONResponse:
    return JSONResponse(status_code=status_code, content={"success": False, "error": message})


def _remove_file(path_value: str) -> None:
    try:
        from pathlib import Path

        Path(path_value).unlink(missing_ok=True)
    except Exception:
        return


@router.post("")
async def upload_file(
    file: UploadFile = File(...),
    user_id: int | None = Form(None),
    email: str | None = Form(None),
    db: Session = Depends(get_db),
):
    if file is None:
        return _error("File is required", status_code=400)

    user = None
    if user_id is not None:
        user = db.query(User).filter(User.id == user_id).first()
    elif email:
        user = db.query(User).filter(User.email == email.lower()).first()

    if not user:
        return _error("User not found", status_code=404)

    try:
        metadata = save_upload(file)
    except ValueError as error:
        return _error(str(error), status_code=400)

    if metadata["file_size"] == 0:
        _remove_file(metadata["file_path"])
        return _error("File is empty", status_code=400)

    logger.info("upload_started filename=%s user_id=%s", metadata["filename"], user.id)
    stored_file = StoredFile(
        filename=metadata["filename"],
        stored_name=metadata["stored_name"],
        file_type=metadata["file_type"],
        file_size=metadata["file_size"],
        file_path=metadata["file_path"],
        user_id=user.id,
        analysis_status="pending",
        processing_status="uploading",
    )
    db.add(stored_file)

    try:
        db.commit()
        db.refresh(stored_file)
    except SQLAlchemyError:
        db.rollback()
        _remove_file(metadata["file_path"])
        return _error("Failed to save file metadata", status_code=500)

    logger.info("upload_saved file_id=%s", stored_file.id)

    created_at = stored_file.created_at.isoformat() if stored_file.created_at else None
    return {
        "success": True,
        "file": {
            "id": stored_file.id,
            "filename": stored_file.filename,
            "file_type": stored_file.file_type,
            "file_size": stored_file.file_size,
            "created_at": created_at,
            "processing_status": stored_file.processing_status or "uploading",
        },
    }
