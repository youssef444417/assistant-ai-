"""
Prologic knowledge grounding service.

Retrieves the most relevant knowledge-base chunks for a client request and
builds grounded prompt context. Replaces full-document injection with targeted RAG.
"""

from __future__ import annotations

import logging
import math
import re
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Any, Iterable

from app.config import get_settings

logger = logging.getLogger(__name__)

KNOWLEDGE_EXTRACTED_DIR = Path(__file__).resolve().parent.parent / "knowledge_base" / "extracted"

KNOWLEDGE_FILE_LABELS: tuple[tuple[str, str], ...] = (
    ("company_profile.md", "COMPANY PROFILE"),
    ("offer_structure.md", "OFFER STRUCTURE"),
    ("writing_style.md", "WRITING STYLE"),
    ("methodology.md", "METHODOLOGY"),
    ("project_phases.md", "PROJECT PHASES"),
    ("pma_system.md", "PMA SYSTEM"),
)

TOP_K_CHUNKS = 10
MIN_RELEVANCE_SCORE = 0.08
MAX_CHUNK_CHARS = 900

DOMAIN_DOCUMENT_KEYWORDS: dict[str, tuple[str, ...]] = {
    "methodology.md": (
        "implementation", "methodology", "phase", "deploy", "pmp", "agile", "scrum",
        "kickoff", "meeting", "delivery", "rollout",
    ),
    "offer_structure.md": (
        "proposal", "offer", "structure", "architecture", "solution", "network",
        "security", "cost", "risk",
    ),
    "writing_style.md": (
        "summary", "writing", "tone", "executive", "consulting", "formal",
    ),
    "project_phases.md": (
        "timeline", "phase", "schedule", "milestone", "duration", "week",
    ),
    "pma_system.md": (
        "pma", "project management", "tracking", "gantt", "dashboard", "pmo",
    ),
    "company_profile.md": (
        "prologic", "company", "partner", "service", "expertise", "vendor",
    ),
}

KNOWN_VENDOR_PATTERNS: tuple[str, ...] = (
    "cisco", "fortinet", "fortigate", "aruba", "juniper", "palo alto", "microsoft",
    "vmware", "dell", "hp", "hpe", "apc", "sophos", "checkpoint", "ubiquiti",
)

GROUNDING_RULES = """
[PROLOGIC KNOWLEDGE GROUNDING — MANDATORY]

The retrieved knowledge below is your authoritative Prologic company context.
Use it together with the client request to generate the proposal.

GROUNDING RULES:
1. NEVER copy knowledge chunks verbatim into the proposal JSON.
2. DO reuse Prologic terminology, methodology, document structure, and writing style.
3. When knowledge exists, prefer company standards over generic AI wording.
4. Write as an experienced Prologic presales engineer — avoid generic ChatGPT phrasing.
5. Keep hardware, timeline, methodology, deliverables, testing, and support technically
   consistent with retrieved company knowledge and the client request.
6. If knowledge indicates preferred technologies or partners, prioritize those vendors
   unless the client request explicitly requires alternatives.

STYLE EXAMPLE:
Instead of: "We will deploy the solution."
Use: "Following Prologic's implementation methodology, the deployment will follow the
standard phases defined within the company's project framework."

VENDOR PREFERENCE:
When retrieved knowledge references mastered technologies or partners, align
recommended_hardware and technical_recommendations with those preferences where suitable.
"""

STOPWORDS = frozenset({
    "a", "an", "the", "and", "or", "for", "to", "of", "in", "on", "with", "is", "are",
    "be", "by", "at", "from", "as", "this", "that", "will", "we", "our", "client",
    "need", "needs", "required", "require", "solution", "project",
})


@dataclass(frozen=True)
class KnowledgeChunk:
    """Single searchable chunk from the Prologic knowledge base."""

    document_name: str
    document_label: str
    section_title: str
    content: str
    chunk_index: int


@dataclass
class RetrievedChunk:
    """Chunk returned by retrieval with similarity score."""

    document_name: str
    document_label: str
    section_title: str
    content: str
    similarity_score: float


@dataclass
class KnowledgeRetrievalResult:
    """Outcome of a knowledge-base search for a client request."""

    query: str
    retrieved_chunks: list[RetrievedChunk] = field(default_factory=list)
    document_names: list[str] = field(default_factory=list)
    vendor_preferences: list[str] = field(default_factory=list)
    knowledge_influenced: bool = False
    fallback_used: bool = False


def _tokenize(text: str) -> list[str]:
    tokens = re.findall(r"[a-z0-9]+", text.lower())
    return [token for token in tokens if len(token) > 2 and token not in STOPWORDS]


def _read_knowledge_file(file_path: Path) -> str | None:
    if not file_path.is_file():
        return None
    try:
        content = file_path.read_text(encoding="utf-8").strip()
    except OSError:
        return None
    return content or None


def _split_markdown_into_chunks(
    *,
    document_name: str,
    document_label: str,
    text: str,
) -> list[KnowledgeChunk]:
    """Split a markdown document into section-aware chunks."""
    chunks: list[KnowledgeChunk] = []
    current_section = document_label
    buffer: list[str] = []
    chunk_index = 0

    def flush() -> None:
        nonlocal chunk_index, buffer
        content = "\n".join(line for line in buffer if line.strip()).strip()
        if not content:
            buffer = []
            return
        if len(content) > MAX_CHUNK_CHARS:
            paragraphs = [p.strip() for p in content.split("\n\n") if p.strip()]
            part: list[str] = []
            part_len = 0
            for paragraph in paragraphs:
                if part and part_len + len(paragraph) > MAX_CHUNK_CHARS:
                    chunks.append(
                        KnowledgeChunk(
                            document_name=document_name,
                            document_label=document_label,
                            section_title=current_section,
                            content="\n\n".join(part),
                            chunk_index=chunk_index,
                        )
                    )
                    chunk_index += 1
                    part = [paragraph]
                    part_len = len(paragraph)
                else:
                    part.append(paragraph)
                    part_len += len(paragraph)
            if part:
                chunks.append(
                    KnowledgeChunk(
                        document_name=document_name,
                        document_label=document_label,
                        section_title=current_section,
                        content="\n\n".join(part),
                        chunk_index=chunk_index,
                    )
                )
                chunk_index += 1
        else:
            chunks.append(
                KnowledgeChunk(
                    document_name=document_name,
                    document_label=document_label,
                    section_title=current_section,
                    content=content,
                    chunk_index=chunk_index,
                )
            )
            chunk_index += 1
        buffer = []

    for line in text.splitlines():
        heading_match = re.match(r"^(#{1,3})\s+(.+)$", line.strip())
        if heading_match:
            flush()
            current_section = heading_match.group(2).strip()
            continue
        if line.strip().startswith("- "):
            buffer.append(line.strip()[2:].strip())
        elif line.strip():
            buffer.append(line.strip())

    flush()
    return chunks


@lru_cache(maxsize=1)
def load_knowledge_chunks() -> tuple[KnowledgeChunk, ...]:
    """Load and cache all knowledge-base chunks."""
    all_chunks: list[KnowledgeChunk] = []

    for filename, label in KNOWLEDGE_FILE_LABELS:
        file_path = KNOWLEDGE_EXTRACTED_DIR / filename
        content = _read_knowledge_file(file_path)
        if content is None:
            continue
        all_chunks.extend(
            _split_markdown_into_chunks(
                document_name=filename,
                document_label=label,
                text=content,
            )
        )

    logger.info("Knowledge grounding index built (%d chunks)", len(all_chunks))
    return tuple(all_chunks)


def clear_knowledge_grounding_cache() -> None:
    """Clear cached knowledge chunks (for tests or reload)."""
    load_knowledge_chunks.cache_clear()
    logger.info("Knowledge grounding cache cleared")


def _compute_idf(chunks: tuple[KnowledgeChunk, ...]) -> dict[str, float]:
    doc_count = len(chunks)
    doc_freq: dict[str, int] = {}

    for chunk in chunks:
        seen = set(_tokenize(chunk.content))
        for token in seen:
            doc_freq[token] = doc_freq.get(token, 0) + 1

    idf: dict[str, float] = {}
    for token, freq in doc_freq.items():
        idf[token] = math.log(1 + doc_count / (1 + freq))
    return idf


def _domain_boost(document_name: str, query_lower: str) -> float:
    keywords = DOMAIN_DOCUMENT_KEYWORDS.get(document_name, ())
    hits = sum(1 for keyword in keywords if keyword in query_lower)
    return 1.0 + (0.15 * hits)


def _score_chunk(
    query_tokens: list[str],
    query_lower: str,
    chunk: KnowledgeChunk,
    idf: dict[str, float],
) -> float:
    if not query_tokens:
        return 0.0

    chunk_tokens = _tokenize(chunk.content)
    if not chunk_tokens:
        return 0.0

    token_counts: dict[str, int] = {}
    for token in chunk_tokens:
        token_counts[token] = token_counts.get(token, 0) + 1

    score = 0.0
    for term in query_tokens:
        if term not in token_counts:
            continue
        tf = token_counts[term] / len(chunk_tokens)
        score += tf * idf.get(term, 1.0)

    if score > 0:
        score *= _domain_boost(chunk.document_name, query_lower)

    return score


def _extract_vendor_preferences(chunks: Iterable[KnowledgeChunk | RetrievedChunk]) -> list[str]:
    vendors: list[str] = []
    for chunk in chunks:
        lowered = chunk.content.lower()
        for vendor in KNOWN_VENDOR_PATTERNS:
            if vendor in lowered and vendor not in vendors:
                vendors.append(vendor.title() if " " not in vendor else vendor)
    return vendors


def _fallback_chunks(all_chunks: tuple[KnowledgeChunk, ...]) -> list[RetrievedChunk]:
    """Return baseline chunks when query retrieval is weak."""
    preferred_docs = ("offer_structure.md", "methodology.md", "writing_style.md", "project_phases.md")
    selected: list[RetrievedChunk] = []

    for doc_name in preferred_docs:
        doc_chunks = [chunk for chunk in all_chunks if chunk.document_name == doc_name]
        for chunk in doc_chunks[:2]:
            selected.append(
                RetrievedChunk(
                    document_name=chunk.document_name,
                    document_label=chunk.document_label,
                    section_title=chunk.section_title,
                    content=chunk.content,
                    similarity_score=0.05,
                )
            )
        if len(selected) >= TOP_K_CHUNKS:
            break

    return selected[:TOP_K_CHUNKS]


def retrieve_relevant_knowledge(client_request: str, *, top_k: int = TOP_K_CHUNKS) -> KnowledgeRetrievalResult:
    """
    Search the knowledge base and return the most relevant chunks for a client request.

    Pipeline:
    1. Tokenize client request
    2. Score all indexed chunks
    3. Return top-k chunks above relevance threshold (with fallback)
    """
    query = (client_request or "").strip()
    all_chunks = load_knowledge_chunks()
    result = KnowledgeRetrievalResult(query=query)

    if not all_chunks:
        result.fallback_used = True
        result.knowledge_influenced = False
        return result

    query_tokens = _tokenize(query)
    query_lower = query.lower()
    idf = _compute_idf(all_chunks)

    scored: list[tuple[float, KnowledgeChunk]] = []
    for chunk in all_chunks:
        score = _score_chunk(query_tokens, query_lower, chunk, idf)
        if score > 0:
            scored.append((score, chunk))

    scored.sort(key=lambda item: item[0], reverse=True)

    retrieved: list[RetrievedChunk] = []
    for score, chunk in scored[:top_k]:
        if score < MIN_RELEVANCE_SCORE and retrieved:
            break
        retrieved.append(
            RetrievedChunk(
                document_name=chunk.document_name,
                document_label=chunk.document_label,
                section_title=chunk.section_title,
                content=chunk.content,
                similarity_score=round(score, 4),
            )
        )

    if not retrieved:
        retrieved = _fallback_chunks(all_chunks)
        result.fallback_used = True

    result.retrieved_chunks = retrieved
    result.document_names = list(dict.fromkeys(chunk.document_name for chunk in retrieved))
    result.vendor_preferences = _extract_vendor_preferences(retrieved)
    result.knowledge_influenced = bool(retrieved)

    return result


def build_grounded_knowledge_context(retrieval: KnowledgeRetrievalResult) -> str:
    """Format retrieved chunks into prompt context with grounding rules."""
    if not retrieval.retrieved_chunks:
        return (
            f"{GROUNDING_RULES.strip()}\n\n"
            "[RETRIEVED PROLOGIC KNOWLEDGE]\n"
            "No knowledge chunks retrieved. Follow Prologic enterprise standards."
        )

    chunk_blocks: list[str] = []
    for index, chunk in enumerate(retrieval.retrieved_chunks, start=1):
        chunk_blocks.append(
            f"### Chunk {index} — {chunk.document_label} / {chunk.section_title}\n"
            f"Source: {chunk.document_name} (relevance: {chunk.similarity_score})\n"
            f"{chunk.content}"
        )

    vendor_line = ""
    if retrieval.vendor_preferences:
        vendor_line = (
            "\n\n[VENDOR PREFERENCES DETECTED IN KNOWLEDGE]\n"
            + ", ".join(retrieval.vendor_preferences)
        )

    return (
        f"{GROUNDING_RULES.strip()}\n\n"
        "[RETRIEVED PROLOGIC KNOWLEDGE — use for grounding, do not copy verbatim]\n"
        + "\n\n".join(chunk_blocks)
        + vendor_line
    )


def log_retrieval_debug(retrieval: KnowledgeRetrievalResult) -> None:
    """Log RAG retrieval details when DEBUG=true (development only)."""
    if not get_settings().DEBUG:
        return

    logger.info(
        "[RAG DEBUG] knowledge_influenced=%s fallback_used=%s documents=%s",
        retrieval.knowledge_influenced,
        retrieval.fallback_used,
        retrieval.document_names,
    )
    for chunk in retrieval.retrieved_chunks:
        preview = chunk.content[:160].replace("\n", " ")
        logger.info(
            "[RAG DEBUG] doc=%s score=%.4f section=%r preview=%s",
            chunk.document_name,
            chunk.similarity_score,
            chunk.section_title,
            preview,
        )
    if retrieval.vendor_preferences:
        logger.info("[RAG DEBUG] vendor_preferences=%s", retrieval.vendor_preferences)


def ground_proposal_generation(client_request: str) -> tuple[str, KnowledgeRetrievalResult]:
    """
    Run the full knowledge grounding pipeline for proposal generation.

    Returns:
        Tuple of (grounded knowledge prompt section, retrieval metadata).
    """
    retrieval = retrieve_relevant_knowledge(client_request)
    log_retrieval_debug(retrieval)
    context = build_grounded_knowledge_context(retrieval)
    return context, retrieval
