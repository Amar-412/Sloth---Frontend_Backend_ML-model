import json
import logging
import os
import re
from typing import Any, Dict, List

import requests

logger = logging.getLogger("document_profile")

OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "gemma2:2b")

MAX_PROFILE_CHARS = 4000
AI_TIMEOUT_SECONDS = 120

PROFILE_SCHEMA = {
    "document_type": "",
    "summary": "",
    "topics": [],
    "purpose": "",
    "important_entities": [],
}


def generate_document_profile(content: str) -> Dict[str, Any]:
    cleaned = _clean_text(content)
    if not cleaned:
        return _normalize_profile({})

    snippet = cleaned[:MAX_PROFILE_CHARS]
    prompt = _build_profile_prompt(snippet)

    try:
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
        raw = (data.get("response") or "").strip()
        parsed = _parse_json_with_fallback(raw)
        profile = _normalize_profile(parsed)
        logger.info(
            "document_profile_generated type=%s topics=%s entities=%s",
            profile.get("document_type"),
            len(profile.get("topics", [])),
            len(profile.get("important_entities", [])),
        )
        return profile
    except requests.RequestException as error:
        logger.warning("document_profile_failed error=%s", error)
        return _normalize_profile({})
    except ValueError as error:
        logger.warning("document_profile_parse_failed error=%s", error)
        return _normalize_profile({})


def _build_profile_prompt(text: str) -> str:
    return (
        "You are an AI assistant extracting a document profile.\n"
        "Return STRICT JSON only with the schema:\n"
        "{\n"
        "  \"document_type\": \"\",\n"
        "  \"summary\": \"\",\n"
        "  \"topics\": [],\n"
        "  \"purpose\": \"\",\n"
        "  \"important_entities\": []\n"
        "}\n\n"
        "Rules:\n"
        "- Use short, plain-language values.\n"
        "- Topics and important_entities should be short phrases.\n"
        "- Do not invent facts that are not in the document.\n\n"
        "Document:\n"
        f"{text}\n\n"
        "Return JSON only."
    )


def _normalize_profile(raw: Dict[str, Any]) -> Dict[str, Any]:
    normalized: Dict[str, Any] = {}
    for key, default in PROFILE_SCHEMA.items():
        value = raw.get(key, default) if isinstance(raw, dict) else default
        if isinstance(default, list):
            if isinstance(value, list):
                items = [str(item).strip() for item in value if str(item).strip()]
                normalized[key] = _dedupe(items)[:12]
            elif value is None:
                normalized[key] = []
            else:
                normalized[key] = [str(value).strip()]
        else:
            normalized[key] = str(value).strip() if value else ""

    normalized["topics"] = normalized.get("topics", [])[:8]
    normalized["important_entities"] = normalized.get("important_entities", [])[:12]
    return normalized


def _parse_json_with_fallback(raw: str) -> Dict[str, Any]:
    if not raw:
        return {}
    try:
        parsed = json.loads(raw)
        if isinstance(parsed, dict):
            return parsed
    except json.JSONDecodeError:
        pass

    start = raw.find("{")
    end = raw.rfind("}")
    if start != -1 and end != -1 and end > start:
        snippet = raw[start:end + 1]
        try:
            parsed = json.loads(snippet)
            if isinstance(parsed, dict):
                return parsed
        except json.JSONDecodeError:
            pass

    raise ValueError("Profile JSON parse failed")


def _dedupe(items: List[str]) -> List[str]:
    seen = set()
    deduped = []
    for item in items:
        key = item.lower()
        if key in seen:
            continue
        seen.add(key)
        deduped.append(item)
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
