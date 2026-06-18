import os
import re
from typing import Any, Dict

import requests

MAX_CONTEXT_CHARS = 5000
OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "gemma2:2b")


def _truncate(text: str, limit: int = MAX_CONTEXT_CHARS) -> str:
    if len(text) <= limit:
        return text
    return text[:limit]


def _summary_from_text(text: str, mode: str) -> str:
    snippet = _truncate(text, 1200).strip()
    if not snippet:
        return "No additional details were found in the document."

    if mode == "simple":
        return _shorten_to_sentences(_first_sentence(snippet) or snippet, max_sentences=2)

    if mode == "medium":
        return f"Summary: {_first_sentence(snippet) or snippet}"

    overview = _first_sentence(snippet) or "Summary based on the document."
    key_points = _extract_key_points(snippet)
    key_points_block = "\n".join(f"- {item}" for item in key_points) if key_points else "- Key points are summarized below."
    return f"Summary: {overview}\n{key_points_block}"


def _classify_question(question: str) -> str:
    lower = (question or "").lower()
    if not lower.strip():
        return "simple"

    complex_triggers = (
        "summarize",
        "summary",
        "analyze",
        "analysis",
        "insight",
        "insights",
        "observations",
        "overview",
        "report",
        "findings",
        "evaluate",
        "compare",
        "trends",
        "patterns",
    )
    medium_triggers = (
        "list",
        "enumerate",
        "explain",
        "how",
        "why",
        "steps",
        "process",
        "describe",
        "outline",
        "key points",
        "highlights",
    )

    if any(token in lower for token in complex_triggers):
        return "complex"
    if any(token in lower for token in medium_triggers):
        return "medium"

    word_count = len(re.findall(r"\w+", lower))
    if word_count <= 8:
        return "simple"
    if word_count <= 16:
        return "medium"
    return "complex"


def _first_sentence(text: str, limit: int = 160) -> str:
    cleaned = re.sub(r"\s+", " ", text).strip()
    if not cleaned:
        return ""

    match = re.split(r"(?<=[.!?])\s+", cleaned, maxsplit=1)
    sentence = match[0] if match else cleaned
    if len(sentence) > limit:
        return sentence[: limit - 3].rstrip() + "..."
    return sentence


def _shorten_to_sentences(text: str, max_sentences: int = 2, max_chars: int = 220) -> str:
    cleaned = re.sub(r"\s+", " ", text).strip()
    if not cleaned:
        return ""

    sentences = re.split(r"(?<=[.!?])\s+", cleaned)
    if len(sentences) > max_sentences:
        cleaned = " ".join(sentences[:max_sentences]).strip()

    if len(cleaned) > max_chars and "." not in cleaned and "?" not in cleaned:
        return cleaned[: max_chars - 3].rstrip() + "..."

    return cleaned


def _extract_key_points(text: str, limit: int = 4) -> list[str]:
    items = []
    for line in text.split("\n"):
        match = re.match(r"^\s*([-*+]|\d+[.)])\s+(.*)", line)
        if match:
            item = match.group(2).strip()
            if item:
                items.append(item)
        if len(items) >= limit:
            break

    if items:
        return items[:limit]

    sentences = re.split(r"(?<=[.!?])\s+", re.sub(r"\s+", " ", text).strip())
    return [sentence for sentence in sentences if sentence][:limit]


def _normalize_response(text: str, mode: str) -> str:
    if not text:
        return ""

    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    lines = [line.rstrip() for line in normalized.split("\n")]

    while lines and not lines[0].strip():
        lines.pop(0)
    while lines and not lines[-1].strip():
        lines.pop()

    cleaned_lines = []
    blank_count = 0
    for line in lines:
        if not line.strip():
            blank_count += 1
            if blank_count <= 1:
                cleaned_lines.append("")
            continue
        blank_count = 0
        cleaned_lines.append(line)

    result = "\n".join(cleaned_lines).strip()
    if not result:
        return ""

    if mode == "simple":
        stripped_lines = []
        for line in cleaned_lines:
            cleaned_line = line.strip()
            if not cleaned_line:
                continue
            if cleaned_line.startswith("#"):
                continue
            cleaned_line = re.sub(r"^[-*+]\s+", "", cleaned_line)
            cleaned_line = re.sub(r"^\d+[.)]\s+", "", cleaned_line)
            stripped_lines.append(cleaned_line)

        flattened = " ".join(stripped_lines).strip()
        return _shorten_to_sentences(flattened, max_sentences=2)

    if mode == "medium":
        return result

    return result


def _format_guidance(mode: str) -> str:
    if mode == "simple":
        return "- For simple questions, respond in 1-2 sentences."
    if mode == "complex":
        return (
            "- For detailed requests, use sections like Overview, Key Findings, "
            "Important Data, Insights, Observations."
        )
    return "- For medium questions, respond concisely with a short paragraph or bullets if helpful."


def _intent_guidance(intent: str) -> str:
    if intent == "procedural_guidance":
        return (
            "- Provide step-by-step guidance with Objective, Requirements, Step-by-Step Instructions, "
            "Expected Result, Common Mistakes, Tips."
        )
    if intent == "follow_up_procedural":
        return (
            "- Continue the prior guidance with deeper, more detailed steps and explanations. "
            "Use Objective, Requirements, Step-by-Step Instructions, Expected Result, Common Mistakes, Tips."
        )
    if intent == "troubleshooting":
        return "- Provide troubleshooting steps, likely causes, and verification checks."
    if intent == "summary":
        return "- Provide a clear summary with key takeaways and important figures."
    if intent == "comparison":
        return "- Compare the items side by side with similarities and differences."
    if intent == "definition":
        return "- Define the term briefly, then add a short context sentence."
    if intent == "follow_up":
        return "- Expand on the previous answer with more depth and avoid repeating verbatim."
    if intent == "explanation":
        return "- Explain the concept clearly and include the why when helpful."
    if intent == "entity_lookup":
        return (
            "- This is an entity-specific lookup. Answer using ONLY the retrieved document context. "
            "- Quote the exact value (age, name, date, etc.) when present. "
            "- If the entity or attribute is not in context, say 'Not found in document'."
        )
    return ""


def generate_response(
    context: str,
    question: str,
    conversation_context: str = "",
    document_profile: str = "",
    intent: str = "",
    last_response: str = "",
) -> str:
    cleaned_context = (context or "").strip()
    cleaned_profile = (document_profile or "").strip()
    if not cleaned_context and not cleaned_profile:
        return "Not found in document"

    context_block = _truncate(cleaned_context) if cleaned_context else ""
    profile_block = _truncate(cleaned_profile, limit=1200) if cleaned_profile else ""
    question_text = question.strip()
    mode = _classify_question(question_text)
    format_guidance = _format_guidance(mode)
    intent_guidance = _intent_guidance(intent)
    prompt_parts = [
        "You are an intelligent AI document analyst and mentor.",
        "",
        "You have semantic document understanding, retrieved context, and previous conversation memory.",
        "Use all of these to answer naturally, clearly, and conversationally.",
        "",
        "DO NOT mention internal processing, previous conversation, or document context.",
        "",
        "Rules:",
        "- Automatically fix minor spelling mistakes in the question.",
        "- Answer clearly and directly.",
        "- Keep response concise for simple questions.",
        "- Use structured formatting only if needed.",
        format_guidance,
        "- For detailed summaries, synthesize information, explain relationships, and mention key figures.",
        "- If the document is educational or procedural, provide steps when appropriate.",
        "- If you infer typical steps, say 'Typically' or 'Commonly' to distinguish inference.",
        "- Avoid repeating the previous answer verbatim; expand or add new details when asked to follow up.",
        "- Avoid robotic phrasing or raw extraction.",
        "- Do not hallucinate.",
        "- If answer is not found, say 'Not found in document'.",
        "",
        "Previous conversation:",
        conversation_context,
        "",
    ]

    if intent_guidance:
        insert_at = prompt_parts.index(format_guidance) + 1
        prompt_parts.insert(insert_at, intent_guidance)

    if last_response:
        prompt_parts.extend([
            "Previous answer:",
            last_response,
            "",
        ])

    prompt_parts.extend([
        "Document profile:",
        profile_block,
        "",
        "Document context:",
        context_block,
        "",
        "Question:",
        question_text,
        "",
        "Answer:",
    ])

    prompt = "\n".join(part for part in prompt_parts if part != "")

    try:
        response = requests.post(
            f"{OLLAMA_BASE_URL}/api/generate",
            json={
                "model": OLLAMA_MODEL,
                "prompt": prompt,
                "stream": False,
            },
            timeout=120,
        )
        response.raise_for_status()
        data: Dict[str, Any] = response.json()
        answer = _normalize_response(data.get("response", ""), mode)
        if answer:
            return answer
    except requests.RequestException as error:
        return f"AI service unavailable: {error}"

    return _summary_from_text(context, mode)
