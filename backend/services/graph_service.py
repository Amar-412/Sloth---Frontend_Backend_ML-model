import json
import logging
import os
import re
from datetime import datetime, timezone
from typing import Any, Dict, List

import requests

try:
    import graphify
except ImportError:
    graphify = None

logger = logging.getLogger("graph")

OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "gemma2:2b")

MAX_GRAPH_CHARS = 6000
MAX_CONTEXT_RELATIONSHIPS = 5
AI_TIMEOUT_SECONDS = 120


def build_graph_payload(content: str) -> Dict[str, Any]:
    extracted = extract_graph_entities(content)
    entities = extracted.get("entities", [])
    relationships = extracted.get("relationships", [])

    graph = build_graph(entities, relationships)
    graphify_built = _build_graphify_graph(entities, relationships)
    metadata = {
        "model": OLLAMA_MODEL,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "graphify": graphify_built,
        "entity_count": len(entities),
        "relationship_count": len(relationships),
    }

    payload = {
        "entities": entities,
        "relationships": relationships,
        "graph": graph,
        "metadata": metadata,
    }

    logger.info(
        "graph_payload_built nodes=%s edges=%s graphify=%s",
        len(graph.get("nodes", [])),
        len(graph.get("edges", [])),
        graphify_built,
    )
    return payload


def load_graph_data(graph_json: str | None) -> Dict[str, Any]:
    if not graph_json:
        return {}
    try:
        parsed = json.loads(graph_json)
    except json.JSONDecodeError:
        logger.warning("graph_data_malformed")
        return {}
    return parsed if isinstance(parsed, dict) else {}


def serialize_graph_data(graph_payload: Dict[str, Any]) -> str:
    return json.dumps(graph_payload, ensure_ascii=True)


def build_graph_context(
    graph_payload: Dict[str, Any],
    question: str,
    max_relationships: int = MAX_CONTEXT_RELATIONSHIPS,
) -> str:
    if not graph_payload:
        logger.info("graph_context_missing payload_empty")
        return ""

    entities = _extract_entities(graph_payload)
    relationships = _extract_relationships(graph_payload)
    if not entities and not relationships:
        logger.info("graph_context_missing graph_empty")
        return ""

    question_lower = (question or "").lower()
    question_tokens = set(_tokenize(question_lower))

    matched_entities = []
    matched_entity_names = set()
    for entity in entities:
        name = entity.get("name", "")
        entity_type = entity.get("type", "")
        if _matches_entity(name, entity_type, question_lower, question_tokens):
            if name not in matched_entity_names:
                matched_entity_names.add(name)
                matched_entities.append(entity)

    matched_relationships = [
        rel
        for rel in relationships
        if rel.get("source") in matched_entity_names
        or rel.get("target") in matched_entity_names
    ]

    if not matched_relationships:
        matched_relationships = [
            rel
            for rel in relationships
            if _matches_relation(rel.get("relation", ""), question_tokens)
        ]

    logger.info(
        "graph_query_match entities=%s relationships=%s",
        [entity.get("name") for entity in matched_entities],
        len(matched_relationships),
    )

    context_lines: List[str] = []
    seen_lines = set()

    if matched_relationships:
        for rel in matched_relationships:
            source = rel.get("source", "").strip()
            target = rel.get("target", "").strip()
            relation = rel.get("relation", "").strip() or "related_to"
            if not source or not target:
                continue
            relation_text = relation.replace("_", " ")
            line = f"{source} {relation_text} {target}."
            if line not in seen_lines:
                seen_lines.add(line)
                context_lines.append(line)
            if len(context_lines) >= max_relationships:
                break
    elif matched_entities:
        for entity in matched_entities:
            name = entity.get("name", "").strip()
            entity_type = entity.get("type", "").strip()
            if not name:
                continue
            if entity_type:
                line = f"{name} is a {entity_type}."
            else:
                line = f"{name} is mentioned in the document."
            if line not in seen_lines:
                seen_lines.add(line)
                context_lines.append(line)
            if len(context_lines) >= max_relationships:
                break

    if not context_lines:
        logger.info("graph_context_missing no_matches")
        return ""

    return "\n".join(context_lines)


def extract_graph_entities(content: str) -> Dict[str, Any]:
    cleaned = _clean_text(content)
    if not cleaned:
        logger.info("graph_extract_empty")
        return {"entities": [], "relationships": []}

    truncated = cleaned[:MAX_GRAPH_CHARS]
    prompt = _build_extraction_prompt(truncated)

    try:
        raw = _call_ollama(prompt)
        parsed = _parse_json_with_fallback(raw)
        normalized = _normalize_graph_output(parsed)
        logger.info(
            "graph_extract_entities count=%s entities=%s",
            len(normalized.get("entities", [])),
            normalized.get("entities", []),
        )
        logger.info(
            "graph_extract_relationships count=%s relationships=%s",
            len(normalized.get("relationships", [])),
            normalized.get("relationships", []),
        )
        return normalized
    except Exception as error:
        logger.exception("graph_extract_failed error=%s", error)
        return {"entities": [], "relationships": []}


def build_graph(entities: List[Dict[str, Any]], relationships: List[Dict[str, Any]]) -> Dict[str, Any]:
    nodes: Dict[str, Dict[str, Any]] = {}
    for entity in entities:
        name = str(entity.get("name", "")).strip()
        if not name:
            continue
        nodes[name] = {
            "name": name,
            "type": str(entity.get("type", "")).strip(),
        }

    edges = []
    adjacency: Dict[str, List[Dict[str, str]]] = {}

    for rel in relationships:
        source = str(rel.get("source", "")).strip()
        target = str(rel.get("target", "")).strip()
        relation = str(rel.get("relation", "")).strip()
        if not source or not target:
            continue

        if source not in nodes:
            nodes[source] = {"name": source, "type": ""}
        if target not in nodes:
            nodes[target] = {"name": target, "type": ""}

        edge = {"source": source, "target": target, "relation": relation}
        edges.append(edge)
        adjacency.setdefault(source, []).append({"target": target, "relation": relation})

    logger.info("graph_built nodes=%s edges=%s", len(nodes), len(edges))
    return {
        "nodes": list(nodes.values()),
        "edges": edges,
        "adjacency": adjacency,
    }


def _build_graphify_graph(
    entities: List[Dict[str, Any]],
    relationships: List[Dict[str, Any]],
) -> bool:
    if graphify is None:
        logger.info("graphify_unavailable")
        return False

    graph_class = getattr(graphify, "Graph", None) or getattr(graphify, "Graphify", None)
    if graph_class is None:
        logger.warning("graphify_missing_graph_class")
        return False

    try:
        graph_obj = graph_class()
    except Exception as error:
        logger.warning("graphify_init_failed error=%s", error)
        return False

    add_node = getattr(graph_obj, "add_node", None)
    add_edge = getattr(graph_obj, "add_edge", None)
    add_relation = getattr(graph_obj, "add_relation", None)

    if callable(add_node):
        for entity in entities:
            name = str(entity.get("name", "")).strip()
            if not name:
                continue
            try:
                add_node(name, type=str(entity.get("type", "")).strip())
            except Exception:
                try:
                    add_node(name)
                except Exception:
                    continue

    if callable(add_edge):
        for rel in relationships:
            try:
                add_edge(rel.get("source"), rel.get("target"), relation=rel.get("relation"))
            except Exception:
                try:
                    add_edge(rel.get("source"), rel.get("target"))
                except Exception:
                    continue
    elif callable(add_relation):
        for rel in relationships:
            try:
                add_relation(rel.get("source"), rel.get("target"), rel.get("relation"))
            except Exception:
                try:
                    add_relation(rel.get("source"), rel.get("target"))
                except Exception:
                    continue

    logger.info("graphify_graph_built nodes=%s edges=%s", len(entities), len(relationships))
    return True


def _build_extraction_prompt(text: str) -> str:
    return (
        "You are an information extraction system.\n"
        "Extract entities and relationships from the document.\n\n"
        "Rules:\n"
        "- Only extract facts explicitly stated in the document.\n"
        "- Use short entity names as they appear in the text.\n"
        "- Use a clear entity type (Person, Device, Location, Organization, IP, etc.).\n"
        "- Use relation names in snake_case (connected_to, has_ip, located_in).\n"
        "- Return STRICT JSON only with this schema:\n"
        "{\n"
        "  \"entities\": [\n"
        "    {\"name\": \"\", \"type\": \"\"}\n"
        "  ],\n"
        "  \"relationships\": [\n"
        "    {\"source\": \"\", \"target\": \"\", \"relation\": \"\"}\n"
        "  ]\n"
        "}\n\n"
        "Document:\n"
        f"{text}\n\n"
        "Return JSON only."
    )


def _call_ollama(prompt: str) -> str:
    response = requests.post(
        f"{OLLAMA_BASE_URL}/api/generate",
        json={
            "model": OLLAMA_MODEL,
            "prompt": prompt,
            "stream": False,
            "options": {"temperature": 0.2},
        },
        timeout=AI_TIMEOUT_SECONDS,
    )
    response.raise_for_status()
    data = response.json()
    return (data.get("response") or "").strip()


def _parse_json_with_fallback(raw: str) -> Dict[str, Any]:
    parsed = _try_parse_json(raw)
    if parsed is not None:
        return parsed

    start = raw.find("{")
    end = raw.rfind("}")
    if start != -1 and end != -1 and end > start:
        snippet = raw[start:end + 1]
        parsed = _try_parse_json(snippet)
        if parsed is not None:
            return parsed

    raise ValueError("AI returned malformed JSON")


def _try_parse_json(raw: str) -> Dict[str, Any] | None:
    if not raw:
        return None
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError:
        return None
    return parsed if isinstance(parsed, dict) else None


def _normalize_graph_output(output: Dict[str, Any]) -> Dict[str, Any]:
    entities = []
    relationships = []

    for entity in output.get("entities", []) if isinstance(output, dict) else []:
        if isinstance(entity, dict):
            name = str(entity.get("name", "")).strip()
            entity_type = str(entity.get("type", "")).strip() or "Unknown"
        else:
            name = str(entity).strip()
            entity_type = "Unknown"
        if name:
            entities.append({"name": name, "type": entity_type})

    for rel in output.get("relationships", []) if isinstance(output, dict) else []:
        if isinstance(rel, dict):
            source = str(rel.get("source", "")).strip()
            target = str(rel.get("target", "")).strip()
            relation = str(rel.get("relation", "")).strip()
        else:
            continue
        if source and target:
            relationships.append({"source": source, "target": target, "relation": relation})

    entities = _dedupe_entities(entities)
    relationships = _dedupe_relationships(relationships)

    return {"entities": entities, "relationships": relationships}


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


def _clean_text(content: str) -> str:
    if not content:
        return ""
    text = content.replace("\u0000", " ")
    text = re.sub(r"[\x00-\x08\x0B-\x1F\x7F]", " ", text)
    text = re.sub(r"\r\n?", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    text = re.sub(r"[ \t]{2,}", " ", text)
    return text.strip()


def _tokenize(text: str) -> List[str]:
    return re.findall(r"\w+", text.lower())


def _matches_entity(name: str, entity_type: str, question: str, tokens: set[str]) -> bool:
    name_lower = (name or "").lower()
    if not name_lower:
        return False
    if name_lower in question:
        return True
    name_tokens = set(_tokenize(name_lower))
    if name_tokens & tokens:
        return True

    type_lower = (entity_type or "").lower()
    if type_lower and type_lower in question:
        return True
    type_tokens = set(_tokenize(type_lower))
    return bool(type_tokens & tokens)


def _matches_relation(relation: str, tokens: set[str]) -> bool:
    relation_tokens = set(_tokenize(relation or ""))
    return bool(relation_tokens & tokens)


def _extract_entities(graph_payload: Dict[str, Any]) -> List[Dict[str, str]]:
    entities: List[Dict[str, str]] = []
    raw_entities = graph_payload.get("entities") or []
    raw_nodes = graph_payload.get("graph", {}).get("nodes") or []

    for entity in list(raw_entities) + list(raw_nodes):
        if isinstance(entity, dict):
            name = str(entity.get("name", "")).strip()
            entity_type = str(entity.get("type", "")).strip()
        else:
            name = str(entity).strip()
            entity_type = ""
        if name:
            entities.append({"name": name, "type": entity_type})

    return _dedupe_entities(entities)


def _extract_relationships(graph_payload: Dict[str, Any]) -> List[Dict[str, str]]:
    relationships: List[Dict[str, str]] = []
    raw_relationships = graph_payload.get("relationships") or []
    raw_edges = graph_payload.get("graph", {}).get("edges") or []

    for rel in list(raw_relationships) + list(raw_edges):
        if not isinstance(rel, dict):
            continue
        source = str(rel.get("source", "")).strip()
        target = str(rel.get("target", "")).strip()
        relation = str(rel.get("relation", "")).strip()
        if source and target:
            relationships.append({"source": source, "target": target, "relation": relation})

    return _dedupe_relationships(relationships)
