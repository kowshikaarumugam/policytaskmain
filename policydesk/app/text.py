from __future__ import annotations

import re

TOKEN_RE = re.compile(r"[a-z0-9]+")

STOP_WORDS = frozenset(
    {
        "a", "an", "and", "are", "as", "at", "be", "by", "can", "do", "does",
        "for", "from", "get", "how", "i", "in", "is", "it", "many", "my", "of",
        "on", "or", "the", "to", "what", "when", "where", "who", "with", "you",
        "your",
    }
)


def tokens(text: str) -> list[str]:
    """Lowercase alphanumeric tokens with common stop words removed."""
    return [
        tok
        for tok in TOKEN_RE.findall(text.lower())
        if tok not in STOP_WORDS and (len(tok) > 1 or tok.isdigit())
    ]
