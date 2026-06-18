import json
import logging
import math
import re
from typing import Any, Dict, List, Optional, Set, Tuple

from sqlalchemy.orm import Session

from models import FileChunk
from services.embedding_service import get_query_embedding
from utils.query_normalizer import normalize_query
from utils.retrieval_debug import is_debug_enabled, log_list, log_stage

logger = logging.getLogger("retrieval")

ENTITY_QUERY_PATTERN = re.compile(
    r"\b(what|who|when|where|how)\b.*\b(of|for|about)\b|\b(age|name|address|phone|email|salary|designation)\b.*\b(of|for)\b",
    re.IGNORECASE,
)
ATTRIBUTE_TOKENS = {
    "age",
    "name",
    "address",
    "phone",
    "email",
    "salary",
    "designation",
    "role",
    "dob",
    "birth",
    "date",
    "id",
    "employee",
    "department",
}


def retrieve_relevant_chunks(
    query: str,
    file_id: int,
    db: Session,
    top_k: int | None = None,
    intent: str = "",
) -> List[Dict[str, Any]]:
    normalized_query = normalize_query(query)
    if not normalized_query:
        return []

    expanded_queries = _expand_query(normalized_query)
    is_entity_query = _is_entity_query(normalized_query, query)
    resolved_top_k = _select_top_k(normalized_query, top_k, is_entity_query)

    log_stage(
        "retrieval_start",
        file_id=file_id,
        raw_query=query,
        normalized_query=normalized_query,
        expanded_queries=expanded_queries,
        is_entity_query=is_entity_query,
        top_k=resolved_top_k,
        intent=intent,
    )

    query_embedding = get_query_embedding(normalized_query)
    embedding_available = bool(query_embedding)
    if embedding_available:
        log_stage("query_embedding_ready", dim=len(query_embedding), model_hint="nomic-embed-text")
    else:
        log_stage("query_embedding_missing", file_id=file_id)

    chunks = db.query(FileChunk).filter(FileChunk.file_id == file_id).order_by(FileChunk.chunk_index).all()
    log_stage("retrieval_candidates", file_id=file_id, chunk_count=len(chunks))

    if not chunks:
        return []

    phrases = _extract_phrases(normalized_query, query)
    query_tokens = [token for token in normalized_query.split() if len(token) > 1]
    attribute_tokens = [token for token in query_tokens if token in ATTRIBUTE_TOKENS]

    alt_embeddings: List[List[float]] = []
    if embedding_available and expanded_queries[1:]:
        for alt_query in expanded_queries[1:3]:
            alt_embedding = get_query_embedding(alt_query)
            if alt_embedding:
                alt_embeddings.append(alt_embedding)
        log_stage("expanded_query_embeddings", count=len(alt_embeddings))

    scored: List[Dict[str, Any]] = []
    for chunk in chunks:
        metadata = _parse_chunk_metadata(chunk)
        chunk_text = chunk.chunk_text or ""
        chunk_lower = chunk_text.lower()

        embedding_score = 0.0
        if embedding_available:
            embedding = _parse_embedding(chunk.embedding)
            if embedding and len(embedding) == len(query_embedding):
                embedding_score = _cosine_similarity(query_embedding, embedding)
            elif embedding:
                log_stage(
                    "embedding_dim_mismatch",
                    file_id=file_id,
                    chunk_index=chunk.chunk_index,
                    query_dim=len(query_embedding),
                    chunk_dim=len(embedding),
                )

        keyword_score = _keyword_score(chunk_lower, query_tokens)
        phrase_score = _phrase_score(chunk_lower, phrases)
        metadata_entity_score = _metadata_entity_score(metadata, phrases, attribute_tokens)
        expanded_embedding_score = 0.0

        if embedding_available and alt_embeddings:
            embedding = _parse_embedding(chunk.embedding)
            if embedding:
                for alt_embedding in alt_embeddings:
                    if len(embedding) == len(alt_embedding):
                        expanded_embedding_score = max(
                            expanded_embedding_score,
                            _cosine_similarity(alt_embedding, embedding),
                        )

        procedural_bonus = 0.25 if _is_procedural_chunk(chunk_text, intent) else 0.0

        hybrid_score = (
            (0.55 * embedding_score)
            + (0.22 * expanded_embedding_score)
            + (0.18 * keyword_score)
            + (0.35 * phrase_score)
            + (0.30 * metadata_entity_score)
            + procedural_bonus
        )

        if not embedding_available and keyword_score <= 0 and phrase_score <= 0 and metadata_entity_score <= 0:
            continue

        scored.append(
            {
                "chunk": chunk_text,
                "score": hybrid_score,
                "embedding_score": embedding_score,
                "expanded_embedding_score": expanded_embedding_score,
                "keyword_score": keyword_score,
                "phrase_score": phrase_score,
                "metadata_entity_score": metadata_entity_score,
                "index": chunk.chunk_index,
                "metadata": metadata,
                "preview": _preview(chunk_text),
            }
        )

    scored.sort(key=lambda item: item["score"], reverse=True)
    reranked = _rerank(scored, phrases, attribute_tokens, is_entity_query)
    top = reranked[: max(1, resolved_top_k)]

    log_list("retrieval_ranked", reranked[:10])
    log_list("retrieval_selected", top)

    return top


def _rerank(
    scored: List[Dict[str, Any]],
    phrases: List[str],
    attribute_tokens: List[str],
    is_entity_query: bool,
) -> List[Dict[str, Any]]:
    reranked: List[Dict[str, Any]] = []
    for item in scored:
        chunk_lower = (item.get("chunk") or "").lower()
        rerank_bonus = 0.0

        if is_entity_query and attribute_tokens:
            for attr in attribute_tokens:
                if attr in chunk_lower:
                    rerank_bonus += 0.15
            for phrase in phrases:
                if phrase in chunk_lower and any(attr in chunk_lower for attr in attribute_tokens):
                    rerank_bonus += 0.45

        if phrases and any(phrase in chunk_lower for phrase in phrases):
            rerank_bonus += 0.20

        item = dict(item)
        item["rerank_score"] = item["score"] + rerank_bonus
        reranked.append(item)

    reranked.sort(key=lambda entry: entry["rerank_score"], reverse=True)
    return reranked


def _expand_query(normalized_query: str) -> List[str]:
    queries = [normalized_query]
    tokens = normalized_query.split()
    if not tokens:
        return queries

    if " of " in f" {normalized_query} ":
        parts = normalized_query.split(" of ", 1)
        if len(parts) == 2:
            left, right = parts[0].strip(), parts[1].strip()
            if right:
                queries.append(right)
                queries.append(f"{right} {left}")
            if left:
                queries.append(left)

    # Bi-grams / tri-grams for entity names
    for size in (3, 2):
        for start in range(0, max(0, len(tokens) - size + 1)):
            phrase = " ".join(tokens[start : start + size])
            if len(phrase) > 4 and phrase not in queries:
                queries.append(phrase)

    deduped: List[str] = []
    seen: Set[str] = set()
    for entry in queries:
        if entry and entry not in seen:
            seen.add(entry)
            deduped.append(entry)
    return deduped[:6]


def _extract_phrases(normalized_query: str, raw_query: str) -> List[str]:
    phrases: List[str] = []
    normalized = normalized_query.strip()
    if normalized:
        phrases.append(normalized)

    if " of " in f" {normalized} ":
        _, tail = normalized.split(" of ", 1)
        tail = tail.strip()
        if tail:
            phrases.append(tail)

    tokens = normalized.split()
    stop = {
        "what",
        "who",
        "when",
        "where",
        "how",
        "is",
        "the",
        "a",
        "an",
        "of",
        "for",
        "about",
        "in",
        "on",
        "to",
    }
    content_tokens = [token for token in tokens if token not in stop]
    for size in (3, 2):
        for start in range(0, max(0, len(content_tokens) - size + 1)):
            phrase = " ".join(content_tokens[start : start + size])
            if len(phrase) > 3:
                phrases.append(phrase)

    # Preserve original casing phrases from raw query (names)
    for match in re.finditer(r"\b([A-Z][a-z]+(?:\s+[A-Z][a-z]+)+)\b", raw_query or ""):
        phrase = match.group(1).strip()
        if phrase:
            phrases.append(phrase.lower())

    deduped: List[str] = []
    seen: Set[str] = set()
    for phrase in phrases:
        cleaned = phrase.strip().lower()
        if cleaned and cleaned not in seen:
            seen.add(cleaned)
            deduped.append(cleaned)
    return deduped


def _is_entity_query(normalized_query: str, raw_query: str) -> bool:
    if ENTITY_QUERY_PATTERN.search(raw_query or ""):
        return True
    tokens = set(normalized_query.split())
    return bool(tokens & ATTRIBUTE_TOKENS)


def _metadata_entity_score(
    metadata: Dict[str, Any],
    phrases: List[str],
    attribute_tokens: List[str],
) -> float:
    if not metadata:
        return 0.0
    score = 0.0
    entities = [str(item).lower() for item in metadata.get("entities") or []]
    fields = [str(item).lower() for item in metadata.get("fields") or []]

    for phrase in phrases:
        phrase_lower = phrase.lower()
        for entity in entities:
            if phrase_lower in entity or entity in phrase_lower:
                score += 1.2

    for attr in attribute_tokens:
        if attr in fields:
            score += 0.8
    return score


def _parse_chunk_metadata(chunk: FileChunk) -> Dict[str, Any]:
    raw = getattr(chunk, "chunk_metadata", None)
    if not raw:
        return {}
    try:
        parsed = json.loads(raw)
        return parsed if isinstance(parsed, dict) else {}
    except json.JSONDecodeError:
        return {}


def _parse_embedding(raw: str | None) -> List[float]:
    if not raw:
        return []
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError:
        return []
    return parsed if isinstance(parsed, list) else []


def _select_top_k(normalized_query: str, top_k: int | None, is_entity_query: bool) -> int:
    if top_k is not None:
        cap = 8 if is_entity_query else 6
        return max(1, min(cap, top_k))
    if is_entity_query:
        return 6
    if "summarize" in normalized_query:
        return 5
    if len(normalized_query.split()) < 5:
        return 4
    return 5


def _is_procedural_chunk(text: str, intent: str) -> bool:
    if intent not in {"procedural_guidance", "follow_up", "troubleshooting"}:
        return False
    lowered = text.lower()
    if re.search(r"\b(step|steps|procedure|instructions|configure|setup|verify)\b", lowered):
        return True
    return bool(re.search(r"^\s*\d+[\).]", text, re.MULTILINE))


def _keyword_score(chunk_lower: str, query_tokens: List[str]) -> float:
    if not chunk_lower or not query_tokens:
        return 0.0
    hits = 0
    for token in query_tokens:
        if token in chunk_lower:
            hits += 1
    if hits == 0:
        return 0.0
    return hits / max(1, len(query_tokens))


def _phrase_score(chunk_lower: str, phrases: List[str]) -> float:
    if not chunk_lower or not phrases:
        return 0.0
    best = 0.0
    for phrase in phrases:
        if not phrase:
            continue
        if phrase in chunk_lower:
            word_count = len(phrase.split())
            best = max(best, 0.6 + (0.35 * word_count))
    return best


def _cosine_similarity(a: List[float], b: List[float]) -> float:
    if not a or not b:
        return 0.0
    length = min(len(a), len(b))
    if length == 0:
        return 0.0

    dot = 0.0
    norm_a = 0.0
    norm_b = 0.0
    for i in range(length):
        av = float(a[i])
        bv = float(b[i])
        dot += av * bv
        norm_a += av * av
        norm_b += bv * bv

    denom = math.sqrt(norm_a) * math.sqrt(norm_b)
    if denom == 0.0:
        return 0.0

    return dot / denom


def _preview(text: str, limit: int = 160) -> str:
    cleaned = " ".join((text or "").split())
    if len(cleaned) <= limit:
        return cleaned
    return cleaned[: limit - 3].rstrip() + "..."
