import csv
import io
import json
import logging
import re
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel
from sqlalchemy import desc
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from database import SessionLocal, get_db
from models import DocumentAnalysis, File as StoredFile, User
from services.analysis_export_service import (
    export_analysis_docx,
    export_analysis_json,
    export_analysis_pdf,
    export_analysis_png,
    export_analysis_txt,
)
from services.analysis_pipeline_service import (
    build_analysis_content_preview,
    run_analysis_pipeline,
    stamp_metadata_version,
)

router = APIRouter(prefix="/analysis", tags=["analysis"])
logger = logging.getLogger("analysis")


class AnalysisRequest(BaseModel):
    user_id: int


def _error(message: str, status_code: int) -> JSONResponse:
    return JSONResponse(status_code=status_code, content={"success": False, "error": message})


def _get_user(db: Session, user_id: int) -> User:
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    return user


def _get_file(db: Session, file_id: int, user_id: int) -> StoredFile:
    stored_file = (
        db.query(StoredFile)
        .filter(StoredFile.id == file_id, StoredFile.user_id == user_id)
        .first()
    )
    if not stored_file:
        raise HTTPException(status_code=404, detail="File not found")
    return stored_file


def _parse_json_field(raw: Optional[str]) -> Dict[str, Any]:
    if not raw:
        return {}
    try:
        parsed = json.loads(raw)
        return parsed if isinstance(parsed, dict) else {}
    except json.JSONDecodeError:
        return {}


def _get_latest_analysis(db: Session, file_id: int) -> Optional[DocumentAnalysis]:
    return (
        db.query(DocumentAnalysis)
        .filter(DocumentAnalysis.file_id == file_id)
        .order_by(desc(DocumentAnalysis.version))
        .first()
    )


def _get_completed_analysis(
    db: Session, file_id: int, version: Optional[int] = None
) -> Optional[DocumentAnalysis]:
    query = db.query(DocumentAnalysis).filter(
        DocumentAnalysis.file_id == file_id,
        DocumentAnalysis.status == "completed",
    )
    if version is not None:
        query = query.filter(DocumentAnalysis.version == version)
        return query.first()
    return query.order_by(desc(DocumentAnalysis.version)).first()


def _resolve_analysis_payload(
    db: Session, stored_file: StoredFile, version: Optional[int] = None
) -> Tuple[Dict[str, Any], Dict[str, Any], Optional[DocumentAnalysis]]:
    record = _get_completed_analysis(db, stored_file.id, version)
    if record and record.analysis_json:
        analysis = _parse_json_field(record.analysis_json)
        metadata = _parse_json_field(record.analysis_metadata)
        if metadata:
            metadata.setdefault("version", record.version)
            metadata.setdefault("version_label", f"v{record.version}")
            metadata.setdefault("analyzed_at", record.completed_at.isoformat() if record.completed_at else None)
        return analysis, metadata, record

    if stored_file.structured_output:
        return _parse_json_field(stored_file.structured_output), _parse_json_field(stored_file.analysis_metadata), None

    raise HTTPException(status_code=404, detail="Structured analysis not found")


def _next_version(db: Session, file_id: int) -> int:
    latest = _get_latest_analysis(db, file_id)
    return (latest.version + 1) if latest else 1


def _sync_file_latest(db: Session, stored_file: StoredFile, record: DocumentAnalysis) -> None:
    stored_file.structured_output = record.analysis_json
    stored_file.analysis_metadata = record.analysis_metadata
    stored_file.analysis_status = record.status


def _status_payload(db: Session, stored_file: StoredFile) -> Dict[str, Any]:
    latest = _get_latest_analysis(db, stored_file.id)
    completed = _get_completed_analysis(db, stored_file.id)
    metadata = _parse_json_field(completed.analysis_metadata if completed else stored_file.analysis_metadata)

    status = stored_file.analysis_status or "pending"
    if latest and latest.status == "processing":
        status = "processing"
    elif completed:
        status = "completed"
    elif latest and latest.status == "failed":
        status = "failed"

    generated_at = None
    if completed and completed.completed_at:
        generated_at = completed.completed_at.isoformat()
    elif metadata.get("analyzed_at"):
        generated_at = metadata.get("analyzed_at")

    return {
        "success": True,
        "has_analysis": bool(completed or stored_file.structured_output),
        "analysis_status": status,
        "analysis_metadata": metadata,
        "analysis_version": completed.version if completed else metadata.get("version"),
        "analysis_generated_at": generated_at,
        "analysis_id": latest.id if latest else None,
    }


def _records_to_csv(records: List[Any]) -> str:
    normalized: List[Dict[str, Any]] = []
    for record in records:
        if isinstance(record, dict):
            normalized.append(record)
        else:
            normalized.append({"value": record})

    if not normalized:
        normalized = [{"note": "No records available"}]

    headers: List[str] = []
    for record in normalized:
        for key in record.keys():
            if key not in headers:
                headers.append(key)

    output = io.StringIO()
    writer = csv.DictWriter(output, fieldnames=headers)
    writer.writeheader()
    writer.writerows(normalized)
    return output.getvalue()


def _process_analysis_job(analysis_id: int, file_id: int, user_id: int) -> None:
    if SessionLocal is None:
        return

    db = SessionLocal()
    try:
        record = db.query(DocumentAnalysis).filter(DocumentAnalysis.id == analysis_id).first()
        stored_file = db.query(StoredFile).filter(StoredFile.id == file_id, StoredFile.user_id == user_id).first()
        if not record or not stored_file:
            return

        if not stored_file.content:
            record.status = "failed"
            record.error_message = "File content is not available"
            stored_file.analysis_status = "failed"
            db.commit()
            return

        logger.info("analysis_job_started analysis_id=%s file_id=%s version=%s", analysis_id, file_id, record.version)
        analysis, metadata = run_analysis_pipeline(stored_file, db)
        metadata = stamp_metadata_version(metadata, record.version)
        preview = build_analysis_content_preview(analysis)

        record.analysis_json = json.dumps(analysis, ensure_ascii=True)
        record.analysis_content = preview
        record.analysis_metadata = json.dumps(metadata, ensure_ascii=True)
        record.status = "completed"
        record.completed_at = datetime.now(timezone.utc)
        record.error_message = None

        _sync_file_latest(db, stored_file, record)
        db.commit()
        logger.info("analysis_job_completed analysis_id=%s file_id=%s version=%s", analysis_id, file_id, record.version)
    except Exception as error:
        db.rollback()
        logger.exception("analysis_job_failed analysis_id=%s file_id=%s", analysis_id, file_id)
        try:
            record = db.query(DocumentAnalysis).filter(DocumentAnalysis.id == analysis_id).first()
            stored_file = db.query(StoredFile).filter(StoredFile.id == file_id).first()
            if record:
                record.status = "failed"
                record.error_message = str(error)
            if stored_file:
                stored_file.analysis_status = "failed"
            db.commit()
        except SQLAlchemyError:
            db.rollback()
    finally:
        db.close()


@router.post("/{file_id}")
def run_analysis(
    file_id: int,
    payload: AnalysisRequest,
    background_tasks: BackgroundTasks,
    force: Optional[bool] = Query(False),
    db: Session = Depends(get_db),
):
    logger.info("analysis_request file_id=%s user_id=%s force=%s", file_id, payload.user_id, force)
    try:
        _get_user(db, payload.user_id)
        stored_file = _get_file(db, file_id, payload.user_id)
    except HTTPException as error:
        return _error(str(error.detail), status_code=error.status_code)

    latest = _get_latest_analysis(db, file_id)
    if latest and latest.status == "processing" and not force:
        return {
            "success": True,
            "analysis_status": "processing",
            "cached": False,
            "message": "Analysis already in progress",
            "analysis_version": latest.version,
            "analysis_id": latest.id,
        }

    completed = _get_completed_analysis(db, file_id)
    if completed and not force:
        analysis = _parse_json_field(completed.analysis_json)
        metadata = _parse_json_field(completed.analysis_metadata)
        _sync_file_latest(db, stored_file, completed)
        db.commit()
        return {
            "success": True,
            "analysis": analysis,
            "analysis_metadata": metadata,
            "analysis_status": "completed",
            "analysis_version": completed.version,
            "analysis_generated_at": completed.completed_at.isoformat() if completed.completed_at else metadata.get("analyzed_at"),
            "cached": True,
        }

    if not stored_file.content:
        stored_file.analysis_status = "failed"
        try:
            db.commit()
        except SQLAlchemyError:
            db.rollback()
        return _error("File content is not available", status_code=400)

    version = _next_version(db, file_id)
    record = DocumentAnalysis(
        file_id=file_id,
        user_id=payload.user_id,
        version=version,
        status="processing",
    )
    stored_file.analysis_status = "processing"

    try:
        db.add(record)
        db.commit()
        db.refresh(record)
    except SQLAlchemyError:
        db.rollback()
        return _error("Failed to start analysis", status_code=500)

    background_tasks.add_task(_process_analysis_job, record.id, file_id, payload.user_id)

    return {
        "success": True,
        "analysis_status": "processing",
        "cached": False,
        "message": "Analysis started",
        "analysis_version": version,
        "analysis_id": record.id,
    }


@router.get("/{file_id}")
def get_analysis(
    file_id: int,
    user_id: int,
    version: Optional[int] = Query(None),
    db: Session = Depends(get_db),
):
    try:
        _get_user(db, user_id)
        stored_file = _get_file(db, file_id, user_id)
        analysis, metadata, record = _resolve_analysis_payload(db, stored_file, version)
    except HTTPException as error:
        return _error(str(error.detail), status_code=error.status_code)

    return {
        "success": True,
        "analysis": analysis,
        "analysis_metadata": metadata,
        "analysis_status": record.status if record else stored_file.analysis_status or "completed",
        "analysis_version": record.version if record else metadata.get("version"),
        "analysis_generated_at": record.completed_at.isoformat() if record and record.completed_at else metadata.get("analyzed_at"),
    }


@router.get("/{file_id}/status")
def get_analysis_status(file_id: int, user_id: int, db: Session = Depends(get_db)):
    try:
        _get_user(db, user_id)
        stored_file = _get_file(db, file_id, user_id)
    except HTTPException as error:
        return _error(str(error.detail), status_code=error.status_code)
    return _status_payload(db, stored_file)


@router.get("/{file_id}/download")
def download_analysis(
    file_id: int,
    user_id: int,
    format: str = Query("json"),
    version: Optional[int] = Query(None),
    db: Session = Depends(get_db),
):
    try:
        _get_user(db, user_id)
        stored_file = _get_file(db, file_id, user_id)
        analysis, metadata, record = _resolve_analysis_payload(db, stored_file, version)
    except HTTPException as error:
        return _error(str(error.detail), status_code=error.status_code)

    if (record and record.status != "completed") or (
        not record and stored_file.analysis_status != "completed"
    ):
        return _error("Analysis is not completed yet", status_code=400)

    base_name = (stored_file.filename or "analysis").rsplit(".", 1)[0]
    safe_name = re.sub(r"[^A-Za-z0-9_-]+", "_", base_name).strip("_") or "analysis"
    version_suffix = f"_v{record.version}" if record else ""
    format_lower = format.lower()

    try:
        if format_lower == "json":
            payload = export_analysis_json(analysis)
            media_type = "application/json"
            filename = f"{safe_name}{version_suffix}_structured.json"
        elif format_lower == "txt":
            payload = export_analysis_txt(analysis, safe_name)
            media_type = "text/plain"
            filename = f"{safe_name}{version_suffix}_structured.txt"
        elif format_lower == "pdf":
            payload = export_analysis_pdf(analysis, safe_name)
            media_type = "application/pdf"
            filename = f"{safe_name}{version_suffix}_structured.pdf"
        elif format_lower == "docx":
            payload = export_analysis_docx(analysis, safe_name)
            media_type = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
            filename = f"{safe_name}{version_suffix}_structured.docx"
        elif format_lower in {"png", "jpg", "jpeg"}:
            payload = export_analysis_png(analysis, safe_name)
            media_type = "image/png"
            filename = f"{safe_name}{version_suffix}_structured.png"
        elif format_lower == "csv":
            csv_payload = _records_to_csv(analysis.get("extracted_data") or analysis.get("records") or [])
            payload = csv_payload.encode("utf-8")
            media_type = "text/csv"
            filename = f"{safe_name}{version_suffix}_structured.csv"
        else:
            return _error("Unsupported format", status_code=400)
    except ImportError as error:
        return _error(f"Export dependency is missing: {error}", status_code=500)
    except Exception as error:
        logger.exception("analysis_download_failed file_id=%s format=%s", file_id, format_lower)
        return _error(f"Failed to export analysis: {error}", status_code=500)

    headers = {"Content-Disposition": f"attachment; filename={filename}"}
    return StreamingResponse(io.BytesIO(payload), media_type=media_type, headers=headers)
