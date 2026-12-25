"""Split a document into passages by heading.

The local embedding model reads at most 256 tokens, so passages stay near 160 words.
Small neighbouring sections are joined and long ones are split between lines.
"""

import re
from dataclasses import dataclass

MAX_WORDS = 160


@dataclass
class Chunk:
    chunk_id: str
    source_id: str
    section: str
    page: int | None
    text: str


def _sections(document: str) -> list[tuple[str, int | None, list[str]]]:
    """Return (heading, page, lines) for each second-level heading."""
    sections: list[tuple[str, int | None, list[str]]] = []
    page = None
    for line in document.splitlines():
        marker = re.fullmatch(r"<!-- page (\d+) -->", line.strip())
        if marker:
            page = int(marker[1])
        elif line.startswith("## "):
            sections.append((line[3:].strip(), page, []))
        elif line.strip() and not line.startswith("# "):
            if not sections:
                sections.append(("Introduction", page, []))
            sections[-1][2].append(line.strip())
    return [s for s in sections if s[2]]


def _split(lines: list[str]) -> list[list[str]]:
    parts: list[list[str]] = [[]]
    size = 0
    for line in lines:
        words = line.split()
        while len(words) > MAX_WORDS:
            parts.append([" ".join(words[:MAX_WORDS])])
            words = words[MAX_WORDS:]
            size = MAX_WORDS
        if size + len(words) > MAX_WORDS:
            parts.append([])
            size = 0
        parts[-1].append(" ".join(words))
        size += len(words)
    return [p for p in parts if p]


def split_document(source_id: str, document: str) -> list[Chunk]:
    merged: list[tuple[list[str], int | None, list[str]]] = []
    size = MAX_WORDS
    for heading, page, lines in _sections(document):
        for part in _split(lines):
            words = sum(len(line.split()) for line in part) + len(heading.split())
            if size + words > MAX_WORDS:
                merged.append(([heading], page, []))
                size = 0
            elif heading not in merged[-1][0]:
                merged[-1][0].append(heading)
            body = merged[-1][2]
            if f"{heading}:" not in body:
                body.append(f"{heading}:")
            body.extend(part)
            size += words
    return [
        Chunk(f"{source_id}#{i}", source_id, ", ".join(headings), page, "\n".join(lines))
        for i, (headings, page, lines) in enumerate(merged, 1)
    ]
