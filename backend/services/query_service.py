import logging
import os
import re
from typing import Tuple

import requests

from utils.query_normalizer import normalize_query

logger = logging.getLogger("query")

OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "gemma2:2b")
AI_TIMEOUT_SECONDS = 30


def refine_query_if_needed(query: str) -> Tuple[str, str]:
    normalized = normalize_query(query)
    if not normalized:
        return "", ""

    if not _looks_noisy(normalized):
        return normalized, normalized

    prompt = (
        "Correct the spelling and clarity of this query:\n\n"
        f"{query}\n\n"
        "Return only the corrected query."
    )

    try:
        response = requests.post(
            f"{OLLAMA_BASE_URL}/api/generate",
            json={
                "model": OLLAMA_MODEL,
                "prompt": prompt,
                "stream": False,
                "options": {"temperature": 0.1},
            },
            timeout=AI_TIMEOUT_SECONDS,
        )
        response.raise_for_status()
        data = response.json()
        corrected = (data.get("response") or "").strip().strip("\"'")
        if corrected:
            normalized_corrected = normalize_query(corrected)
            return normalized_corrected, corrected
    except requests.RequestException as error:
        logger.info("query_refine_failed error=%s", error)

    return normalized, normalized


def _looks_noisy(query: str) -> bool:
    tokens = query.split()
    if len(tokens) < 3:
        return False

    noisy_tokens = 0
    for token in tokens:
        if len(token) <= 2:
            noisy_tokens += 1
            continue
        if re.search(r"(.)\1{2,}", token):
            noisy_tokens += 1
            continue
        if not re.match(r"^[a-z0-9]+$", token):
            noisy_tokens += 1

    return noisy_tokens >= 2
