"""Optional projection into the existing SpecCipher standard-document schema."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from speccipher.domain.ingestion import CanonicalChunk, CanonicalDocument, ContentElement


class StandardDocumentProjection:
    """Write a conservative legacy-shaped view from generic canonical records."""

    _METADATA_FIELDS = {"title", "year", "edition", "revision", "status", "document_type"}

    def validate(self, options: dict[str, Any]) -> None:
        identifier_scheme = options.get("identifier_scheme")
        if not isinstance(identifier_scheme, str) or not identifier_scheme.strip():
            raise ValueError("standard projection requires options.identifier_scheme")
        metadata_fields = options.get("metadata_fields")
        if not isinstance(metadata_fields, dict):
            raise ValueError("standard projection options.metadata_fields must be a table")
        unknown_fields = set(metadata_fields) - self._METADATA_FIELDS
        if unknown_fields:
            raise ValueError(
                "Unsupported standard projection metadata field(s): "
                + ", ".join(sorted(unknown_fields))
            )
        if any(
            not isinstance(value, str) or not value.strip() for value in metadata_fields.values()
        ):
            raise ValueError("standard projection mappings must name fields in canonical metadata")

    def write(
        self,
        target: Path,
        documents: list[CanonicalDocument],
        chunks: list[CanonicalChunk],
        *,
        options: dict[str, Any],
    ) -> None:
        self.validate(options)
        identifier_scheme = options["identifier_scheme"]
        metadata_fields = options["metadata_fields"]

        chunks_by_document: dict[str, list[CanonicalChunk]] = {}
        for chunk in chunks:
            chunks_by_document.setdefault(chunk.document_id, []).append(chunk)
        target.mkdir(parents=True, exist_ok=True)
        documents_dir = target / "documents"
        documents_dir.mkdir(parents=True, exist_ok=True)
        all_projected_chunks: list[dict[str, Any]] = []

        for document in documents:
            page_numbers = [_page_number(unit.locator) for unit in document.content_units]
            if any(page is None for page in page_numbers):
                raise ValueError(
                    "standard projection requires content units with integer page_number locations"
                )
            identifiers = sorted(
                {item.value for item in document.identifiers if item.scheme == identifier_scheme}
            )
            standard_number = identifiers[0] if len(identifiers) == 1 else None
            projected_chunks = chunks_by_document.get(document.document_id, [])
            page_rows = []
            for index, unit in enumerate(document.content_units):
                page_number = page_numbers[index]
                assert page_number is not None
                page_chunk_ids = [
                    chunk.chunk_id for chunk in projected_chunks if chunk.locator == unit.locator
                ]
                elements = _project_elements(
                    unit.elements, document.source_filename, standard_number, page_number
                )
                page_rows.append(
                    {
                        "page_number": page_number,
                        "raw_text": unit.text,
                        "cleaned_text": unit.text,
                        "ocr_applied": False,
                        "extraction_status": (
                            "ocr_required"
                            if any(
                                finding.code == "ocr_required"
                                and (finding.locator or {}).get("page_number") == page_number
                                for finding in document.findings
                            )
                            else "text_extracted"
                        ),
                        "id": unit.unit_id,
                        "standard_id": standard_number,
                        "bbox": None,
                        "type": "page",
                        "width": None,
                        "height": None,
                        "asset_path": None,
                        "provenance": {
                            "source_file": document.source_filename,
                            "standard_id": standard_number,
                            "page_number": page_number,
                            "section_numbers": [],
                            "chunk_ids": page_chunk_ids,
                        },
                        "text_blocks": elements["text_blocks"],
                        "tables": elements["tables"],
                        "figures": elements["figures"],
                    }
                )

            metadata = {
                "standard_number": standard_number,
                "source_file": document.source_filename,
                "page_count": len(document.content_units),
                "source_path": document.source_path,
                "document_fingerprint": document.content_sha256,
                "document_id": document.document_id,
                "identity_status": "resolved" if standard_number else "unresolved",
                "recommendation_eligible": False,
                "identity_confidence": None,
                "identity_source": (
                    next(
                        (
                            item.source
                            for item in document.identifiers
                            if item.scheme == identifier_scheme
                        ),
                        None,
                    )
                    if standard_number
                    else None
                ),
            }
            for target_field, source_field in metadata_fields.items():
                value = document.metadata.get(source_field)
                if target_field == "year" and isinstance(value, str):
                    value = int(value) if value.isdecimal() else None
                metadata[target_field] = value

            legacy_chunks = []
            for chunk in projected_chunks:
                page_number = _page_number(chunk.locator)
                if page_number is None:
                    raise ValueError("standard projection requires chunk page_number locations")
                row = {
                    "chunk_id": chunk.chunk_id,
                    "standard_number": standard_number,
                    "source_file": document.source_filename,
                    "page_start": page_number,
                    "page_end": page_number,
                    "section_number": None,
                    "section_title": None,
                    "text": chunk.text,
                    "element_ids": [],
                    "source_path": document.source_path,
                    "document_fingerprint": document.content_sha256,
                    "document_id": document.document_id,
                    "title": metadata.get("title"),
                    "chunking_version": chunk.chunking_version,
                    "document_type": metadata.get("document_type"),
                    "recommendation_eligible": False,
                    "identity_status": metadata["identity_status"],
                }
                legacy_chunks.append(row)
                all_projected_chunks.append(row)

            standard_document = {
                "schema_version": "1.1",
                "metadata": metadata,
                "pages": page_rows,
                "sections": [],
                "relationships": [],
                "chunks": legacy_chunks,
                "validation": [
                    {
                        "severity": finding.severity,
                        "code": finding.code,
                        "message": finding.message,
                        "page_number": (finding.locator or {}).get("page_number"),
                    }
                    for finding in document.findings
                ],
                "raw_asset_directory": None,
            }
            _write_json(documents_dir / f"{document.document_id}.json", standard_document)

        _write_jsonl(target / "chunks.jsonl", all_projected_chunks)


def _page_number(locator: dict[str, Any]) -> int | None:
    value = locator.get("page_number")
    if isinstance(value, int) and not isinstance(value, bool) and value >= 1:
        return value
    return None


def _project_elements(
    elements: tuple[ContentElement, ...],
    source_file: str,
    standard_number: str | None,
    page_number: int,
) -> dict[str, list[dict[str, Any]]]:
    output: dict[str, list[dict[str, Any]]] = {"text_blocks": [], "tables": [], "figures": []}
    for element in elements:
        provenance = {
            "source_file": source_file,
            "standard_id": standard_number,
            "page_number": page_number,
            "section_numbers": [],
            "chunk_ids": [],
        }
        common = {
            "id": element.element_id,
            "standard_id": standard_number,
            "page_number": page_number,
            "bbox": element.locator.get("bbox"),
            "type": element.kind,
            "provenance": provenance,
        }
        if element.kind == "text":
            output["text_blocks"].append({**common, "content": element.text or ""})
        elif element.kind == "table":
            rows = element.attributes.get("rows", [])
            headers = element.attributes.get("headers", [])
            output["tables"].append(
                {
                    **common,
                    "headers": headers,
                    "rows": rows,
                    "content": element.text or "",
                }
            )
        elif element.kind in {"image", "vector_figure"}:
            output["figures"].append(
                {
                    **common,
                    "asset_path": element.attributes.get("asset_path", ""),
                    "content": element.text,
                }
            )
    return output


def _write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
    )


def _write_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    with path.open("w", encoding="utf-8", newline="\n") as stream:
        for row in rows:
            stream.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")
