import json
import os
import re
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

import requests

OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "gemma2:2b")

MAX_TOTAL_CHARS = 20000
MODEL_INPUT_CHARS = 5000
TRIM_HEAD_CHARS = 3000
TRIM_TAIL_CHARS = 1600
CHUNK_CHAR_LIMIT = MODEL_INPUT_CHARS
AI_TIMEOUT_SECONDS = 180

REQUIRED_STRUCTURE: Dict[str, Any] = {
    "document_title": "",
    "document_type": "",
    "summary": "",
    "entities": [],
    "records": [],
    "issues_detected": [],
    "normalizations_applied": [],
    "assumptions_made": [],
    "confidence_notes": [],
}


def analyze_document_content(content: str) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    cleaned, warnings = _clean_text(content)
    if not cleaned:
        empty = _normalize_output({
            "summary": "No extractable text was found.",
            "issues_detected": ["No extractable text was found."],
        })
        metadata = _build_metadata(0, True, warnings, 0, 0)
        return empty, metadata

    truncated = False
    source_length = len(cleaned)
    if len(cleaned) > MAX_TOTAL_CHARS:
        cleaned = cleaned[:MAX_TOTAL_CHARS]
        warnings.append("content_truncated")
        truncated = True

    cleaned, trimmed = _trim_for_model(cleaned)
    if trimmed:
        warnings.append("content_trimmed_for_model")

    chunks = _chunk_text(cleaned, CHUNK_CHAR_LIMIT)
    chunk_outputs = []
    for index, chunk in enumerate(chunks, start=1):
        prompt = _build_extraction_prompt(chunk, index, len(chunks))
        raw = _call_ollama(prompt)
        parsed = _parse_json_with_repair(raw)
        chunk_outputs.append(_normalize_output(parsed))

    if len(chunk_outputs) == 1:
        final_output = chunk_outputs[0]
    else:
        final_output = _merge_outputs(chunk_outputs)

    final_output = _normalize_output(final_output)
    metadata = _build_metadata(len(chunks), truncated, warnings, source_length, len(cleaned))
    return final_output, metadata


def _build_metadata(
    chunk_count: int,
    truncated: bool,
    warnings: List[str],
    source_length: int,
    processed_length: int,
) -> Dict[str, Any]:
    return {
        "model": OLLAMA_MODEL,
        "analyzed_at": datetime.now(timezone.utc).isoformat(),
        "chunk_count": chunk_count,
        "truncated": truncated,
        "source_chars": source_length,
        "processed_chars": processed_length,
        "warnings": warnings,
    }


def _trim_for_model(text: str) -> Tuple[str, bool]:
    if len(text) <= MODEL_INPUT_CHARS:
        return text, False

    head = text[:TRIM_HEAD_CHARS].rstrip()
    tail = text[-TRIM_TAIL_CHARS:].lstrip()
    combined = f"{head}\n\n[...content truncated...]\n\n{tail}"
    if len(combined) > MODEL_INPUT_CHARS:
        combined = combined[:MODEL_INPUT_CHARS]
    return combined, True


def _clean_text(content: str) -> Tuple[str, List[str]]:
    warnings: List[str] = []
    if not content:
        return "", warnings

    text = content.replace("\u0000", " ")
    text = re.sub(r"[\x00-\x08\x0B-\x1F\x7F]", " ", text)
    text = re.sub(r"\r\n?", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    text = re.sub(r"[ \t]{2,}", " ", text)
    text = text.strip()
    return text, warnings


def _chunk_text(text: str, limit: int) -> List[str]:
    if len(text) <= limit:
        return [text]

    paragraphs = text.split("\n\n")
    chunks: List[str] = []
    buffer: List[str] = []
    current_len = 0

    for paragraph in paragraphs:
        para = paragraph.strip()
        if not para:
            continue
        para_len = len(para) + 2
        if para_len > limit:
            if buffer:
                chunks.append("\n\n".join(buffer))
                buffer = []
                current_len = 0
            for start in range(0, len(para), limit):
                chunks.append(para[start:start + limit])
            continue
        if current_len + para_len > limit and buffer:
            chunks.append("\n\n".join(buffer))
            buffer = [para]
            current_len = len(para)
        else:
            buffer.append(para)
            current_len += para_len

    if buffer:
        chunks.append("\n\n".join(buffer))

    return chunks


def _build_extraction_prompt(chunk: str, part: int, total: int) -> str:
    return (
        "You are an AI-powered document normalization and data extraction engine.\n"
        "Your task is to extract structured information, normalize inconsistent values, "
        "detect missing or erroneous fields, infer values only when reasonably possible, "
        "and produce clean machine-readable JSON.\n\n"
        "Rules:\n"
        "- Remove noisy formatting and OCR artifacts.\n"
        "- Standardize units (e.g., sq.ft, sq ft, sqft -> square_feet).\n"
        "- Normalize dates to YYYY-MM-DD.\n"
        "- Clean numeric values (commas, corrupted decimals, OCR artifacts).\n"
        "- Detect duplicate entities or repeated records.\n"
        "- Mark uncertain fields explicitly and explain assumptions.\n"
        "- Detect inconsistencies or impossible values.\n"
        "- NEVER hallucinate unsupported facts.\n"
        "- If a field is missing and cannot be inferred, set it to \"unknown\".\n"
        "- Output STRICT JSON ONLY matching this schema:\n"
        "{"
        "\"document_title\": \"\",\n"
        "\"document_type\": \"\",\n"
        "\"summary\": \"\",\n"
        "\"entities\": [],\n"
        "\"records\": [],\n"
        "\"issues_detected\": [],\n"
        "\"normalizations_applied\": [],\n"
        "\"assumptions_made\": [],\n"
        "\"confidence_notes\": []"
        "}\n\n"
        f"Document chunk {part} of {total}:\n"
        f"{chunk}\n"
        "Return JSON only."
    )


def _build_merge_prompt(existing: Dict[str, Any], incoming: Dict[str, Any]) -> str:
    existing_json = json.dumps(existing, ensure_ascii=True)
    incoming_json = json.dumps(incoming, ensure_ascii=True)
    return (
        "You are merging two structured document analysis outputs into one.\n"
        "Combine records, deduplicate entities, merge issues, and preserve the most "
        "complete normalized values. If there are conflicts, note them in issues_detected "
        "and confidence_notes.\n"
        "Return STRICT JSON ONLY following the schema:\n"
        "{"
        "\"document_title\": \"\",\n"
        "\"document_type\": \"\",\n"
        "\"summary\": \"\",\n"
        "\"entities\": [],\n"
        "\"records\": [],\n"
        "\"issues_detected\": [],\n"
        "\"normalizations_applied\": [],\n"
        "\"assumptions_made\": [],\n"
        "\"confidence_notes\": []"
        "}\n\n"
        "Existing JSON:\n"
        f"{existing_json}\n\n"
        "Incoming JSON:\n"
        f"{incoming_json}\n\n"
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


def _parse_json_with_repair(raw: str) -> Dict[str, Any]:
    parsed = _try_parse_json(raw)
    if parsed is not None:
        return parsed

    repaired = _repair_json(raw)
    parsed = _try_parse_json(repaired)
    if parsed is not None:
        return parsed

    raise ValueError("AI returned malformed JSON")


def _try_parse_json(raw: str) -> Optional[Dict[str, Any]]:
    if not raw:
        return None

    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        pass

    start = raw.find("{")
    end = raw.rfind("}")
    if start != -1 and end != -1 and end > start:
        snippet = raw[start:end + 1]
        try:
            return json.loads(snippet)
        except json.JSONDecodeError:
            return None

    return None


def _repair_json(raw: str) -> str:
    prompt = (
        "Fix the following content into STRICT JSON that matches the schema exactly. "
        "Return JSON only.\n\n"
        f"{raw}"
    )
    try:
        return _call_ollama(prompt)
    except requests.RequestException:
        return raw


def _normalize_output(output: Dict[str, Any]) -> Dict[str, Any]:
    normalized: Dict[str, Any] = {}
    for key, default in REQUIRED_STRUCTURE.items():
        value = output.get(key, default) if isinstance(output, dict) else default
        if isinstance(default, list):
            if isinstance(value, list):
                normalized[key] = value
            elif value is None:
                normalized[key] = []
            else:
                normalized[key] = [value]
        else:
            normalized[key] = value if value is not None else default

    normalized["records"] = _normalize_records(normalized.get("records", []))
    normalized["entities"] = _normalize_entities(normalized.get("entities", []))
    normalized["issues_detected"] = _normalize_list(normalized.get("issues_detected", []))
    normalized["normalizations_applied"] = _normalize_list(normalized.get("normalizations_applied", []))
    normalized["assumptions_made"] = _normalize_list(normalized.get("assumptions_made", []))
    normalized["confidence_notes"] = _normalize_list(normalized.get("confidence_notes", []))
    return normalized


def _normalize_list(items: List[Any]) -> List[str]:
    if not isinstance(items, list):
        return []
    cleaned = []
    for item in items:
        if item is None:
            continue
        text = str(item).strip()
        if text:
            cleaned.append(text)
    return cleaned


def _normalize_entities(entities: List[Any]) -> List[Any]:
    if not isinstance(entities, list):
        return []
    deduped = []
    seen = set()
    for entity in entities:
        key = json.dumps(entity, sort_keys=True, ensure_ascii=True) if isinstance(entity, dict) else str(entity)
        if key in seen:
            continue
        seen.add(key)
        deduped.append(entity)
    return deduped


def _normalize_records(records: List[Any]) -> List[Dict[str, Any]]:
    if not isinstance(records, list):
        return []
    normalized: List[Dict[str, Any]] = []
    seen = set()
    for record in records:
        if isinstance(record, dict):
            cleaned = {
                key: ("unknown" if value in (None, "") else value)
                for key, value in record.items()
            }
        else:
            cleaned = {"value": "unknown" if record in (None, "") else record}
        key = json.dumps(cleaned, sort_keys=True, ensure_ascii=True)
        if key in seen:
            continue
        seen.add(key)
        normalized.append(cleaned)
    return normalized


def _merge_outputs(outputs: List[Dict[str, Any]]) -> Dict[str, Any]:
    merged = outputs[0]
    for output in outputs[1:]:
        prompt = _build_merge_prompt(merged, output)
        raw = _call_ollama(prompt)
        merged = _normalize_output(_parse_json_with_repair(raw))
    return merged
