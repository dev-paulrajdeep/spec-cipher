"""Registered local extractors used by the generic ingestion runner."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from importlib.metadata import entry_points
from pathlib import Path
from typing import Any, Protocol

from speccipher.domain.ingestion import ContentElement


@dataclass(frozen=True)
class ExtractedUnit:
    text: str
    locator: dict[str, Any]
    elements: tuple[ContentElement, ...] = ()


@dataclass(frozen=True)
class ExtractionResult:
    units: tuple[ExtractedUnit, ...]
    warnings: tuple[tuple[str, str, dict[str, Any] | None], ...] = ()


class ExtractorAdapter(Protocol):
    def extract(
        self,
        data: bytes,
        source_name: str,
        *,
        options: dict[str, Any],
        asset_directory: Path | None,
    ) -> ExtractionResult: ...


class ChunkerAdapter(Protocol):
    def split(self, text: str, *, max_chars: int, overlap_chars: int) -> tuple[str, ...]: ...


class ProjectionAdapter(Protocol):
    def validate(self, options: dict[str, Any]) -> None: ...

    def write(
        self,
        target: Path,
        documents: list[Any],
        chunks: list[Any],
        *,
        options: dict[str, Any],
    ) -> None: ...


class AdapterRegistry:
    """Adapter registry; profiles can select registered IDs but cannot import code."""

    def __init__(self) -> None:
        self._extractors: dict[str, ExtractorAdapter] = {}
        self._chunkers: dict[str, ChunkerAdapter] = {}
        self._projections: dict[str, ProjectionAdapter] = {}

    def register_extractor(self, adapter_id: str, adapter: ExtractorAdapter) -> None:
        if not adapter_id or adapter_id in self._extractors:
            raise ValueError(f"Extractor adapter ID is empty or already registered: {adapter_id!r}")
        if isinstance(adapter, type) or not callable(getattr(adapter, "extract", None)):
            raise TypeError("Extractor adapter must provide extract()")
        self._extractors[adapter_id] = adapter

    def register_chunker(self, adapter_id: str, adapter: ChunkerAdapter) -> None:
        if not adapter_id or adapter_id in self._chunkers:
            raise ValueError(f"Chunker adapter ID is empty or already registered: {adapter_id!r}")
        if isinstance(adapter, type) or not callable(getattr(adapter, "split", None)):
            raise TypeError("Chunker adapter must provide split()")
        self._chunkers[adapter_id] = adapter

    def register_projection(self, adapter_id: str, adapter: ProjectionAdapter) -> None:
        if not adapter_id or adapter_id in self._projections:
            raise ValueError(
                f"Projection adapter ID is empty or already registered: {adapter_id!r}"
            )
        if (
            isinstance(adapter, type)
            or not callable(getattr(adapter, "validate", None))
            or not callable(getattr(adapter, "write", None))
        ):
            raise TypeError("Projection adapter must provide validate() and write()")
        self._projections[adapter_id] = adapter

    def extractor(self, adapter_id: str) -> ExtractorAdapter:
        try:
            return self._extractors[adapter_id]
        except KeyError as exc:
            raise ValueError(f"No extractor adapter is registered as {adapter_id!r}") from exc

    def chunker(self, adapter_id: str) -> ChunkerAdapter:
        try:
            return self._chunkers[adapter_id]
        except KeyError as exc:
            raise ValueError(f"No chunker adapter is registered as {adapter_id!r}") from exc

    def projection(self, adapter_id: str) -> ProjectionAdapter:
        try:
            return self._projections[adapter_id]
        except KeyError as exc:
            raise ValueError(f"No projection adapter is registered as {adapter_id!r}") from exc


class PyMuPDFAdapter:
    """Extract page text and layout elements without domain-specific metadata."""

    def extract(
        self,
        data: bytes,
        source_name: str,
        *,
        options: dict[str, Any],
        asset_directory: Path | None,
    ) -> ExtractionResult:
        del asset_directory
        import pymupdf

        extraction_mode = options.get("extraction_mode", "text")
        if extraction_mode not in {"text", "html", "xml", "xhtml"}:
            raise ValueError("PDF extraction_mode must be one of text, html, xml, or xhtml")
        sparse_threshold = options.get("sparse_text_threshold", 20)
        if (
            not isinstance(sparse_threshold, int)
            or isinstance(sparse_threshold, bool)
            or sparse_threshold < 0
        ):
            raise ValueError("PDF sparse_text_threshold must be a non-negative integer")
        extract_tables = options.get("extract_tables", True)
        if not isinstance(extract_tables, bool):
            raise ValueError("PDF extract_tables must be a boolean")

        units: list[ExtractedUnit] = []
        warnings: list[tuple[str, str, dict[str, Any] | None]] = []
        with pymupdf.open(stream=data, filetype="pdf") as document:
            if document.needs_pass:
                raise ValueError(
                    "Encrypted PDF requires a password; password-based ingestion is not configured"
                )
            if document.page_count < 1:
                raise ValueError("PDF contains no pages")
            for page_index in range(document.page_count):
                page = document.load_page(page_index)
                page_number = page_index + 1
                locator = {"page_number": page_number}
                page_text = page.get_text(extraction_mode)
                if not isinstance(page_text, str):
                    raise ValueError(f"PDF extraction mode {extraction_mode!r} did not return text")
                elements: list[ContentElement] = []
                text_blocks = page.get_text("blocks", sort=True)
                for block_index, block in enumerate(text_blocks, start=1):
                    if block[6] != 0:
                        continue
                    x0, y0, x1, y1, block_text, _, _ = block
                    block_text = block_text.strip()
                    if not block_text:
                        continue
                    elements.append(
                        ContentElement(
                            element_id=_element_id(source_name, page_number, "text", block_index),
                            kind="text",
                            text=block_text,
                            locator={
                                **locator,
                                "bbox": _bbox((x0, y0, x1, y1)),
                            },
                        )
                    )
                if extract_tables:
                    find_tables = getattr(page, "find_tables", None)
                    if find_tables is not None:
                        table_elements: list[ContentElement] = []
                        try:
                            for table_index, table in enumerate(find_tables().tables, start=1):
                                rows = tuple(
                                    tuple("" if cell is None else str(cell).strip() for cell in row)
                                    for row in table.extract()
                                )
                                if not rows:
                                    continue
                                headers = tuple(
                                    "" if value is None else str(value).strip()
                                    for value in (table.header.names or ())
                                )
                                if headers and rows:
                                    retained_columns = tuple(
                                        index
                                        for index, header in enumerate(headers)
                                        if header
                                        or any(index < len(row) and row[index] for row in rows)
                                    )
                                    if retained_columns and len(retained_columns) != len(headers):
                                        headers = tuple(
                                            headers[index] for index in retained_columns
                                        )
                                        rows = tuple(
                                            tuple(
                                                row[index]
                                                for index in retained_columns
                                                if index < len(row)
                                            )
                                            for row in rows
                                        )
                                if not any(headers) and rows:
                                    headers, rows = rows[0], rows[1:]
                                elif not table.header.external and rows and rows[0] == headers:
                                    rows = rows[1:]
                                table_elements.append(
                                    ContentElement(
                                        element_id=_element_id(
                                            source_name, page_number, "table", table_index
                                        ),
                                        kind="table",
                                        text=_table_text(headers, rows),
                                        locator={**locator, "bbox": _bbox(table.bbox)},
                                        attributes={
                                            "headers": list(headers),
                                            "rows": [list(row) for row in rows],
                                        },
                                    )
                                )
                        except Exception as exc:
                            warnings.append(
                                (
                                    "table_detection_failed",
                                    f"Table detection failed; page text was retained ({type(exc).__name__}).",
                                    locator,
                                )
                            )
                        else:
                            elements.extend(table_elements)
                units.append(ExtractedUnit(page_text, locator, tuple(elements)))
                if len(page_text.strip()) < sparse_threshold:
                    warnings.append(
                        (
                            "ocr_required",
                            "Page has sparse extracted text; no OCR provider is configured.",
                            locator,
                        )
                    )
        return ExtractionResult(tuple(units), tuple(warnings))


class UTF8TextAdapter:
    """Decode a configured text source as one located content unit."""

    def extract(
        self,
        data: bytes,
        source_name: str,
        *,
        options: dict[str, Any],
        asset_directory: Path | None,
    ) -> ExtractionResult:
        del source_name, asset_directory
        encoding = options.get("encoding", "utf-8")
        errors = options.get("errors", "strict")
        if not isinstance(encoding, str) or not encoding:
            raise ValueError("text adapter option 'encoding' must be a non-empty string")
        if errors not in {"strict", "replace"}:
            raise ValueError("text adapter option 'errors' must be 'strict' or 'replace'")
        text = data.decode(encoding, errors=errors).replace("\r\n", "\n").replace("\r", "\n")
        line_count = len(text.splitlines()) or 1
        return ExtractionResult((ExtractedUnit(text, {"line_start": 1, "line_end": line_count}),))


def default_registry() -> AdapterRegistry:
    """Return built-ins plus installed adapter plugins registered by entry point."""
    from .chunking import ParagraphCharChunker
    from .standard_projection import StandardDocumentProjection

    registry = AdapterRegistry()
    registry.register_extractor("pymupdf", PyMuPDFAdapter())
    registry.register_extractor("utf8_text", UTF8TextAdapter())
    registry.register_chunker("paragraph_chars", ParagraphCharChunker())
    registry.register_projection("speccipher_standard_v1", StandardDocumentProjection())
    _register_plugins("speccipher.ingestion.extractors", registry.register_extractor)
    _register_plugins("speccipher.ingestion.chunkers", registry.register_chunker)
    _register_plugins("speccipher.ingestion.projections", registry.register_projection)
    return registry


def _register_plugins(group: str, register: Any) -> None:
    methods = {
        "speccipher.ingestion.extractors": "extract",
        "speccipher.ingestion.chunkers": "split",
        "speccipher.ingestion.projections": "write",
    }
    method = methods[group]
    for entry_point in sorted(entry_points(group=group), key=lambda item: item.name):
        exported = entry_point.load()
        if isinstance(exported, type) or not callable(getattr(exported, method, None)):
            adapter = exported()
        else:
            adapter = exported
        register(entry_point.name, adapter)


def _bbox(value: Any) -> dict[str, float] | None:
    if not isinstance(value, (tuple, list)) or len(value) != 4:
        return None
    return {
        key: float(coordinate)
        for key, coordinate in zip(("x0", "y0", "x1", "y1"), value, strict=True)
    }


def _element_id(source_name: str, page_number: int, kind: str, ordinal: int) -> str:
    identity = f"{source_name}\0{page_number}\0{kind}\0{ordinal}".encode()
    return f"el_{hashlib.sha256(identity).hexdigest()[:24]}"


def _table_text(headers: tuple[str, ...], rows: tuple[tuple[str, ...], ...]) -> str:
    labels = headers or tuple(
        f"Column {index + 1}" for index in range(max((len(row) for row in rows), default=0))
    )
    lines = ["Table: " + " | ".join(labels)] if labels else ["Table"]
    for row in rows:
        values = [
            f"{labels[index] if index < len(labels) else f'Column {index + 1}'}: {value}"
            for index, value in enumerate(row)
        ]
        lines.append("; ".join(values))
    return "\n".join(lines)
