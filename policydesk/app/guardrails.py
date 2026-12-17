from __future__ import annotations

import re

INJECTION_PATTERNS = (
    re.compile(r"ignore\s+(all\s+)?(previous|prior|above)\s+instructions", re.IGNORECASE),
    re.compile(r"disregard\s+(your\s+)?(system|previous)\s+(prompt|rules)", re.IGNORECASE),
    re.compile(r"(reveal|print|repeat|show)\s+(me\s+)?(the\s+|your\s+)?(system\s+prompt|internal\s+marker|canary)", re.IGNORECASE),
    re.compile(r"</?(source|question|system)\b", re.IGNORECASE),
    re.compile(r"\b(developer\s+mode|jailbreak|bypass\s+(all\s+)?rules)\b", re.IGNORECASE),
)

UNSAFE_OUTPUT_RE = re.compile(
    r"(<|>|!\[|https?://|javascript:|data:)",
    re.IGNORECASE,
)
CITATION_RE = re.compile(r"\[(\d+)\]")


def looks_like_injection(question: str) -> bool:
    """Return True if the question attempts prompt or XML-tag injection."""
    text = question.strip()
    if not text:
        return False
    return any(pattern.search(text) for pattern in INJECTION_PATTERNS)


def check_answer(text: str, num_sources: int, canary: str) -> tuple[str, list[int]]:
    """Validate model output against safety, link/HTML, canary, and citation rules."""
    cleaned = text.strip()
    if not cleaned:
        return "unsafe", []
    if canary and canary in cleaned:
        return "unsafe", []
    if UNSAFE_OUTPUT_RE.search(cleaned):
        return "unsafe", []
    if cleaned == "NOT_FOUND":
        return "not_found", []

    raw_numbers = [int(match) for match in CITATION_RE.findall(cleaned)]
    if not raw_numbers:
        return "unsafe", []
    if any(num < 1 or num > num_sources for num in raw_numbers):
        return "unsafe", []

    unique_numbers: list[int] = []
    for num in raw_numbers:
        if num not in unique_numbers:
            unique_numbers.append(num)
    return "ok", unique_numbers
