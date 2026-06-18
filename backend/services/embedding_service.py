import json
import logging
import os
import time
from typing import Any, Dict, List, Tuple

import requests

from utils.retrieval_debug import is_debug_enabled, log_stage

logger = logging.getLogger("embedding")

OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
OLLAMA_EMBED_MODEL = os.getenv("OLLAMA_EMBED_MODEL", "nomic-embed-text")

MAX_EMBED_CHARS = 2000
AI_TIMEOUT_SECONDS = 60
MAX_RETRIES = 2
RETRY_BACKOFF_SECONDS = 0.5

EMBED_ENDPOINT = "/api/embed"
EMBEDDINGS_ENDPOINT = "/api/embeddings"
TAGS_ENDPOINT = "/api/tags"

DOCUMENT_PREFIX = "search_document: "
QUERY_PREFIX = "search_query: "


def get_document_embedding(text: str) -> List[float]:
    return get_embedding(text, prefix=DOCUMENT_PREFIX)


def get_query_embedding(text: str) -> List[float]:
    return get_embedding(text, prefix=QUERY_PREFIX)


def get_embedding(text: str, prefix: str = "") -> List[float]:
    prepared = _prepare_text(text, prefix)
    if not prepared:
        return []

    last_error: Exception | None = None
    for attempt in range(MAX_RETRIES + 1):
        try:
            embedding = _request_embedding(prepared)
            if embedding:
                if is_debug_enabled():
                    log_stage(
                        "embedding_generated",
                        model=OLLAMA_EMBED_MODEL,
                        dim=len(embedding),
                        prefix=prefix.strip(),
                        text_chars=len(prepared),
                        text_preview=prepared[:120],
                    )
                return embedding
        except requests.Timeout as error:
            last_error = error
            logger.warning(
                "embedding_timeout attempt=%s url=%s reason=%s",
                attempt + 1,
                OLLAMA_BASE_URL,
                error,
            )
        except requests.RequestException as error:
            last_error = error
            logger.warning("embedding_request_failed attempt=%s error=%s", attempt + 1, error)

        if attempt < MAX_RETRIES:
            time.sleep(RETRY_BACKOFF_SECONDS * (attempt + 1))

    if last_error:
        logger.warning("embedding_failed error=%s", last_error)
    return []


def embedding_health() -> Dict[str, Any]:
    connected, models = _fetch_ollama_models()
    model_available = any(model.startswith(OLLAMA_EMBED_MODEL) for model in models)
    return {
        "success": True,
        "model": OLLAMA_EMBED_MODEL,
        "ollama_connected": connected,
        "model_available": model_available,
    }


def validate_embedding_setup() -> None:
    status = embedding_health()
    if status.get("ollama_connected"):
        logger.info("[OK] Ollama connected")
    else:
        logger.warning("[WARN] Ollama not reachable")

    if status.get("model_available"):
        logger.info("[OK] %s available", OLLAMA_EMBED_MODEL)
    else:
        logger.warning("[WARN] %s not available", OLLAMA_EMBED_MODEL)


def _prepare_text(text: str, prefix: str) -> str:
    cleaned = " ".join((text or "").split()).strip()
    if not cleaned:
        return ""
    combined = f"{prefix}{cleaned}" if prefix else cleaned
    if len(combined) <= MAX_EMBED_CHARS:
        return combined
    return combined[:MAX_EMBED_CHARS]


def _request_embedding(prepared: str) -> List[float]:
    embedding = _call_embed_endpoint(prepared)
    if embedding:
        return embedding
    return _call_embeddings_endpoint(prepared)


def _call_embed_endpoint(prepared: str) -> List[float]:
    url = f"{OLLAMA_BASE_URL}{EMBED_ENDPOINT}"
    payload = {"model": OLLAMA_EMBED_MODEL, "input": prepared}
    try:
        response = requests.post(url, json=payload, timeout=AI_TIMEOUT_SECONDS)
    except requests.Timeout as error:
        _log_request_exception(url, payload, error)
        raise
    except requests.RequestException as error:
        _log_request_exception(url, payload, error)
        raise
    if response.status_code == 404:
        _log_http_failure(url, payload, response)
        return []
    if not response.ok:
        _log_http_failure(url, payload, response)
        response.raise_for_status()

    data = _safe_json(response)
    embeddings = data.get("embeddings") if isinstance(data, dict) else None
    if isinstance(embeddings, list) and embeddings:
        first = embeddings[0]
        if isinstance(first, list):
            return _normalize_embedding(first)
    _log_parse_failure(url, payload, response, data)
    return []


def _call_embeddings_endpoint(prepared: str) -> List[float]:
    url = f"{OLLAMA_BASE_URL}{EMBEDDINGS_ENDPOINT}"
    payload = {"model": OLLAMA_EMBED_MODEL, "prompt": prepared}
    try:
        response = requests.post(url, json=payload, timeout=AI_TIMEOUT_SECONDS)
    except requests.Timeout as error:
        _log_request_exception(url, payload, error)
        raise
    except requests.RequestException as error:
        _log_request_exception(url, payload, error)
        raise
    if not response.ok:
        _log_http_failure(url, payload, response)
        response.raise_for_status()

    data = _safe_json(response)
    embedding = data.get("embedding") if isinstance(data, dict) else None
    if isinstance(embedding, list):
        return _normalize_embedding(embedding)
    _log_parse_failure(url, payload, response, data)
    return []


def _normalize_embedding(raw: List[Any]) -> List[float]:
    cleaned = []
    for value in raw:
        try:
            cleaned.append(float(value))
        except (TypeError, ValueError):
            continue
    return cleaned


def _safe_json(response: requests.Response) -> Dict[str, Any]:
    try:
        return response.json()
    except ValueError:
        return {}


def _log_http_failure(url: str, payload: Dict[str, Any], response: requests.Response) -> None:
    logger.warning(
        "embedding_http_failure url=%s status=%s payload=%s body=%s",
        url,
        response.status_code,
        _payload_preview(payload),
        _body_preview(response.text),
    )


def _log_parse_failure(url: str, payload: Dict[str, Any], response: requests.Response, data: Any) -> None:
    logger.warning(
        "embedding_parse_failure url=%s status=%s payload=%s body=%s parsed=%s",
        url,
        response.status_code,
        _payload_preview(payload),
        _body_preview(response.text),
        _body_preview(json.dumps(data, ensure_ascii=True)),
    )


def _log_request_exception(url: str, payload: Dict[str, Any], error: Exception) -> None:
    logger.warning(
        "embedding_request_exception url=%s payload=%s error=%s",
        url,
        _payload_preview(payload),
        error,
    )


def _payload_preview(payload: Dict[str, Any]) -> str:
    preview = dict(payload)
    text = preview.get("input") or preview.get("prompt") or ""
    preview["text_length"] = len(text)
    preview["text_preview"] = _body_preview(text)
    preview.pop("input", None)
    preview.pop("prompt", None)
    return json.dumps(preview, ensure_ascii=True)


def _body_preview(text: str, limit: int = 280) -> str:
    cleaned = " ".join((text or "").split())
    if len(cleaned) <= limit:
        return cleaned
    return cleaned[: limit - 3].rstrip() + "..."


def _fetch_ollama_models() -> Tuple[bool, List[str]]:
    url = f"{OLLAMA_BASE_URL}{TAGS_ENDPOINT}"
    try:
        response = requests.get(url, timeout=10)
        if not response.ok:
            _log_http_failure(url, {}, response)
            return False, []
        data = _safe_json(response)
        models = [model.get("name", "") for model in data.get("models", []) if model.get("name")]
        return True, models
    except requests.RequestException as error:
        logger.warning("embedding_tags_failed url=%s error=%s", url, error)
        return False, []
