from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import inspect, text
import logging
import os

import models
from database import Base, engine
from routes.api import api_router
from services.embedding_service import validate_embedding_setup

app = FastAPI(
    title="Sloth Backend",
    version="0.1.0",
)

allowed_origins = [
    "http://localhost:5173",
    "http://127.0.0.1:5173",
    "http://localhost:3000",
    "http://127.0.0.1:3000",
    "http://localhost:5174",
    "http://127.0.0.1:5174"

]

app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(api_router)


def _ensure_file_analysis_columns() -> None:
    if engine is None:
        return

    inspector = inspect(engine)
    if "files" not in inspector.get_table_names():
        return

    existing_columns = {column["name"] for column in inspector.get_columns("files")}
    statements = []

    if "structured_output" not in existing_columns:
        statements.append("ALTER TABLE files ADD COLUMN structured_output TEXT")
    if "graph_data" not in existing_columns:
        statements.append("ALTER TABLE files ADD COLUMN graph_data TEXT")
    if "document_summary" not in existing_columns:
        statements.append("ALTER TABLE files ADD COLUMN document_summary TEXT")
    if "document_type" not in existing_columns:
        statements.append("ALTER TABLE files ADD COLUMN document_type TEXT")
    if "document_topics" not in existing_columns:
        statements.append("ALTER TABLE files ADD COLUMN document_topics TEXT")
    if "document_purpose" not in existing_columns:
        statements.append("ALTER TABLE files ADD COLUMN document_purpose TEXT")
    if "document_entities" not in existing_columns:
        statements.append("ALTER TABLE files ADD COLUMN document_entities TEXT")
    if "processing_status" not in existing_columns:
        statements.append("ALTER TABLE files ADD COLUMN processing_status VARCHAR(20) DEFAULT 'uploading'")
    if "analysis_metadata" not in existing_columns:
        statements.append("ALTER TABLE files ADD COLUMN analysis_metadata TEXT")
    if "analysis_status" not in existing_columns:
        statements.append("ALTER TABLE files ADD COLUMN analysis_status VARCHAR(20) DEFAULT 'pending'")

    if not statements:
        return

    with engine.begin() as connection:
        for statement in statements:
            connection.execute(text(statement))
        connection.execute(text("UPDATE files SET analysis_status = 'pending' WHERE analysis_status IS NULL"))
        connection.execute(text("UPDATE files SET processing_status = 'ready' WHERE processing_status IS NULL AND content IS NOT NULL"))
        connection.execute(text("UPDATE files SET processing_status = 'uploading' WHERE processing_status IS NULL"))


def _ensure_message_columns() -> None:
    if engine is None:
        return

    inspector = inspect(engine)
    if "messages" not in inspector.get_table_names():
        return

    existing_columns = {column["name"] for column in inspector.get_columns("messages")}
    statements = []

    if "status" not in existing_columns:
        statements.append("ALTER TABLE messages ADD COLUMN status VARCHAR(20) DEFAULT 'completed'")
    if "response" not in existing_columns:
        statements.append("ALTER TABLE messages ADD COLUMN response TEXT")

    if not statements:
        return

    with engine.begin() as connection:
        for statement in statements:
            connection.execute(text(statement))
        connection.execute(text("UPDATE messages SET status = 'completed' WHERE status IS NULL"))


def _ensure_file_chunk_columns() -> None:
    if engine is None:
        return

    inspector = inspect(engine)
    if "file_chunks" not in inspector.get_table_names():
        return

    existing_columns = {column["name"] for column in inspector.get_columns("file_chunks")}
    if "chunk_metadata" in existing_columns:
        return

    with engine.begin() as connection:
        connection.execute(text("ALTER TABLE file_chunks ADD COLUMN chunk_metadata TEXT"))


if engine is not None:
    Base.metadata.create_all(bind=engine)
    _ensure_file_analysis_columns()
    _ensure_message_columns()
    _ensure_file_chunk_columns()


@app.on_event("startup")
def _startup_embedding_check() -> None:
    validate_embedding_setup()
    if os.getenv("RETRIEVAL_DEBUG", "1").lower() in {"1", "true", "yes", "on"}:
        logging.getLogger("retrieval.pipeline").setLevel(logging.INFO)
        logging.getLogger("retrieval").setLevel(logging.INFO)
