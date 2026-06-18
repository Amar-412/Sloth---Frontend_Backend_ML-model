import json
import logging
import os
from typing import Any, Dict, List, Optional

logger = logging.getLogger("retrieval.pipeline")

DEBUG_ENABLED = os.getenv("RETRIEVAL_DEBUG", "1").lower() in {"1", "true", "yes", "on"}


def is_debug_enabled() -> bool:
    return DEBUG_ENABLED or logger.isEnabledFor(logging.DEBUG)


def log_stage(stage: str, **fields: Any) -> None:
    if not is_debug_enabled():
        return
    payload = " ".join(f"{key}={_format_value(value)}" for key, value in fields.items())
    logger.info("[RETRIEVAL] %s %s", stage, payload)


def log_list(stage: str, items: List[Dict[str, Any]], limit: int = 8) -> None:
    if not is_debug_enabled():
        return
    for index, item in enumerate(items[:limit], start=1):
        logger.info("[RETRIEVAL] %s rank=%s %s", stage, index, _format_item(item))
    if len(items) > limit:
        logger.info("[RETRIEVAL] %s truncated=%s", stage, len(items) - limit)


def _format_item(item: Dict[str, Any]) -> str:
    parts = []
    for key in (
        "chunk_index",
        "index",
        "score",
        "embedding_score",
        "keyword_score",
        "phrase_score",
        "rerank_score",
        "overlap_chars",
        "embedding_dim",
        "metadata",
        "preview",
        "chunk",
    ):
        if key in item and item[key] is not None:
            parts.append(f"{key}={_format_value(item[key])}")
    return " ".join(parts)


def _format_value(value: Any) -> str:
    if value is None:
        return "null"
    if isinstance(value, (dict, list)):
        try:
            text = json.dumps(value, ensure_ascii=True)
        except TypeError:
            text = str(value)
        if len(text) > 400:
            return text[:397] + "..."
        return text
    text = str(value).replace("\n", "\\n")
    if len(text) > 400:
        return text[:397] + "..."
    return text
