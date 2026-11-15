"""Configurable, deterministic generic chunking adapters."""

from __future__ import annotations

import re


class ParagraphCharChunker:
    """Pack paragraphs up to a character bound while retaining configured overlap."""

    def split(self, text: str, *, max_chars: int, overlap_chars: int) -> tuple[str, ...]:
        if max_chars < 1 or overlap_chars < 0 or overlap_chars >= max_chars:
            raise ValueError("Invalid character chunk limits")
        paragraphs = [part.strip() for part in re.split(r"\n\s*\n", text) if part.strip()]
        units: list[str] = []
        for paragraph in paragraphs:
            if len(paragraph) <= max_chars:
                units.append(paragraph)
                continue
            sentences = [
                part.strip() for part in re.split(r"(?<=[.!?])\s+", paragraph) if part.strip()
            ]
            if len(sentences) > 1:
                current = ""
                for sentence in sentences:
                    if len(sentence) > max_chars:
                        if current:
                            units.append(current)
                            current = ""
                        units.extend(
                            sentence[index : index + max_chars].strip()
                            for index in range(0, len(sentence), max_chars)
                        )
                    elif current and len(current) + 1 + len(sentence) > max_chars:
                        units.append(current)
                        current = sentence
                    else:
                        current = f"{current} {sentence}".strip()
                if current:
                    units.append(current)
            else:
                units.extend(
                    paragraph[index : index + max_chars].strip()
                    for index in range(0, len(paragraph), max_chars)
                )

        chunks: list[str] = []
        current = ""
        for unit in units:
            candidate = unit if not current else f"{current}\n\n{unit}"
            if current and len(candidate) > max_chars:
                chunks.append(current)
                overlap = current[-overlap_chars:].strip() if overlap_chars else ""
                if overlap:
                    boundary = overlap.find(" ")
                    overlap = overlap[boundary + 1 :] if boundary >= 0 else overlap
                current = overlap
                candidate = unit if not current else f"{current}\n\n{unit}"
            if len(candidate) > max_chars:
                current = unit
            else:
                current = candidate
        if current:
            chunks.append(current)
        return tuple(chunk.strip() for chunk in chunks if chunk.strip())
