import json
import re
from typing import Any, Dict, List

DEFAULT_CHUNK_SIZE = 800
DEFAULT_OVERLAP = 200

_NAME_PATTERN = re.compile(
    r"\b([A-Z][a-z]+(?:\s+[A-Z][a-z]+){1,3})\b"
)
_AGE_PATTERN = re.compile(r"\b(\d{1,3})\s*(?:years?|yrs?|yo)\b", re.IGNORECASE)
_FIELD_PATTERN = re.compile(
    r"\b(age|name|dob|date of birth|address|phone|email|id|salary|designation|role)\b",
    re.IGNORECASE,
)


def chunk_text(
    text: str,
    chunk_size: int = DEFAULT_CHUNK_SIZE,
    overlap: int = DEFAULT_OVERLAP,
) -> List[Dict[str, Any]]:
    """Split document text into overlapping chunks with lightweight metadata."""
    if not text:
        return []

    normalized = _normalize_whitespace(text)
    if not normalized:
        return []

    units = _split_units(normalized)
    if not units:
        return []

    raw_chunks: List[str] = []
    current_units: List[str] = []
    current_len = 0

    for unit in units:
        unit_len = len(unit) + (1 if current_units else 0)
        if current_len + unit_len <= chunk_size or not current_units:
            current_units.append(unit)
            current_len += unit_len
            continue

        raw_chunks.append(_join_units(current_units))

        if overlap > 0:
            overlap_units: List[str] = []
            overlap_len = 0
            for prev in reversed(current_units):
                overlap_units.insert(0, prev)
                overlap_len += len(prev) + 1
                if overlap_len >= overlap:
                    break
            current_units = overlap_units
            current_len = sum(len(item) + 1 for item in current_units)
        else:
            current_units = []
            current_len = 0

        current_units.append(unit)
        current_len += len(unit) + 1

    if current_units:
        raw_chunks.append(_join_units(current_units))

    # Hard-split any chunk that still exceeds limit (tables / dense rows).
    bounded: List[str] = []
    for chunk in raw_chunks:
        if len(chunk) <= chunk_size:
            bounded.append(chunk)
            continue
        bounded.extend(_char_window_chunks(chunk, chunk_size, overlap))

    results: List[Dict[str, Any]] = []
    cursor = 0
    for index, chunk in enumerate(bounded):
        metadata = _build_chunk_metadata(chunk, index, cursor, len(chunk))
        overlap_with_prev = 0
        if index > 0 and results:
            overlap_with_prev = _overlap_length(results[-1]["text"], chunk)
        results.append(
            {
                "text": chunk,
                "metadata": metadata,
                "overlap_chars": overlap_with_prev,
            }
        )
        cursor += max(1, len(chunk) - overlap_with_prev)

    return results


def _normalize_whitespace(text: str) -> str:
    lines = []
    for line in text.splitlines():
        cleaned = re.sub(r"[ \t]+", " ", line).strip()
        if cleaned:
            lines.append(cleaned)
    return "\n".join(lines)


def _split_units(text: str) -> List[str]:
    units: List[str] = []
    for paragraph in text.split("\n"):
        paragraph = paragraph.strip()
        if not paragraph:
            continue
        if len(paragraph) <= 400:
            units.append(paragraph)
            continue
        sentences = re.split(r"(?<=[.!?])\s+", paragraph)
        for sentence in sentences:
            sentence = sentence.strip()
            if sentence:
                units.append(sentence)
    return units


def _join_units(units: List[str]) -> str:
    if not units:
        return ""
    if len(units) == 1:
        return units[0]
    # Preserve line-oriented records when units look like table rows.
    if any("\t" in unit or "|" in unit or re.search(r"\s{2,}", unit) for unit in units):
        return "\n".join(units)
    return " ".join(units)


def _char_window_chunks(text: str, chunk_size: int, overlap: int) -> List[str]:
    chunks: List[str] = []
    start = 0
    length = len(text)
    while start < length:
        end = min(length, start + chunk_size)
        chunks.append(text[start:end].strip())
        if end >= length:
            break
        start = max(0, end - overlap)
    return [chunk for chunk in chunks if chunk]


def _build_chunk_metadata(chunk: str, index: int, char_start: int, char_end: int) -> Dict[str, Any]:
    entities = list(dict.fromkeys(_NAME_PATTERN.findall(chunk)))[:12]
    fields = list(dict.fromkeys(match.group(1).lower() for match in _FIELD_PATTERN.finditer(chunk)))[:8]
    ages = _AGE_PATTERN.findall(chunk)[:6]
    return {
        "chunk_index": index,
        "char_start": char_start,
        "char_end": char_end,
        "char_length": char_end - char_start,
        "entities": entities,
        "fields": fields,
        "ages": ages,
        "has_table": bool(re.search(r"\t|\||\s{2,}.+\s{2,}", chunk)),
        "line_count": chunk.count("\n") + 1,
    }


def _overlap_length(previous: str, current: str) -> int:
    max_check = min(len(previous), len(current), 300)
    for size in range(max_check, 20, -1):
        if previous[-size:] == current[:size]:
            return size
    return 0


def metadata_to_json(metadata: Dict[str, Any]) -> str:
    return json.dumps(metadata, ensure_ascii=True)
