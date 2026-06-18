import json
import logging
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy import desc
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from database import SessionLocal, get_db
from models import Chat, File as StoredFile, Message, User
from services.ai_service import generate_response
from services.graph_retrieval import retrieve_graph_context
from services.query_service import refine_query_if_needed
from services.retrieval_service import retrieve_relevant_chunks, _is_entity_query
from utils.retrieval_debug import log_stage, is_debug_enabled
from utils.query_normalizer import normalize_query

router = APIRouter(prefix="/chat", tags=["chat"])
logger = logging.getLogger("chat")
DEBUG = False

INTENT_RESPONSES = {
    "greeting": [
        "Hey! How can I help you with your document today?",
        "Hello! Ready to analyze your files.",
    ],
    "gratitude": [
        "You're welcome!",
        "Glad I could help.",
    ],
    "goodbye": [
        "Goodbye!",
        "See you again.",
    ],
    "conversational": [
        "Happy to help!",
        "Glad that was useful.",
    ],
}

FOLLOW_UP_PHRASES = (
    "more detail",
    "more details",
    "more detailed",
    "more detailed steps",
    "explain further",
    "expand",
    "continue",
    "how exactly",
    "then what",
    "elaborate",
)

SUMMARY_KEYWORDS = ("summary", "summarize", "overview", "what is this document about")
PROCEDURAL_KEYWORDS = (
    "step",
    "steps",
    "procedure",
    "instructions",
    "how do i",
    "perform",
    "configure",
    "setup",
    "workflow",
    "guide",
)
TROUBLESHOOT_KEYWORDS = ("error", "issue", "problem", "fix", "troubleshoot", "not working")
DEFINITION_KEYWORDS = ("define", "meaning", "what is", "what does")
COMPARISON_KEYWORDS = ("compare", "difference", "vs", "versus")
EXPLANATION_KEYWORDS = ("explain", "why", "how", "describe", "details")


class ChatCreateRequest(BaseModel):
    user_id: int
    file_id: Optional[int] = None


class ChatQuestionRequest(BaseModel):
    chat_id: int
    question: str
    user_id: int


class ChatRenameRequest(BaseModel):
    title: str
    user_id: int


def _error(message: str, status_code: int) -> JSONResponse:
    return JSONResponse(status_code=status_code, content={"success": False, "error": message})


def _title_from_question(text: str) -> str:
    cleaned = " ".join(text.split())
    if len(cleaned) <= 60:
        return cleaned
    return cleaned[:57].rstrip() + "..."


def _get_user(db: Session, user_id: int) -> User:
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    return user


def _get_chat(db: Session, chat_id: int, user_id: int) -> Chat:
    chat = db.query(Chat).filter(Chat.id == chat_id, Chat.user_id == user_id).first()
    if not chat:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Chat not found")
    return chat


def _fallback_context(content: str, limit: int = 600) -> str:
    cleaned = (content or "").strip()
    if not cleaned:
        return "No relevant context was found in the document."
    if len(cleaned) <= limit:
        return cleaned
    return cleaned[:limit].rstrip() + "..."


def _compress_retrieved_chunks(chunks: list[str], limit: int = 300, entity_query: bool = False) -> str:
    per_chunk_limit = 900 if entity_query else limit
    compressed = []
    for chunk in chunks:
        snippet = _truncate_chunk(chunk, per_chunk_limit)
        if snippet:
            compressed.append(snippet)
    return "\n\n".join(compressed)


def _truncate_chunk(chunk: str, limit: int) -> str:
    cleaned = " ".join((chunk or "").split())
    if len(cleaned) <= limit:
        return cleaned
    return cleaned[: limit - 3].rstrip() + "..."


def _select_top_k(query: str, intent_hints: set[str]) -> int:
    normalized = " ".join((query or "").lower().split())
    if not normalized:
        return 3
    if _is_entity_query(normalized, query):
        return 6
    if "procedural_guidance" in intent_hints or "follow_up" in intent_hints:
        return 5
    if "summary" in intent_hints:
        return 5
    if len(normalized.split()) < 5:
        return 4
    return 5


def _select_graph_limit(query: str, intent_hints: set[str]) -> int:
    normalized = " ".join((query or "").lower().split())
    if len(normalized.split()) < 5:
        return 2
    if "procedural_guidance" in intent_hints or "summary" in intent_hints:
        return 3
    return 3


def _classify_intent(normalized_query: str) -> tuple[str, set[str]]:
    tokens = set((normalized_query or "").split())
    if not tokens:
        return "conversational", {"conversational"}

    if tokens & {"hi", "hello", "hey"}:
        return "greeting", {"greeting"}
    if "thank" in tokens or "thanks" in tokens or "appreciated" in tokens:
        return "gratitude", {"gratitude"}
    if tokens & {"bye", "goodbye"} or ("see" in tokens and "you" in tokens):
        return "goodbye", {"goodbye"}
    if tokens & {"nice", "cool", "awesome", "great"}:
        return "conversational", {"conversational"}

    intent_hints: set[str] = set()

    if any(phrase in normalized_query for phrase in FOLLOW_UP_PHRASES):
        intent_hints.add("follow_up")

    if any(keyword in normalized_query for keyword in SUMMARY_KEYWORDS):
        intent_hints.add("summary")
    if any(keyword in normalized_query for keyword in PROCEDURAL_KEYWORDS):
        intent_hints.add("procedural_guidance")
    if any(keyword in normalized_query for keyword in TROUBLESHOOT_KEYWORDS):
        intent_hints.add("troubleshooting")
    if any(keyword in normalized_query for keyword in COMPARISON_KEYWORDS):
        intent_hints.add("comparison")
    if any(keyword in normalized_query for keyword in DEFINITION_KEYWORDS):
        intent_hints.add("definition")
    if any(keyword in normalized_query for keyword in EXPLANATION_KEYWORDS):
        intent_hints.add("explanation")

    if not intent_hints:
        intent_hints.add("document")

    if "follow_up" in intent_hints:
        return "follow_up", intent_hints
    if "procedural_guidance" in intent_hints:
        return "procedural_guidance", intent_hints
    if "troubleshooting" in intent_hints:
        return "troubleshooting", intent_hints
    if "summary" in intent_hints:
        return "summary", intent_hints
    if "explanation" in intent_hints:
        return "explanation", intent_hints
    if "comparison" in intent_hints:
        return "comparison", intent_hints
    if "definition" in intent_hints:
        return "definition", intent_hints

    return "document", intent_hints


def _pick_intent_response(intent: str) -> str:
    options = INTENT_RESPONSES.get(intent)
    if not options:
        return ""
    return options[0]


def _get_last_assistant_response(db: Session, chat_id: int, message_id: int) -> str:
    message = (
        db.query(Message)
        .filter(
            Message.chat_id == chat_id,
            Message.id != message_id,
            Message.role == "assistant",
            Message.status == "completed",
        )
        .order_by(Message.created_at.desc())
        .first()
    )
    if not message:
        return ""
    text = message.response if message.response else message.content
    return " ".join((text or "").split())


def _build_conversation_context(db: Session, chat_id: int, message_id: int, limit: int = 8) -> str:
    messages = (
        db.query(Message)
        .filter(Message.chat_id == chat_id, Message.id != message_id)
        .order_by(Message.created_at.desc())
        .limit(limit)
        .all()
    )

    if not messages:
        return ""

    lines = []
    for item in reversed(messages):
        if item.role == "assistant" and item.status == "pending":
            continue
        role = "User" if item.role == "user" else "Assistant"
        text = item.response if item.role == "assistant" and item.response else item.content
        text = " ".join((text or "").split())
        if not text:
            continue
        lines.append(f"{role}: {text}")

    conversation = "\n".join(lines).strip()
    if len(conversation) > 1400:
        conversation = conversation[-1400:]
    return conversation


def _build_document_profile_context(stored_file: StoredFile) -> str:
    if not stored_file:
        return ""

    lines = []
    if stored_file.document_type:
        lines.append(f"Type: {stored_file.document_type}")
    if stored_file.document_summary:
        lines.append(f"Summary: {stored_file.document_summary}")
    if stored_file.document_purpose:
        lines.append(f"Purpose: {stored_file.document_purpose}")

    topics = _parse_json_list(stored_file.document_topics)
    if topics:
        lines.append(f"Topics: {', '.join(topics)}")

    entities = _parse_json_list(stored_file.document_entities)
    if entities:
        lines.append(f"Important entities: {', '.join(entities)}")

    return "\n".join(lines).strip()


def _parse_json_list(raw: str | None) -> list[str]:
    if not raw:
        return []
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError:
        return []
    if not isinstance(parsed, list):
        return []
    return [str(item).strip() for item in parsed if str(item).strip()]


def _process_chat_message(
    message_id: int,
    chat_id: int,
    file_id: int,
    content: str,
    graph_data: str | None,
    question: str,
) -> None:
    if SessionLocal is None:
        return

    db = SessionLocal()
    try:
        message = db.query(Message).filter(Message.id == message_id).first()
        if not message:
            return

        quick_normalized = normalize_query(question)
        intent, intent_hints = _classify_intent(quick_normalized)
        if intent in {"greeting", "gratitude", "goodbye", "conversational"}:
            response_text = _pick_intent_response(intent) or "Happy to help."
            message.status = "completed"
            message.response = response_text
            message.content = response_text
            db.commit()
            return

        normalized_query, corrected_query = refine_query_if_needed(question)
        if DEBUG:
            print("Query:", question)
            print("Normalized query:", normalized_query)
            print("Corrected query:", corrected_query)

        conversation_context = _build_conversation_context(db, chat_id, message_id)
        last_response = _get_last_assistant_response(db, chat_id, message_id)
        stored_file = db.query(StoredFile).filter(StoredFile.id == file_id).first()
        document_profile = _build_document_profile_context(stored_file)

        graph_limit = _select_graph_limit(normalized_query, intent_hints)
        graph_context = retrieve_graph_context(normalized_query, graph_data, max_relations=graph_limit)

        top_k = _select_top_k(normalized_query, intent_hints)
        entity_query = _is_entity_query(normalized_query, question)
        retrieved = retrieve_relevant_chunks(normalized_query, file_id, db, top_k=top_k, intent=intent)
        retrieved_chunks = [item["chunk"] for item in retrieved]

        if retrieved_chunks:
            logger.info("chat_retrieval_context_used message_id=%s chunks=%s", message_id, len(retrieved_chunks))
        else:
            logger.info("chat_retrieval_context_missing message_id=%s", message_id)

        text_context = ""
        if retrieved_chunks:
            text_context = _compress_retrieved_chunks(retrieved_chunks, entity_query=entity_query)

        if graph_context:
            logger.info("chat_graph_context_used message_id=%s", message_id)

        if not graph_context and not text_context:
            if document_profile:
                logger.info("chat_context_profile_only message_id=%s", message_id)
            else:
                logger.info("chat_context_fallback_snippet message_id=%s", message_id)
                text_context = _fallback_context(content)

        context_size = len(graph_context or "") + len(text_context or "") + len(document_profile or "")
        logger.info(
            "chat_context_ready message_id=%s graph_chars=%s text_chars=%s profile_chars=%s total_chars=%s entity_query=%s",
            message_id,
            len(graph_context or ""),
            len(text_context or ""),
            len(document_profile or ""),
            context_size,
            entity_query,
        )

        merged_context = "\n\n".join([part for part in [graph_context, text_context] if part])
        question_for_prompt = corrected_query if corrected_query else question
        intent_for_prompt = intent
        if entity_query:
            intent_for_prompt = "entity_lookup"
        if intent == "follow_up" and "procedural_guidance" in intent_hints:
            intent_for_prompt = "follow_up_procedural"

        if is_debug_enabled():
            log_stage(
                "chat_final_context",
                message_id=message_id,
                question=question,
                normalized_query=normalized_query,
                graph_context=graph_context,
                text_context=text_context,
                document_profile=document_profile,
                merged_context=merged_context,
                retrieved_chunks=retrieved,
            )

        if DEBUG:
            print("Graph context:", graph_context)
            print("Text context:", text_context)
            print("Conversation context:", conversation_context)
            print("Document profile:", document_profile)
            print("Intent:", intent_for_prompt)

        answer = generate_response(
            merged_context,
            question_for_prompt,
            conversation_context=conversation_context,
            document_profile=document_profile,
            intent=intent_for_prompt,
            last_response=last_response,
        )
        if answer.lower().startswith("ai service unavailable"):
            message.status = "failed"
            message.response = answer
        else:
            message.status = "completed"
            message.response = answer
            message.content = answer

        chat = db.query(Chat).filter(Chat.id == chat_id).first()
        if chat:
            chat.updated_at = datetime.now(timezone.utc)

        db.commit()
    except Exception as error:
        db.rollback()
        try:
            message = db.query(Message).filter(Message.id == message_id).first()
            if message:
                message.status = "failed"
                message.response = f"AI service unavailable: {error}"
                db.commit()
        except Exception:
            db.rollback()
    finally:
        db.close()


@router.post("/create")
def create_chat(payload: ChatCreateRequest, db: Session = Depends(get_db)):
    _get_user(db, payload.user_id)

    stored_file = None
    if payload.file_id is not None:
        stored_file = (
            db.query(StoredFile)
            .filter(StoredFile.id == payload.file_id, StoredFile.user_id == payload.user_id)
            .first()
        )
        if not stored_file:
            return _error("File not found", status_code=404)

    chat = Chat(
        user_id=payload.user_id,
        file_id=payload.file_id,
        title="New Chat",
    )
    db.add(chat)

    try:
        db.commit()
        db.refresh(chat)
    except SQLAlchemyError:
        db.rollback()
        return _error("Failed to create chat", status_code=500)

    return {
        "chat_id": chat.id,
        "title": chat.title,
        "file_id": chat.file_id,
        "file_name": stored_file.filename if stored_file else None,
        "has_analysis": bool(stored_file.structured_output) if stored_file else False,
        "analysis_status": stored_file.analysis_status if stored_file else "pending",
    }


@router.get("/list")
def list_chats(user_id: int, db: Session = Depends(get_db)):
    _get_user(db, user_id)
    chats = (
        db.query(Chat)
        .filter(Chat.user_id == user_id)
        .order_by(desc(Chat.updated_at))
        .all()
    )

    return [
        {
            "id": chat.id,
            "title": chat.title,
            "updated_at": chat.updated_at.isoformat() if chat.updated_at else None,
            "file_id": chat.file_id,
            "file_name": chat.file.filename if chat.file else None,
            "has_analysis": bool(chat.file.structured_output) if chat.file else False,
            "analysis_status": chat.file.analysis_status if chat.file else "pending",
        }
        for chat in chats
    ]


@router.get("/{chat_id}")
def get_chat(chat_id: int, user_id: int, db: Session = Depends(get_db)):
    chat = _get_chat(db, chat_id, user_id)
    messages = (
        db.query(Message)
        .filter(Message.chat_id == chat.id)
        .order_by(Message.created_at.asc())
        .all()
    )

    return {
        "chat_id": chat.id,
        "title": chat.title,
        "file_id": chat.file_id,
        "file_name": chat.file.filename if chat.file else None,
        "has_analysis": bool(chat.file.structured_output) if chat.file else False,
        "analysis_status": chat.file.analysis_status if chat.file else "pending",
        "messages": [
            {
                "id": msg.id,
                "role": msg.role,
                "content": msg.response if msg.role == "assistant" and msg.response else msg.content,
                "status": msg.status or "completed",
                "response": msg.response,
                "created_at": msg.created_at.isoformat() if msg.created_at else None,
            }
            for msg in messages
        ],
    }


@router.post("")
def chat(
    payload: ChatQuestionRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
):
    question = payload.question.strip()
    if not question:
        return _error("Question is required", status_code=400)

    chat = _get_chat(db, payload.chat_id, payload.user_id)
    if not chat.file_id:
        return _error("Chat is missing a file", status_code=400)

    stored_file = (
        db.query(StoredFile)
        .filter(StoredFile.id == chat.file_id, StoredFile.user_id == payload.user_id)
        .first()
    )

    if not stored_file:
        return _error("File not found", status_code=404)

    if not stored_file.content:
        return _error("File content is not available", status_code=400)

    user_message = Message(chat_id=chat.id, role="user", content=question, status="completed")
    assistant_message = Message(
        chat_id=chat.id,
        role="assistant",
        content="",
        status="pending",
    )
    db.add_all([user_message, assistant_message])

    if chat.title == "New Chat":
        chat.title = _title_from_question(question)

    chat.updated_at = datetime.now(timezone.utc)

    try:
        db.commit()
        db.refresh(chat)
        db.refresh(assistant_message)
    except SQLAlchemyError:
        db.rollback()
        return _error("Failed to save messages", status_code=500)

    background_tasks.add_task(
        _process_chat_message,
        assistant_message.id,
        chat.id,
        stored_file.id,
        stored_file.content,
        stored_file.graph_data,
        question,
    )

    return {
        "success": True,
        "message_id": assistant_message.id,
        "chat_id": chat.id,
        "title": chat.title,
        "updated_at": chat.updated_at.isoformat() if chat.updated_at else None,
    }


@router.get("/message/{message_id}")
def get_message_status(message_id: int, user_id: int, db: Session = Depends(get_db)):
    _get_user(db, user_id)
    message = (
            db.query(Message)
        .join(Chat, Message.chat_id == Chat.id)
        .filter(Message.id == message_id, Chat.user_id == user_id)
        .first()
    )

    if not message:
        return _error("Message not found", status_code=404)

    return {
        "success": True,
        "message_id": message.id,
        "status": message.status or "completed",
        "response": message.response,
    }


@router.delete("/{chat_id}")
def delete_chat(chat_id: int, user_id: int, db: Session = Depends(get_db)):
    chat = _get_chat(db, chat_id, user_id)
    db.delete(chat)

    try:
        db.commit()
    except SQLAlchemyError:
        db.rollback()
        return _error("Failed to delete chat", status_code=500)

    return {"success": True}


@router.put("/{chat_id}")
def rename_chat(chat_id: int, payload: ChatRenameRequest, db: Session = Depends(get_db)):
    title = payload.title.strip()
    if not title:
        return _error("Title is required", status_code=400)

    chat = _get_chat(db, chat_id, payload.user_id)
    chat.title = title
    chat.updated_at = datetime.now(timezone.utc)

    try:
        db.commit()
        db.refresh(chat)
    except SQLAlchemyError:
        db.rollback()
        return _error("Failed to rename chat", status_code=500)

    return {
        "success": True,
        "chat_id": chat.id,
        "title": chat.title,
        "updated_at": chat.updated_at.isoformat() if chat.updated_at else None,
    }
