from __future__ import annotations

import re

HEADING_RE = re.compile(r"^#{1,6}\s+(.+?)\s*$")


def split_sections(markdown: str) -> list[tuple[str, str]]:
    """Split markdown text at headings into (section_title, body) pairs."""
    sections: list[tuple[str, str]] = []
    current_title = "General"
    buffer: list[str] = []

    for line in markdown.splitlines():
        match = HEADING_RE.match(line.strip())
        if match:
            body = "\n".join(buffer).strip()
            if body:
                sections.append((current_title, body))
            current_title = match.group(1).strip() or "General"
            buffer.clear()
        else:
            buffer.append(line)

    tail = "\n".join(buffer).strip()
    if tail:
        sections.append((current_title, tail))
    return sections


def split_words(text: str, max_words: int = 120, overlap: int = 20) -> list[str]:
    """Cut long text into windows that share a few words at the edges."""
    if overlap >= max_words:
        raise ValueError("overlap must be smaller than max_words")
    words = text.split()
    pieces: list[str] = []
    start = 0
    while start < len(words):
        pieces.append(" ".join(words[start : start + max_words]))
        if start + max_words >= len(words):
            break
        start += max_words - overlap
    return pieces


def chunk_document(markdown: str, max_words: int = 120) -> list[tuple[str, str]]:
    """Cut markdown by headings, then into overlapping word windows."""
    if max_words <= 0:
        raise ValueError("max_words must be positive")
    overlap = 20 if max_words > 20 else max(0, max_words // 5)

    chunks: list[tuple[str, str]] = []
    for section_title, body in split_sections(markdown):
        for window in split_words(body, max_words=max_words, overlap=overlap):
            if window.strip():
                chunks.append((section_title, window))
    return chunks
