"""Format-neutral immutable records produced by offline ingestion."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import PurePosixPath, PureWindowsPath
from typing import Any

_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")


@dataclass(frozen=True)
class FieldEvidence:
    """Evidence for one metadata value extracted from a source."""

    source: str
    value: str
    locator: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {"source": self.source, "value": self.value, "locator": dict(self.locator)}


@dataclass(frozen=True)
class DocumentIdentifier:
    """An optional identifier with its configured scheme and source evidence."""

    scheme: str
    value: str
    evidence: str
    source: str
    locator: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "scheme": self.scheme,
            "value": self.value,
            "evidence": self.evidence,
            "source": self.source,
            "locator": dict(self.locator),
        }


@dataclass(frozen=True)
class ContentElement:
    """A located content element such as a PDF text block, table, or figure."""

    element_id: str
    kind: str
    text: str | None
    locator: dict[str, Any] = field(default_factory=dict)
    attributes: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "element_id": self.element_id,
            "kind": self.kind,
            "text": self.text,
            "locator": dict(self.locator),
            "attributes": dict(self.attributes),
        }


@dataclass(frozen=True)
class ContentUnit:
    """A located piece of source content (a page for the initial adapters)."""

    unit_id: str
    text: str
    locator: dict[str, Any]
    elements: tuple[ContentElement, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "unit_id": self.unit_id,
            "text": self.text,
            "locator": dict(self.locator),
            "elements": [element.to_dict() for element in self.elements],
        }


@dataclass(frozen=True)
class IngestionFinding:
    """A validation or extraction finding attached to a document or run."""

    severity: str
    code: str
    message: str
    locator: dict[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "severity": self.severity,
            "code": self.code,
            "message": self.message,
            "locator": dict(self.locator) if self.locator is not None else None,
        }


@dataclass(frozen=True)
class CanonicalDocument:
    """Generic canonical document record independent of a business domain."""

    corpus_id: str
    document_id: str
    source_path: str
    source_filename: str
    source_format: str
    media_type: str
    content_sha256: str
    size_bytes: int
    metadata: dict[str, Any]
    metadata_evidence: dict[str, tuple[FieldEvidence, ...]]
    identifiers: tuple[DocumentIdentifier, ...]
    content_units: tuple[ContentUnit, ...]
    findings: tuple[IngestionFinding, ...] = ()
    schema_version: str = "1.0"

    def __post_init__(self) -> None:
        for name, value in (
            ("corpus_id", self.corpus_id),
            ("document_id", self.document_id),
            ("source_path", self.source_path),
            ("source_filename", self.source_filename),
            ("source_format", self.source_format),
            ("media_type", self.media_type),
        ):
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{name} must be a non-empty string")
        posix_path = PurePosixPath(self.source_path)
        windows_path = PureWindowsPath(self.source_path)
        if (
            posix_path.is_absolute()
            or windows_path.is_absolute()
            or windows_path.drive
            or "\\" in self.source_path
            or ".." in posix_path.parts
        ):
            raise ValueError("source_path must be relative and remain inside the source root")
        if _SHA256_RE.fullmatch(self.content_sha256) is None:
            raise ValueError("content_sha256 must be a lowercase SHA-256 digest")
        if (
            not isinstance(self.size_bytes, int)
            or isinstance(self.size_bytes, bool)
            or self.size_bytes < 0
        ):
            raise ValueError("size_bytes must be a non-negative integer")
        if not self.content_units:
            raise ValueError("canonical documents must contain at least one content unit")

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "corpus_id": self.corpus_id,
            "document_id": self.document_id,
            "source": {
                "path": self.source_path,
                "filename": self.source_filename,
                "format": self.source_format,
                "media_type": self.media_type,
                "sha256": self.content_sha256,
                "size_bytes": self.size_bytes,
            },
            "metadata": self.metadata,
            "metadata_evidence": {
                key: [evidence.to_dict() for evidence in evidence_rows]
                for key, evidence_rows in self.metadata_evidence.items()
            },
            "identifiers": [identifier.to_dict() for identifier in self.identifiers],
            "content_units": [unit.to_dict() for unit in self.content_units],
            "findings": [finding.to_dict() for finding in self.findings],
        }


@dataclass(frozen=True)
class CanonicalChunk:
    """A deterministic retrieval-ready text span with format-neutral location."""

    chunk_id: str
    corpus_id: str
    document_id: str
    unit_id: str
    ordinal: int
    text: str
    locator: dict[str, Any]
    chunking_version: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": "1.0",
            "chunk_id": self.chunk_id,
            "corpus_id": self.corpus_id,
            "document_id": self.document_id,
            "unit_id": self.unit_id,
            "ordinal": self.ordinal,
            "text": self.text,
            "locator": dict(self.locator),
            "chunking_version": self.chunking_version,
        }
