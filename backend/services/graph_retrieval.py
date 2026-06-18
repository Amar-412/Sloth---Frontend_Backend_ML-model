import logging
import re
from difflib import SequenceMatcher
from typing import Any, Dict, List

from services.graph_service import load_graph_data
from utils.query_normalizer import normalize_query
from utils.retrieval_debug import log_stage, is_debug_enabled

logger = logging.getLogger("graph_retrieval")


def retrieve_graph_context(query: str, graph_data: str | None, max_relations: int = 3) -> str:
    payload = load_graph_data(graph_data)
    if not payload:
        logger.info("graph_retrieval_empty")
        return ""

    normalized_query = normalize_query(query)
    if not normalized_query:
        return ""

    entities = _extract_entities(payload)
    relationships = _extract_relationships(payload)

    matched_entities = _match_entities(entities, normalized_query)
    matched_names = {entity["name"] for entity in matched_entities}

    matched_relationships = [
        rel
        for rel in relationships
        if rel.get("source") in matched_names or rel.get("target") in matched_names
    ]

    if not matched_relationships:
        matched_relationships = [
            rel
            for rel in relationships
            if _relation_matches(rel.get("relation", ""), normalized_query)
        ]

    trimmed_relationships = matched_relationships[: max(1, max_relations)]

    logger.info(
        "graph_retrieval_matches entities=%s relations=%s",
        [entity["name"] for entity in matched_entities],
        len(trimmed_relationships),
    )

    lines = []
    for rel in trimmed_relationships:
        source = rel.get("source", "").strip()
        target = rel.get("target", "").strip()
        relation = rel.get("relation", "").strip() or "related_to"
        if not source or not target:
            continue
        relation_text = relation.replace("_", " ")
        lines.append(f"{source} {relation_text} {target}.")

    context = " ".join(lines).strip()
    if is_debug_enabled():
        log_stage(
            "graph_context_built",
            query=query,
            matched_entities=[entity["name"] for entity in matched_entities],
            relation_count=len(trimmed_relationships),
            context_preview=context[:300],
        )
    return context


def _extract_entities(payload: Dict[str, Any]) -> List[Dict[str, str]]:
    raw_entities = payload.get("entities") or []
    raw_nodes = payload.get("graph", {}).get("nodes") or []
    combined = []

    for entry in list(raw_entities) + list(raw_nodes):
        if isinstance(entry, dict):
            name = str(entry.get("name", "")).strip()
            entity_type = str(entry.get("type", "")).strip()
        else:
            name = str(entry).strip()
            entity_type = ""
        if name:
            combined.append({"name": name, "type": entity_type})

    return _dedupe_entities(combined)


def _extract_relationships(payload: Dict[str, Any]) -> List[Dict[str, str]]:
    raw_relationships = payload.get("relationships") or []
    raw_edges = payload.get("graph", {}).get("edges") or []
    combined = []

    for rel in list(raw_relationships) + list(raw_edges):
        if not isinstance(rel, dict):
            continue
        source = str(rel.get("source", "")).strip()
        target = str(rel.get("target", "")).strip()
        relation = str(rel.get("relation", "")).strip()
        if source and target:
            combined.append({"source": source, "target": target, "relation": relation})

    return _dedupe_relationships(combined)


def _dedupe_entities(entities: List[Dict[str, str]]) -> List[Dict[str, str]]:
    seen = set()
    deduped = []
    for entity in entities:
        key = (entity.get("name", "").lower(), entity.get("type", "").lower())
        if key in seen:
            continue
        seen.add(key)
        deduped.append(entity)
    return deduped


def _dedupe_relationships(relationships: List[Dict[str, str]]) -> List[Dict[str, str]]:
    seen = set()
    deduped = []
    for rel in relationships:
        key = (
            rel.get("source", "").lower(),
            rel.get("target", "").lower(),
            rel.get("relation", "").lower(),
        )
        if key in seen:
            continue
        seen.add(key)
        deduped.append(rel)
    return deduped


def _match_entities(entities: List[Dict[str, str]], query: str) -> List[Dict[str, str]]:
    matches = []
    query_tokens = set(query.split())
    for entity in entities:
        name = entity.get("name", "")
        if not name:
            continue
        name_lower = name.lower()
        name_tokens = set(name_lower.split())
        if name_lower in query or name_tokens & query_tokens:
            matches.append(entity)
            continue
        if _fuzzy_match_tokens(query_tokens, name_lower):
            matches.append(entity)
    return matches


def _relation_matches(relation: str, query: str) -> bool:
    if not relation:
        return False
    relation_tokens = set(relation.replace("_", " ").lower().split())
    query_tokens = set(query.split())
    if relation_tokens & query_tokens:
        return True
    return _fuzzy_match_tokens(query_tokens, " ".join(relation_tokens))


def _fuzzy_match_tokens(tokens: set[str], candidate: str) -> bool:
    if not tokens or not candidate:
        return False
    candidate_lower = candidate.lower()
    for token in tokens:
        if len(token) < 3:
            continue
        if token in candidate_lower:
            return True
        if SequenceMatcher(None, token, candidate_lower).ratio() >= 0.8:
            return True
    return False
