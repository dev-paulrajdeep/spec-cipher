"""Run a local, profile-driven corpus ingestion and snapshot promotion."""

from __future__ import annotations

import fnmatch
import hashlib
import json
import os
import tempfile
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from time import perf_counter
from typing import Any

from speccipher.domain.ingestion import (
    CanonicalChunk,
    CanonicalDocument,
    ContentUnit,
    DocumentIdentifier,
    FieldEvidence,
    IngestionFinding,
)

from .adapters import AdapterRegistry, default_registry
from .profile import IngestionProfile, RegexRule, load_profile


@dataclass(frozen=True)
class IngestionRunResult:
    run_id: str
    corpus_id: str
    status: str
    discovered_count: int
    skipped_count: int
    processed_count: int
    chunk_count: int
    duplicate_count: int
    duplicate_records: tuple[dict[str, str], ...]
    failure_count: int
    failure_details: tuple[dict[str, Any], ...]
    check_only: bool
    promoted: bool
    output_path: Path | None

    def to_dict(self) -> dict[str, Any]:
        return {
            "run_id": self.run_id,
            "corpus_id": self.corpus_id,
            "status": self.status,
            "discovered_count": self.discovered_count,
            "skipped_count": self.skipped_count,
            "processed_count": self.processed_count,
            "chunk_count": self.chunk_count,
            "duplicate_count": self.duplicate_count,
            "duplicates": list(self.duplicate_records),
            "failure_count": self.failure_count,
            "failures": list(self.failure_details),
            "check_only": self.check_only,
            "promoted": self.promoted,
            "output_path": str(self.output_path) if self.output_path is not None else None,
        }


@dataclass(frozen=True)
class _Source:
    path: Path
    relative_path: str


class IngestionRunner:
    """Execute the configured adapters without corpus-specific branches."""

    def __init__(
        self,
        profile: IngestionProfile | str | Path,
        *,
        registry: AdapterRegistry | None = None,
    ) -> None:
        self.profile = load_profile(profile) if isinstance(profile, (str, Path)) else profile
        self.registry = registry or default_registry()
        for spec in self.profile.formats.values():
            self.registry.extractor(spec.adapter)
        self.registry.chunker(self.profile.chunking.adapter)
        if self.profile.compatibility is not None:
            self.registry.projection(self.profile.compatibility.projection).validate(
                self.profile.compatibility.options
            )

    def run(self, *, check_only: bool = False) -> IngestionRunResult:
        started = perf_counter()
        started_at = _utc_now()
        profile = self.profile
        run_id = _new_run_id()
        if not profile.source_root.exists() or not profile.source_root.is_dir():
            raise FileNotFoundError(
                f"Configured source root is not a directory: {profile.source_root}"
            )
        sources, skipped_count, discovery_failures = _discover(profile)
        output_root = profile.output_root
        staging_root = output_root / ".staging"
        stage_dir = staging_root / run_id
        processed_docs: list[CanonicalDocument] = []
        chunks: list[CanonicalChunk] = []
        duplicates: list[dict[str, str]] = []
        failures: list[dict[str, Any]] = list(discovery_failures)
        fingerprints: dict[str, str] = {}

        if not check_only:
            if stage_dir.exists():
                raise FileExistsError(f"Ingestion staging run already exists: {stage_dir}")
            stage_dir.mkdir(parents=True, exist_ok=False)

        for source in sources:
            try:
                format_profile = profile.formats.get(source.path.suffix.lower())
                if format_profile is None:
                    raise ValueError(
                        f"No format adapter configured for {source.path.suffix or '<no extension>'}"
                    )
                resolved_source = source.path.resolve()
                try:
                    resolved_source.relative_to(profile.source_root.resolve())
                except ValueError:
                    raise ValueError(
                        "Source file resolves outside the configured source root."
                    ) from None
                data = _read_bounded_source(resolved_source, profile.max_file_bytes)
                if not data:
                    raise ValueError("Source file is empty")
                digest = hashlib.sha256(data).hexdigest()
                prior_path = fingerprints.get(digest)
                if prior_path is not None:
                    duplicates.append(
                        {
                            "source_path": source.relative_path,
                            "duplicate_of": prior_path,
                            "sha256": digest,
                        }
                    )
                    continue
                fingerprints[digest] = source.relative_path

                document_id = _document_id(profile.corpus_id, source.relative_path)
                asset_directory = None if check_only else stage_dir / "assets" / document_id
                if asset_directory is not None:
                    asset_directory.mkdir(parents=True, exist_ok=True)
                extracted = self.registry.extractor(format_profile.adapter).extract(
                    data,
                    source.relative_path,
                    options=format_profile.options,
                    asset_directory=asset_directory,
                )
                if not extracted.units:
                    raise ValueError("Extractor returned no content units")
                if len(extracted.units) > profile.max_content_units:
                    raise ValueError(
                        "Extractor returned more content units than configured "
                        f"max_content_units ({profile.max_content_units})"
                    )
                if not any(unit.text.strip() for unit in extracted.units):
                    raise ValueError("Extraction produced no text content")

                findings = [
                    IngestionFinding(
                        severity="warning", code=code, message=message, locator=locator
                    )
                    for code, message, locator in extracted.warnings
                ]
                content_units = tuple(
                    ContentUnit(
                        unit_id=f"{document_id}_u{index:06d}",
                        text=unit.text,
                        locator=unit.locator,
                        elements=unit.elements,
                    )
                    for index, unit in enumerate(extracted.units, start=1)
                )
                metadata, metadata_evidence, metadata_findings = _extract_fields(
                    profile.metadata_rules,
                    source,
                    content_units,
                    finding_code="required_metadata_missing",
                )
                identifiers, identifier_findings = _extract_identifiers(
                    profile.identifier_rules, source, content_units
                )
                findings.extend(metadata_findings)
                findings.extend(identifier_findings)
                document = CanonicalDocument(
                    corpus_id=profile.corpus_id,
                    document_id=document_id,
                    source_path=source.relative_path,
                    source_filename=source.path.name,
                    source_format=source.path.suffix.lower().lstrip("."),
                    media_type=format_profile.media_type,
                    content_sha256=digest,
                    size_bytes=len(data),
                    metadata=metadata,
                    metadata_evidence=metadata_evidence,
                    identifiers=identifiers,
                    content_units=content_units,
                    findings=tuple(findings),
                )
                document_chunks = _chunk_document(document, self.profile, self.registry)
                processed_docs.append(document)
                chunks.extend(document_chunks)
                validation_errors = [
                    finding for finding in document.findings if finding.severity == "error"
                ]
                if validation_errors:
                    failures.append(
                        {
                            "source_path": source.relative_path,
                            "error_class": "DocumentValidationError",
                            "message": "Required source evidence is missing.",
                            "finding_codes": [finding.code for finding in validation_errors],
                        }
                    )
            except Exception as exc:
                failures.append(
                    {
                        "source_path": source.relative_path,
                        "error_class": type(exc).__name__,
                        "message": _safe_error_message(exc, source, profile),
                    }
                )

        if not sources and not failures:
            failures.append(
                {
                    "source_path": "",
                    "error_class": "NoSourcesFound",
                    "message": "No files matched the configured source.include and source.exclude patterns.",
                }
            )

        if not check_only and profile.compatibility is not None:
            try:
                compatibility = profile.compatibility
                self.registry.projection(compatibility.projection).write(
                    stage_dir / "compatibility",
                    processed_docs,
                    chunks,
                    options=compatibility.options,
                )
            except Exception as exc:
                failures.append(
                    {
                        "source_path": "",
                        "error_class": type(exc).__name__,
                        "message": f"Compatibility projection failed: {exc}",
                    }
                )

        status = "failed" if failures else "succeeded"
        if not check_only:
            _write_jsonl(
                stage_dir / "documents.jsonl", (document.to_dict() for document in processed_docs)
            )
            _write_jsonl(stage_dir / "chunks.jsonl", (chunk.to_dict() for chunk in chunks))
            _write_jsonl(stage_dir / "duplicates.jsonl", duplicates)
            _write_jsonl(stage_dir / "failures.jsonl", failures)
            try:
                output_digests = _output_digests(stage_dir)
            except (OSError, ValueError) as exc:
                failures.append(
                    {
                        "source_path": "",
                        "error_class": type(exc).__name__,
                        "message": f"Generated output validation failed: {exc}",
                    }
                )
                status = "failed"
                output_digests = {}
                _write_jsonl(stage_dir / "failures.jsonl", failures)
            manifest = {
                "schema_version": "1.0",
                "corpus_id": profile.corpus_id,
                "run_id": run_id,
                "status": status,
                "profile_sha256": profile.profile_sha256,
                "started_at": started_at,
                "finished_at": _utc_now(),
                "counts": {
                    "discovered": len(sources) + len(discovery_failures),
                    "skipped_by_pattern": skipped_count,
                    "processed": len(processed_docs),
                    "chunks": len(chunks),
                    "duplicates": len(duplicates),
                    "failures": len(failures),
                },
                "outputs": output_digests,
                "duration_ms": round((perf_counter() - started) * 1000, 3),
            }
            _write_json(stage_dir / "manifest.json", manifest)

        promoted = False
        output_path: Path | None = None
        if not check_only and not failures:
            output_path = _promote(profile.output_root, stage_dir, run_id)
            promoted = True
        elif not check_only:
            output_path = stage_dir

        return IngestionRunResult(
            run_id=run_id,
            corpus_id=profile.corpus_id,
            status=status,
            discovered_count=len(sources) + len(discovery_failures),
            skipped_count=skipped_count,
            processed_count=len(processed_docs),
            chunk_count=len(chunks),
            duplicate_count=len(duplicates),
            duplicate_records=tuple(duplicates),
            failure_count=len(failures),
            failure_details=tuple(failures),
            check_only=check_only,
            promoted=promoted,
            output_path=output_path,
        )


def _new_run_id() -> str:
    timestamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    return f"{timestamp}-{uuid.uuid4().hex[:8]}"


def _document_id(corpus_id: str, source_path: str) -> str:
    value = hashlib.sha256(f"{corpus_id}\0{source_path}".encode()).hexdigest()[:24]
    return f"doc_{value}"


def _discover(profile: IngestionProfile) -> tuple[tuple[_Source, ...], int, list[dict[str, Any]]]:
    root = profile.source_root.resolve()
    included: list[_Source] = []
    skipped = 0
    failures: list[dict[str, Any]] = []
    for path in sorted(root.rglob("*"), key=lambda item: item.as_posix().casefold()):
        if not path.is_file():
            continue
        relative = path.relative_to(root).as_posix()
        if not any(_matches(relative, pattern) for pattern in profile.include):
            skipped += 1
            continue
        if any(_matches(relative, pattern) for pattern in profile.exclude):
            skipped += 1
            continue
        try:
            resolved = path.resolve()
            resolved.relative_to(root)
        except (OSError, ValueError):
            failures.append(
                {
                    "source_path": relative,
                    "error_class": "UnsafeSourcePath",
                    "message": "Source file resolves outside the configured source root.",
                }
            )
            continue
        included.append(_Source(path, relative))
    return tuple(included), skipped, failures


def _matches(value: str, pattern: str) -> bool:
    normalized = pattern.replace("\\", "/")
    if fnmatch.fnmatchcase(value, normalized):
        return True
    return normalized.startswith("**/") and fnmatch.fnmatchcase(value, normalized[3:])


def _rule_texts(
    rule: RegexRule, source: _Source, units: tuple[ContentUnit, ...]
) -> tuple[tuple[str, dict[str, Any]], ...]:
    if rule.source == "filename":
        return ((source.path.name, {}),)
    if rule.source == "relative_path":
        return ((source.relative_path, {}),)
    return tuple((unit.text, unit.locator) for unit in units)


def _extract_values(
    rule: RegexRule, source: _Source, units: tuple[ContentUnit, ...]
) -> tuple[tuple[str, str, dict[str, Any]], ...]:
    matcher = rule.compiled()
    found: list[tuple[str, str, dict[str, Any]]] = []
    for text, locator in _rule_texts(rule, source, units):
        for match in matcher.finditer(text):
            value = match.group(rule.group)
            if value and value.strip():
                found.append(
                    (
                        value.strip(),
                        match.group(0).strip(),
                        _match_locator(locator, text, match.start(), match.end()),
                    )
                )
            if found and not rule.multiple:
                return tuple(found[:1])
    return tuple(found if rule.multiple else found[:1])


def _match_locator(locator: dict[str, Any], text: str, start: int, end: int) -> dict[str, Any]:
    if not isinstance(locator.get("line_start"), int):
        return dict(locator)
    first_line = locator["line_start"] + text.count("\n", 0, start)
    last_position = max(start, end - 1)
    last_line = locator["line_start"] + text.count("\n", 0, last_position)
    return {**locator, "line_start": first_line, "line_end": last_line}


def _extract_fields(
    rules: tuple[RegexRule, ...],
    source: _Source,
    units: tuple[ContentUnit, ...],
    *,
    finding_code: str,
) -> tuple[dict[str, Any], dict[str, tuple[FieldEvidence, ...]], list[IngestionFinding]]:
    values: dict[str, Any] = {}
    evidence: dict[str, tuple[FieldEvidence, ...]] = {}
    findings: list[IngestionFinding] = []
    for rule in rules:
        matches = _extract_values(rule, source, units)
        values[rule.name] = (
            [item[0] for item in matches] if rule.multiple else (matches[0][0] if matches else None)
        )
        evidence[rule.name] = tuple(
            FieldEvidence(source=rule.source, value=matched_text, locator=locator)
            for _, matched_text, locator in matches
        )
        if rule.required and not matches:
            findings.append(
                IngestionFinding(
                    "error", finding_code, f"Required metadata field {rule.name!r} was not found."
                )
            )
    return values, evidence, findings


def _extract_identifiers(
    rules: tuple[RegexRule, ...], source: _Source, units: tuple[ContentUnit, ...]
) -> tuple[tuple[DocumentIdentifier, ...], list[IngestionFinding]]:
    identifiers: list[DocumentIdentifier] = []
    findings: list[IngestionFinding] = []
    for rule in rules:
        matches = _extract_values(rule, source, units)
        if rule.required and not matches:
            findings.append(
                IngestionFinding(
                    "error",
                    "required_identifier_missing",
                    f"Required identifier {rule.name!r} was not found.",
                )
            )
        identifiers.extend(
            DocumentIdentifier(
                scheme=rule.name,
                value=value,
                evidence=evidence,
                source=rule.source,
                locator=locator,
            )
            for value, evidence, locator in matches
        )
    return tuple(identifiers), findings


def _chunk_document(
    document: CanonicalDocument, profile: IngestionProfile, registry: AdapterRegistry
) -> tuple[CanonicalChunk, ...]:
    chunker = registry.chunker(profile.chunking.adapter)
    chunks: list[CanonicalChunk] = []
    ordinal = 0
    for unit in document.content_units:
        texts = chunker.split(
            unit.text,
            max_chars=profile.chunking.max_chars,
            overlap_chars=profile.chunking.overlap_chars,
        )
        for text in texts:
            ordinal += 1
            fingerprint = hashlib.sha256(
                f"{document.document_id}\0{profile.chunking.version}\0{unit.unit_id}\0{ordinal}\0{text}".encode()
            ).hexdigest()[:24]
            chunks.append(
                CanonicalChunk(
                    chunk_id=f"chunk_{fingerprint}",
                    corpus_id=document.corpus_id,
                    document_id=document.document_id,
                    unit_id=unit.unit_id,
                    ordinal=ordinal,
                    text=text,
                    locator=unit.locator,
                    chunking_version=profile.chunking.version,
                )
            )
    return tuple(chunks)


def _write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    path.write_text(payload, encoding="utf-8", newline="\n")


def _write_jsonl(path: Path, rows: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as stream:
        for row in rows:
            stream.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")


def _read_bounded_source(path: Path, max_file_bytes: int) -> bytes:
    with path.open("rb") as stream:
        data = stream.read(max_file_bytes + 1)
    if len(data) > max_file_bytes:
        raise ValueError(f"Source file exceeds configured max_file_bytes ({max_file_bytes})")
    return data


def _safe_error_message(exc: Exception, source: _Source, profile: IngestionProfile) -> str:
    message = str(exc).replace(str(source.path), source.relative_path)
    message = message.replace(str(profile.source_root), "<source_root>")
    return message.replace(str(profile.output_root), "<output_root>")


def _output_digests(stage_dir: Path) -> dict[str, dict[str, Any]]:
    result: dict[str, dict[str, Any]] = {}
    for path in sorted(stage_dir.rglob("*")):
        if path.is_symlink():
            raise ValueError(
                f"Generated output cannot contain symlinks: {path.relative_to(stage_dir)}"
            )
        if path.is_file() and path.name != "manifest.json":
            relative = path.relative_to(stage_dir).as_posix()
            result[relative] = {
                "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                "bytes": path.stat().st_size,
            }
    return result


def _promote(output_root: Path, stage_dir: Path, run_id: str) -> Path:
    runs_root = output_root / "runs"
    final_dir = runs_root / run_id
    runs_root.mkdir(parents=True, exist_ok=True)
    if final_dir.exists():
        raise FileExistsError(f"Ingestion run already exists: {final_dir}")
    os.replace(stage_dir, final_dir)
    manifest_digest = hashlib.sha256((final_dir / "manifest.json").read_bytes()).hexdigest()
    pointer = (
        json.dumps(
            {"run_id": run_id, "manifest_sha256": f"sha256:{manifest_digest}"},
            separators=(",", ":"),
            sort_keys=True,
        )
        + "\n"
    )
    temporary: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            newline="\n",
            prefix=".CURRENT.",
            suffix=".tmp",
            dir=output_root,
            delete=False,
        ) as stream:
            temporary = Path(stream.name)
            stream.write(pointer)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, output_root / "CURRENT")
        temporary = None
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
    return final_dir


def _utc_now() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")
