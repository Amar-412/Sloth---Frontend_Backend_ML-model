import json
import logging
from datetime import datetime, timezone
from typing import Any, Dict, List, Tuple

from sqlalchemy.orm import Session

from models import File as StoredFile
from services.graph_retrieval import retrieve_graph_context
from services.retrieval_service import retrieve_relevant_chunks
from services.structured_analysis_service import (
    CHUNK_CHAR_LIMIT,
    MAX_TOTAL_CHARS,
    MODEL_INPUT_CHARS,
    _build_metadata,
    _call_ollama,
    _chunk_text,
    _clean_text,
    _merge_outputs,
    _normalize_output,
    _parse_json_with_repair,
    _trim_for_model,
)

logger = logging.getLogger("analysis_pipeline")

ANALYSIS_RETRIEVAL_QUERIES = [
    "executive summary document overview purpose key findings",
    "extracted data records tables structured fields values metrics",
    "inconsistencies errors conflicting values impossible data",
    "missing information incomplete tables unknown fields gaps",
    "entities relationships dependencies graph connections",
    "recommendations inferences assumptions confidence risks",
]

REPORT_SCHEMA: Dict[str, Any] = {
    "executive_summary": "",
    "document_overview": "",
    "key_findings": [],
    "extracted_data": [],
    "detected_inconsistencies": [],
    "missing_information": [],
    "ai_inferences": [],
    "recommendations": [],
    "confidence_assessment": [],
    "appendix": {},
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


def run_analysis_pipeline(stored_file: StoredFile, db: Session) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    content = stored_file.content or ""
    cleaned, warnings = _clean_text(content)
    if not cleaned:
        empty = _normalize_report(
            {
                "executive_summary": "No extractable text was found in the document.",
                "document_overview": "The uploaded file did not contain readable text.",
                "summary": "No extractable text was found.",
                "issues_detected": ["No extractable text was found."],
                "detected_inconsistencies": ["No extractable text was found."],
            }
        )
        metadata = _build_pipeline_metadata(0, True, warnings, 0, 0, 0, 0)
        return empty, metadata

    truncated = False
    source_length = len(cleaned)
    if len(cleaned) > MAX_TOTAL_CHARS:
        cleaned = cleaned[:MAX_TOTAL_CHARS]
        warnings.append("content_truncated")
        truncated = True

    hybrid_context, graph_hits, chunk_hits = _build_hybrid_context(
        stored_file.id,
        stored_file.graph_data,
        db,
    )

    profile_context = _build_document_profile_context(stored_file)
    context_prefix = _compose_context_prefix(hybrid_context, profile_context)

    working_text, trimmed = _trim_for_model(cleaned)
    if trimmed:
        warnings.append("content_trimmed_for_model")

    chunks = _chunk_text(working_text, CHUNK_CHAR_LIMIT)
    chunk_outputs: List[Dict[str, Any]] = []

    for index, chunk in enumerate(chunks, start=1):
        prompt = _build_pipeline_prompt(context_prefix, chunk, index, len(chunks))
        raw = _call_ollama(prompt)
        parsed = _parse_json_with_repair(raw)
        chunk_outputs.append(_normalize_report(parsed))

    if len(chunk_outputs) == 1:
        merged = chunk_outputs[0]
    else:
        merged = _merge_report_outputs(chunk_outputs)

    gap_prompt = _build_gap_detection_prompt(context_prefix, merged)
    gap_raw = _call_ollama(gap_prompt)
    gap_output = _normalize_report(_parse_json_with_repair(gap_raw))
    final_output = _merge_report_outputs([merged, gap_output])
    final_output = _normalize_report(final_output)

    metadata = _build_pipeline_metadata(
        len(chunks),
        truncated,
        warnings,
        source_length,
        len(working_text),
        graph_hits,
        chunk_hits,
    )
    logger.info(
        "analysis_pipeline_complete file_id=%s chunks=%s graph_hits=%s retrieval_hits=%s",
        stored_file.id,
        len(chunks),
        graph_hits,
        chunk_hits,
    )
    return final_output, metadata


def _build_pipeline_metadata(
    chunk_count: int,
    truncated: bool,
    warnings: List[str],
    source_length: int,
    processed_length: int,
    graph_hits: int,
    retrieval_hits: int,
) -> Dict[str, Any]:
    metadata = _build_metadata(chunk_count, truncated, warnings, source_length, processed_length)
    metadata.update(
        {
            "pipeline": "hybrid_rag_structured",
            "graph_context_hits": graph_hits,
            "retrieval_hits": retrieval_hits,
            "version_label": None,
        }
    )
    return metadata


def _build_hybrid_context(file_id: int, graph_data: str | None, db: Session) -> Tuple[str, int, int]:
    graph_sections: List[str] = []
    chunk_sections: List[str] = []
    seen_chunks: set[str] = set()
    graph_hits = 0
    retrieval_hits = 0

    for query in ANALYSIS_RETRIEVAL_QUERIES:
        graph_context = retrieve_graph_context(query, graph_data, max_relations=5)
        if graph_context:
            graph_hits += 1
            graph_sections.append(f"[Graph context: {query}]\n{graph_context}")

        retrieved = retrieve_relevant_chunks(query, file_id, db, top_k=4, intent="summary")
        for item in retrieved:
            chunk = (item.get("chunk") or "").strip()
            if not chunk or chunk in seen_chunks:
                continue
            seen_chunks.add(chunk)
            retrieval_hits += 1
            preview = chunk if len(chunk) <= 900 else chunk[:897].rstrip() + "..."
            chunk_sections.append(preview)

    sections = []
    if graph_sections:
        sections.append("=== GRAPH RAG CONTEXT ===\n" + "\n\n".join(graph_sections))
    if chunk_sections:
        sections.append("=== SEMANTIC RETRIEVAL CONTEXT ===\n" + "\n\n".join(chunk_sections))

    return "\n\n".join(sections).strip(), graph_hits, retrieval_hits


def _build_document_profile_context(stored_file: StoredFile) -> str:
    parts: List[str] = []
    if stored_file.document_summary:
        parts.append(f"Summary: {stored_file.document_summary}")
    if stored_file.document_type:
        parts.append(f"Type: {stored_file.document_type}")
    if stored_file.document_purpose:
        parts.append(f"Purpose: {stored_file.document_purpose}")
    if stored_file.document_topics:
        parts.append(f"Topics: {stored_file.document_topics}")
    if stored_file.document_entities:
        parts.append(f"Entities: {stored_file.document_entities}")
    return "\n".join(parts).strip()


def _compose_context_prefix(hybrid_context: str, profile_context: str) -> str:
    sections = []
    if profile_context:
        sections.append("=== DOCUMENT PROFILE ===\n" + profile_context)
    if hybrid_context:
        sections.append(hybrid_context)
    return "\n\n".join(sections).strip()


def _build_pipeline_prompt(context_prefix: str, chunk: str, part: int, total: int) -> str:
    schema_json = json.dumps(REPORT_SCHEMA, ensure_ascii=True, indent=2)
    return (
        "You are Sloth's production document analysis engine.\n"
        "Reprocess the document using hybrid retrieval context (graph + semantic) and produce "
        "a structured analysis artifact — not a casual summary.\n\n"
        "Pipeline stages to reflect in output:\n"
        "1) Extraction 2) Cleaning & normalization 3) LLM analysis 4) Gap detection "
        "5) Missing information identification 6) Inference & structuring 7) Final artifact\n\n"
        "Rules:\n"
        "- Use ONLY facts supported by the document and provided context.\n"
        "- Detect incomplete tables, inconsistent values, and missing fields.\n"
        "- Mark uncertain inferences explicitly in ai_inferences and confidence_assessment.\n"
        "- Populate executive_summary, document_overview, key_findings, extracted_data, "
        "detected_inconsistencies, missing_information, ai_inferences, recommendations, "
        "confidence_assessment, and appendix.\n"
        "- Mirror legacy fields (summary, records, issues_detected, assumptions_made, confidence_notes).\n"
        "- Output STRICT JSON ONLY matching this schema:\n"
        f"{schema_json}\n\n"
        f"Hybrid retrieval context:\n{context_prefix or 'No retrieval context available.'}\n\n"
        f"Document chunk {part} of {total}:\n{chunk}\n\n"
        "Return JSON only."
    )


def _build_gap_detection_prompt(context_prefix: str, existing: Dict[str, Any]) -> str:
    schema_json = json.dumps(REPORT_SCHEMA, ensure_ascii=True, indent=2)
    existing_json = json.dumps(existing, ensure_ascii=True)
    return (
        "You are performing gap detection and missing-information identification on a structured "
        "document analysis artifact.\n"
        "Review the existing analysis against the hybrid retrieval context and document evidence.\n"
        "Add newly detected inconsistencies, missing fields, inferences, and recommendations.\n"
        "Do NOT remove valid existing findings. Merge and enrich.\n"
        "Return STRICT JSON ONLY matching this schema:\n"
        f"{schema_json}\n\n"
        f"Hybrid retrieval context:\n{context_prefix or 'No retrieval context available.'}\n\n"
        f"Existing analysis JSON:\n{existing_json}\n\n"
        "Return JSON only."
    )


def _merge_report_outputs(outputs: List[Dict[str, Any]]) -> Dict[str, Any]:
    if not outputs:
        return _normalize_report({})
    if len(outputs) == 1:
        return outputs[0]

    merged = outputs[0]
    for output in outputs[1:]:
        prompt = (
            "Merge these structured document analysis outputs into one comprehensive report.\n"
            "Deduplicate findings, preserve the strongest evidence-backed values, and enrich "
            "missing_information, detected_inconsistencies, and recommendations.\n"
            "Return STRICT JSON ONLY matching the same schema.\n\n"
            f"Existing JSON:\n{json.dumps(merged, ensure_ascii=True)}\n\n"
            f"Incoming JSON:\n{json.dumps(output, ensure_ascii=True)}\n\n"
            "Return JSON only."
        )
        raw = _call_ollama(prompt)
        merged = _normalize_report(_parse_json_with_repair(raw))
    return merged


def _normalize_report(output: Dict[str, Any]) -> Dict[str, Any]:
    base = _normalize_output(output if isinstance(output, dict) else {})
    normalized: Dict[str, Any] = {}

    for key, default in REPORT_SCHEMA.items():
        value = output.get(key, default) if isinstance(output, dict) else default
        if isinstance(default, list):
            normalized[key] = _normalize_string_list(value)
        elif isinstance(default, dict):
            normalized[key] = value if isinstance(value, dict) else {}
        else:
            normalized[key] = value if value is not None else default

    normalized["records"] = base.get("records", [])
    normalized["extracted_data"] = normalized["extracted_data"] or normalized["records"]
    normalized["entities"] = base.get("entities", [])
    normalized["issues_detected"] = base.get("issues_detected", [])
    normalized["detected_inconsistencies"] = normalized["detected_inconsistencies"] or normalized["issues_detected"]
    normalized["normalizations_applied"] = base.get("normalizations_applied", [])
    normalized["assumptions_made"] = base.get("assumptions_made", [])
    normalized["ai_inferences"] = normalized["ai_inferences"] or normalized["assumptions_made"]
    normalized["confidence_notes"] = base.get("confidence_notes", [])
    normalized["confidence_assessment"] = normalized["confidence_assessment"] or normalized["confidence_notes"]

    if not normalized["executive_summary"]:
        normalized["executive_summary"] = base.get("summary", "")
    if not normalized["document_overview"]:
        title = base.get("document_title") or "Document"
        doc_type = base.get("document_type") or "unknown"
        normalized["document_overview"] = f"{title} ({doc_type})"
    if not normalized["summary"]:
        normalized["summary"] = normalized["executive_summary"] or base.get("summary", "")

    if not normalized["key_findings"] and normalized["issues_detected"]:
        normalized["key_findings"] = list(normalized["issues_detected"])[:5]

    if not normalized["appendix"]:
        normalized["appendix"] = {
            "entities": normalized["entities"],
            "normalizations_applied": normalized["normalizations_applied"],
            "records": normalized["records"],
        }

    return normalized


def _normalize_string_list(value: Any) -> List[str]:
    if not isinstance(value, list):
        if value in (None, ""):
            return []
        return [str(value).strip()]
    cleaned = []
    for item in value:
        if item is None:
            continue
        text = str(item).strip()
        if text:
            cleaned.append(text)
    return cleaned


def build_analysis_content_preview(analysis: Dict[str, Any]) -> str:
    sections = [
        ("Executive Summary", analysis.get("executive_summary") or analysis.get("summary") or ""),
        ("Document Overview", analysis.get("document_overview") or ""),
    ]
    lines = []
    for title, body in sections:
        if body:
            lines.append(f"{title}\n{body}")
    return "\n\n".join(lines).strip()


def stamp_metadata_version(metadata: Dict[str, Any], version: int) -> Dict[str, Any]:
    stamped = dict(metadata or {})
    stamped["version"] = version
    stamped["version_label"] = f"v{version}"
    stamped["analyzed_at"] = stamped.get("analyzed_at") or datetime.now(timezone.utc).isoformat()
    return stamped
