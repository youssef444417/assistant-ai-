"""Shared JSON parsing helpers for AI responses."""

from __future__ import annotations

import json
import logging
import re
from typing import Any

logger = logging.getLogger(__name__)

_FENCE_PATTERN = re.compile(
    r"```(?:json|javascript|js)?\s*\n?(.*?)\n?```",
    re.DOTALL | re.IGNORECASE,
)
_OPENING_FENCE_PATTERN = re.compile(
    r"^```(?:json|javascript|js)?\s*\n?",
    re.IGNORECASE,
)
_CLOSING_FENCE_PATTERN = re.compile(
    r"\n?```\s*$",
    re.IGNORECASE,
)


def _strip_markdown_fences(text: str) -> str:
    """Remove markdown code-fence wrappers, including unclosed opening fences."""
    cleaned = text.strip()
    cleaned = _OPENING_FENCE_PATTERN.sub("", cleaned, count=1)
    cleaned = _CLOSING_FENCE_PATTERN.sub("", cleaned, count=1)
    return cleaned.strip()


def _find_balanced_json_end(text: str, start: int) -> int:
    """Return the index of the closing bracket matching ``text[start]``."""
    opening = text[start]
    if opening not in "{[":
        return -1

    closing = "}" if opening == "{" else "]"
    depth = 0
    in_string = False
    escape = False

    for index in range(start, len(text)):
        char = text[index]

        if in_string:
            if escape:
                escape = False
            elif char == "\\":
                escape = True
            elif char == '"':
                in_string = False
            continue

        if char == '"':
            in_string = True
            continue

        if char == opening:
            depth += 1
        elif char == closing:
            depth -= 1
            if depth == 0:
                return index

    return -1


def _balanced_json_spans(text: str) -> list[tuple[int, int]]:
    spans: list[tuple[int, int]] = []
    for index, char in enumerate(text):
        if char not in "{[":
            continue
        end = _find_balanced_json_end(text, index)
        if end != -1:
            spans.append((index, end + 1))
    return spans


def _json_substring_candidates(raw_content: str) -> list[str]:
    """Build ordered candidate substrings that may contain valid JSON."""
    content = (raw_content or "").strip()
    if not content:
        return []

    candidates: list[str] = []
    seen: set[str] = set()

    def add(candidate: str) -> None:
        cleaned = candidate.strip()
        if cleaned and cleaned not in seen:
            seen.add(cleaned)
            candidates.append(cleaned)

    for match in _FENCE_PATTERN.finditer(content):
        add(match.group(1))

    stripped = _strip_markdown_fences(content)
    add(stripped)

    for variant in (content, stripped):
        for start, end in _balanced_json_spans(variant):
            add(variant[start:end])

    add(content)
    return candidates


def parse_ai_json_response(raw_content: str) -> Any:
    """
    Extract and parse the first valid JSON object or array from an AI response.

    Handles markdown code fences, leading/trailing explanations, and partial fences.
    """
    from core.exceptions import AIGenerationError

    if not raw_content or not raw_content.strip():
        logger.error("AI returned empty content while expecting JSON.")
        raise AIGenerationError("AI returned an empty response.")

    last_error: json.JSONDecodeError | None = None
    for candidate in _json_substring_candidates(raw_content):
        try:
            parsed = json.loads(candidate)
        except json.JSONDecodeError as exc:
            last_error = exc
            continue

        if isinstance(parsed, (dict, list)):
            return parsed

    logger.error(
        "Failed to parse AI JSON output. last_error=%r raw_response=%s",
        last_error,
        raw_content,
    )
    detail = "AI response did not contain valid JSON."
    if last_error is not None:
        detail = f"AI response JSON parse error: {last_error.msg} (line {last_error.lineno}, column {last_error.colno})."
    raise AIGenerationError(detail)


def extract_json_content(raw_content: str) -> str:
    """Extract JSON text from a model response that may include markdown code fences."""
    parsed = parse_ai_json_response(raw_content)
    return json.dumps(parsed)
