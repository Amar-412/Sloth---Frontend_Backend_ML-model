import json
import logging
from typing import Optional

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from database import SessionLocal, get_db
from models import File as StoredFile, FileChunk, User
from services.file_processor import extract_content
from services.embedding_service import get_document_embedding
from services.document_profile_service import generate_document_profile
from services.graph_service import build_graph_payload
from utils.text_chunker import chunk_text, metadata_to_json
from utils.retrieval_debug import log_stage

router = APIRouter(prefix="/file", tags=["file"])
logger = logging.getLogger("file")


class FileProcessRequest(BaseModel):
    user_id: int


def _error(message: str, status_code: int) -> JSONResponse:
    return JSONResponse(status_code=status_code, content={"success": False, "error": message})


def _get_user(db: Session, user_id: int) -> User:
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    return user


def _get_file(db: Session, file_id: int, user_id: int) -> StoredFile:
    stored_file = (
        db.query(StoredFile)
        .filter(StoredFile.id == file_id, StoredFile.user_id == user_id)
        .first()
    )
    if not stored_file:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="File not found")
    return stored_file


def _process_file(file_id: int) -> None:
    if SessionLocal is None:
        return

    db = SessionLocal()
    try:
        stored_file: Optional[StoredFile] = db.query(StoredFile).filter(StoredFile.id == file_id).first()
        if not stored_file:
            logger.warning("file_processing_missing file_id=%s", file_id)
            return

        logger.info("file_processing_started file_id=%s", file_id)
        stored_file.processing_status = "processing"
        db.commit()
        db.refresh(stored_file)

        content = extract_content(stored_file.file_path, stored_file.file_type)
        if not content:
            stored_file.processing_status = "failed"
            db.commit()
            logger.warning("file_processing_failed_empty file_id=%s", file_id)
            return

        stored_file.content = content
        log_stage(
            "extraction_complete",
            file_id=file_id,
            content_chars=len(content),
            content_preview=_preview_text(content, 500),
            contains_sunita="sunita" in content.lower(),
        )

        chunk_records = chunk_text(content)
        logger.info("file_chunking_completed file_id=%s chunk_count=%s", stored_file.id, len(chunk_records))
        db.query(FileChunk).filter(FileChunk.file_id == stored_file.id).delete(synchronize_session=False)

        embedded_count = 0
        stored_count = 0
        for index, record in enumerate(chunk_records):
            chunk = record["text"]
            metadata = record.get("metadata") or {}
            overlap_chars = record.get("overlap_chars", 0)
            embedding = get_document_embedding(chunk)
            embedding_payload = json.dumps(embedding, ensure_ascii=True) if embedding else None
            if embedding:
                embedded_count += 1
            else:
                logger.warning("file_chunk_embedding_missing file_id=%s chunk_index=%s", stored_file.id, index)

            db.add(
                FileChunk(
                    file_id=stored_file.id,
                    chunk_index=index,
                    chunk_text=chunk,
                    chunk_metadata=metadata_to_json(metadata),
                    embedding=embedding_payload,
                )
            )
            stored_count += 1
            log_stage(
                "chunk_stored",
                file_id=stored_file.id,
                chunk_index=index,
                chunk_chars=len(chunk),
                overlap_chars=overlap_chars,
                embedding_dim=len(embedding) if embedding else 0,
                metadata=metadata,
                chunk_preview=_preview_text(chunk, 220),
            )

        logger.info(
            "file_chunk_embeddings_ready file_id=%s chunk_count=%s stored=%s embedded=%s",
            stored_file.id,
            len(chunk_records),
            stored_count,
            embedded_count,
        )

        try:
            graph_payload = build_graph_payload(content)
            if graph_payload.get("entities") or graph_payload.get("relationships"):
                stored_file.graph_data = json.dumps(graph_payload, ensure_ascii=True)
        except Exception as error:
            logger.exception("file_graph_build_failed file_id=%s error=%s", file_id, error)

        try:
            profile = generate_document_profile(content)
            stored_file.document_type = profile.get("document_type") or None
            stored_file.document_summary = profile.get("summary") or None
            stored_file.document_purpose = profile.get("purpose") or None

            topics = profile.get("topics") or []
            entities = profile.get("important_entities") or []
            stored_file.document_topics = json.dumps(topics, ensure_ascii=True) if topics else None
            stored_file.document_entities = json.dumps(entities, ensure_ascii=True) if entities else None
        except Exception as error:
            logger.exception("file_profile_build_failed file_id=%s error=%s", file_id, error)

        stored_file.processing_status = "ready"
        db.commit()
        logger.info("file_processing_completed file_id=%s", file_id)
    except Exception as error:
        db.rollback()
        logger.exception("file_processing_failed file_id=%s error=%s", file_id, error)
        try:
            stored_file = db.query(StoredFile).filter(StoredFile.id == file_id).first()
            if stored_file:
                stored_file.processing_status = "failed"
                db.commit()
        except Exception:
            db.rollback()
    finally:
        db.close()


def _preview_text(text: str, limit: int = 280) -> str:
    cleaned = (text or "").replace("\n", "\\n")
    if len(cleaned) <= limit:
        return cleaned
    return cleaned[: limit - 3].rstrip() + "..."


@router.post("/{file_id}/process")
def process_file(
    file_id: int,
    payload: FileProcessRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
):
    try:
        _get_user(db, payload.user_id)
        stored_file = _get_file(db, file_id, payload.user_id)
    except HTTPException as error:
        return _error(str(error.detail), status_code=error.status_code)

    current_status = stored_file.processing_status or "uploading"
    if current_status == "processing":
        logger.info("file_processing_in_progress file_id=%s", file_id)
        return {"success": True, "processing_status": "processing"}

    if current_status == "ready":
        logger.info("file_processing_ready file_id=%s", file_id)
        return {"success": True, "processing_status": "ready"}

    stored_file.processing_status = "processing"
    try:
        db.commit()
        db.refresh(stored_file)
    except SQLAlchemyError:
        db.rollback()
        return _error("Failed to start file processing", status_code=500)

    logger.info("file_processing_queued file_id=%s", file_id)
    background_tasks.add_task(_process_file, stored_file.id)

    return {"success": True, "processing_status": "processing"}


@router.get("/{file_id}/status")
def get_file_status(file_id: int, user_id: int, db: Session = Depends(get_db)):
    try:
        _get_user(db, user_id)
        stored_file = _get_file(db, file_id, user_id)
    except HTTPException as error:
        return _error(str(error.detail), status_code=error.status_code)

    status_value = stored_file.processing_status or "uploading"
    return {
        "success": True,
        "file_id": stored_file.id,
        "filename": stored_file.filename,
        "processing_status": status_value,
        "has_content": bool(stored_file.content),
    }
