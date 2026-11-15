"""Validated TOML profiles for local corpus ingestion."""

from __future__ import annotations

import hashlib
import re
import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Any


class ProfileError(ValueError):
    """Raised when an ingestion profile is missing or invalid."""


@dataclass(frozen=True)
class FormatProfile:
    extension: str
    adapter: str
    media_type: str
    options: dict[str, Any]


@dataclass(frozen=True)
class RegexRule:
    name: str
    source: str
    pattern: str
    group: int | str
    multiple: bool = False
    required: bool = False

    def compiled(self) -> re.Pattern[str]:
        return re.compile(self.pattern, re.MULTILINE)


@dataclass(frozen=True)
class ChunkingProfile:
    adapter: str
    version: str
    max_chars: int
    overlap_chars: int


@dataclass(frozen=True)
class CompatibilityProfile:
    projection: str
    options: dict[str, Any]


@dataclass(frozen=True)
class IngestionProfile:
    profile_path: Path
    profile_sha256: str
    corpus_id: str
    source_root: Path
    output_root: Path
    include: tuple[str, ...]
    exclude: tuple[str, ...]
    formats: dict[str, FormatProfile]
    max_file_bytes: int
    max_content_units: int
    metadata_rules: tuple[RegexRule, ...]
    identifier_rules: tuple[RegexRule, ...]
    chunking: ChunkingProfile
    compatibility: CompatibilityProfile | None = None


_SLUG = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*\Z")
_PROFILE_KEYS = {
    "version",
    "corpus",
    "source",
    "output",
    "limits",
    "formats",
    "metadata",
    "identifiers",
    "chunking",
    "compatibility",
}


def _mapping(value: Any, label: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise ProfileError(f"{label} must be a TOML table")
    return value


def _only_keys(value: dict[str, Any], allowed: set[str], label: str) -> None:
    unknown = sorted(value.keys() - allowed)
    if unknown:
        raise ProfileError(f"Unknown {label} key(s): {', '.join(unknown)}")


def _required_string(value: Any, label: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ProfileError(f"{label} must be a non-empty string")
    return value.strip()


def _positive_int(value: Any, label: str) -> int:
    if not isinstance(value, int) or isinstance(value, bool) or value < 1:
        raise ProfileError(f"{label} must be a positive integer")
    return value


def _string_array(value: Any, label: str, *, allow_empty: bool) -> tuple[str, ...]:
    if not isinstance(value, list) or any(
        not isinstance(item, str) or not item.strip() for item in value
    ):
        raise ProfileError(f"{label} must be an array of non-empty strings")
    if not value and not allow_empty:
        raise ProfileError(f"{label} must contain at least one item")
    return tuple(item.strip() for item in value)


def _resolve_configured_path(profile_dir: Path, raw: Any, label: str) -> Path:
    value = _required_string(raw, label)
    path = Path(value).expanduser()
    return (path if path.is_absolute() else profile_dir / path).resolve()


def _parse_rules(value: Any, label: str, *, name_key: str) -> tuple[RegexRule, ...]:
    if value is None:
        return ()
    if not isinstance(value, list):
        raise ProfileError(f"{label} must be an array of TOML tables")
    rules: list[RegexRule] = []
    seen_names: set[str] = set()
    allowed = {name_key, "source", "pattern", "group", "multiple", "required"}
    for index, item in enumerate(value):
        row = _mapping(item, f"{label}[{index}]")
        _only_keys(row, allowed, f"{label}[{index}]")
        name = _required_string(row.get(name_key), f"{label}[{index}].{name_key}")
        if name in seen_names:
            raise ProfileError(f"{label} has duplicate {name_key} {name!r}")
        seen_names.add(name)
        source = _required_string(row.get("source"), f"{label}[{index}].source")
        if source not in {"content", "filename", "relative_path"}:
            raise ProfileError(
                f"{label}[{index}].source must be 'content', 'filename', or 'relative_path'"
            )
        pattern = _required_string(row.get("pattern"), f"{label}[{index}].pattern")
        group = row.get("group", 0)
        if not isinstance(group, (int, str)) or isinstance(group, bool):
            raise ProfileError(f"{label}[{index}].group must be an integer or named group")
        try:
            compiled = re.compile(pattern, re.MULTILINE)
        except re.error as exc:
            raise ProfileError(f"Invalid regex in {label}[{index}]: {exc}") from exc
        if isinstance(group, int) and not (0 <= group <= compiled.groups):
            raise ProfileError(f"{label}[{index}].group is outside the regex capture range")
        if isinstance(group, str) and group not in compiled.groupindex:
            raise ProfileError(f"{label}[{index}].group {group!r} is not a named capture")
        multiple = row.get("multiple", False)
        required = row.get("required", False)
        if not isinstance(multiple, bool) or not isinstance(required, bool):
            raise ProfileError(f"{label}[{index}].multiple and required must be booleans")
        rules.append(RegexRule(name, source, pattern, group, multiple, required))
    return tuple(rules)


def load_profile(profile_path: str | Path) -> IngestionProfile:
    """Read and validate a TOML profile; configured paths are relative to it."""
    path = Path(profile_path).expanduser().resolve()
    try:
        raw_bytes = path.read_bytes()
        data = tomllib.loads(raw_bytes.decode("utf-8"))
    except OSError as exc:
        raise ProfileError(f"Could not read ingestion profile {path}: {exc}") from exc
    except (UnicodeDecodeError, tomllib.TOMLDecodeError) as exc:
        raise ProfileError(f"Invalid TOML profile {path}: {exc}") from exc

    root = _mapping(data, "profile")
    _only_keys(root, _PROFILE_KEYS, "profile")
    if root.get("version") != 1:
        raise ProfileError("Profile version must be 1")

    corpus = _mapping(root.get("corpus"), "corpus")
    _only_keys(corpus, {"id"}, "corpus")
    corpus_id = _required_string(corpus.get("id"), "corpus.id")
    if _SLUG.fullmatch(corpus_id) is None:
        raise ProfileError(
            "corpus.id may contain only letters, digits, dot, underscore, and hyphen"
        )

    source = _mapping(root.get("source"), "source")
    _only_keys(source, {"root", "include", "exclude"}, "source")
    source_root = _resolve_configured_path(path.parent, source.get("root"), "source.root")
    include = _string_array(source.get("include"), "source.include", allow_empty=False)
    exclude = _string_array(source.get("exclude", []), "source.exclude", allow_empty=True)

    output = _mapping(root.get("output"), "output")
    _only_keys(output, {"root"}, "output")
    output_root = _resolve_configured_path(path.parent, output.get("root"), "output.root")
    try:
        output_root.relative_to(source_root)
    except ValueError:
        pass
    else:
        raise ProfileError("output.root must not be inside source.root")
    if output_root == source_root:
        raise ProfileError("output.root must differ from source.root")

    limits = _mapping(root.get("limits"), "limits")
    _only_keys(limits, {"max_file_bytes", "max_content_units"}, "limits")
    max_file_bytes = _positive_int(limits.get("max_file_bytes"), "limits.max_file_bytes")
    max_content_units = _positive_int(limits.get("max_content_units"), "limits.max_content_units")

    raw_formats = _mapping(root.get("formats"), "formats")
    if not raw_formats:
        raise ProfileError("formats must configure at least one file extension")
    formats: dict[str, FormatProfile] = {}
    for raw_extension, raw_spec in raw_formats.items():
        extension = _required_string(raw_extension, "formats key").lower()
        if (
            not extension.startswith(".")
            or extension in {".", ".."}
            or "/" in extension
            or "\\" in extension
        ):
            raise ProfileError(f"Invalid format extension: {extension!r}")
        if extension in formats:
            raise ProfileError(
                f"Duplicate format extension after case normalization: {extension!r}"
            )
        spec = _mapping(raw_spec, f"formats.{extension}")
        _only_keys(spec, {"adapter", "media_type", "options"}, f"formats.{extension}")
        adapter = _required_string(spec.get("adapter"), f"formats.{extension}.adapter")
        media_type = _required_string(spec.get("media_type"), f"formats.{extension}.media_type")
        options = _mapping(spec.get("options", {}), f"formats.{extension}.options")
        formats[extension] = FormatProfile(extension, adapter, media_type, options)

    metadata = _mapping(root.get("metadata", {}), "metadata")
    _only_keys(metadata, {"rules"}, "metadata")
    metadata_rules = _parse_rules(metadata.get("rules", []), "metadata.rules", name_key="field")
    identifiers = _mapping(root.get("identifiers", {}), "identifiers")
    _only_keys(identifiers, {"rules"}, "identifiers")
    identifier_rules = _parse_rules(
        identifiers.get("rules", []), "identifiers.rules", name_key="scheme"
    )

    chunking = _mapping(root.get("chunking"), "chunking")
    _only_keys(chunking, {"adapter", "version", "max_chars", "overlap_chars"}, "chunking")
    chunk_adapter = _required_string(chunking.get("adapter"), "chunking.adapter")
    chunk_version = _required_string(chunking.get("version"), "chunking.version")
    max_chars = _positive_int(chunking.get("max_chars"), "chunking.max_chars")
    overlap_chars = chunking.get("overlap_chars")
    if not isinstance(overlap_chars, int) or isinstance(overlap_chars, bool) or overlap_chars < 0:
        raise ProfileError("chunking.overlap_chars must be a non-negative integer")
    if overlap_chars >= max_chars:
        raise ProfileError("chunking.overlap_chars must be smaller than chunking.max_chars")

    compatibility_profile = None
    if "compatibility" in root:
        compatibility = _mapping(root["compatibility"], "compatibility")
        _only_keys(compatibility, {"projection", "options"}, "compatibility")
        projection = _required_string(compatibility.get("projection"), "compatibility.projection")
        options = _mapping(compatibility.get("options", {}), "compatibility.options")
        compatibility_profile = CompatibilityProfile(projection, options)

    return IngestionProfile(
        profile_path=path,
        profile_sha256=hashlib.sha256(raw_bytes).hexdigest(),
        corpus_id=corpus_id,
        source_root=source_root,
        output_root=output_root,
        include=include,
        exclude=exclude,
        formats=formats,
        max_file_bytes=max_file_bytes,
        max_content_units=max_content_units,
        metadata_rules=metadata_rules,
        identifier_rules=identifier_rules,
        chunking=ChunkingProfile(chunk_adapter, chunk_version, max_chars, overlap_chars),
        compatibility=compatibility_profile,
    )
