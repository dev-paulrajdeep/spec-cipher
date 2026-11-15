from __future__ import annotations

import hashlib
import json
import textwrap
from pathlib import Path
from types import SimpleNamespace

import pytest

from speccipher.cli import manage
from speccipher.domain.ingestion import CanonicalDocument
from speccipher.offline.ingestion import adapters as ingestion_adapters
from speccipher.offline.ingestion.adapters import (
    AdapterRegistry,
    ExtractedUnit,
    ExtractionResult,
    PyMuPDFAdapter,
)
from speccipher.offline.ingestion.profile import ProfileError, load_profile
from speccipher.offline.ingestion.runner import IngestionRunner


def _write_profile(
    root: Path,
    *,
    extension: str = ".txt",
    adapter: str = "utf8_text",
    max_file_bytes: int = 4096,
    required_title: bool = False,
) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    profile = root / "profile.toml"
    title_rule = (
        '{ field = "title", source = "content", pattern = "^Title: (.+)$", group = 1, required = true },'
        if required_title
        else '{ field = "title", source = "content", pattern = "^Title: (.+)$", group = 1 },'
    )
    profile.write_text(
        textwrap.dedent(
            f'''\
            version = 1

            [corpus]
            id = "test-corpus"

            [source]
            root = "input"
            include = ["**/*{extension}"]
            exclude = []

            [output]
            root = "output"

            [limits]
            max_file_bytes = {max_file_bytes}
            max_content_units = 100

            [formats."{extension}"]
            adapter = "{adapter}"
            media_type = "text/plain"

            [metadata]
            rules = [{title_rule}]

            [identifiers]
            rules = [
              {{ scheme = "document_code", source = "content", pattern = "^ID: ([A-Z]+-[0-9]+)$", group = 1 }},
            ]

            [chunking]
            adapter = "paragraph_chars"
            version = "test-v1"
            max_chars = 64
            overlap_chars = 4
            '''
        ),
        encoding="utf-8",
    )
    (root / "input").mkdir(exist_ok=True)
    return profile


def _jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


def test_profile_resolves_paths_relative_to_profile_and_accepts_custom_extensions(
    tmp_path: Path,
) -> None:
    profile_path = _write_profile(tmp_path / "profiles", extension=".md", adapter="markdown")

    profile = load_profile(profile_path)

    assert profile.source_root == tmp_path / "profiles" / "input"
    assert profile.output_root == tmp_path / "profiles" / "output"
    assert profile.formats[".md"].adapter == "markdown"
    assert profile.include == ("**/*.md",)


def test_documented_example_profile_loads_with_builtin_adapters() -> None:
    profile_path = (
        Path(__file__).resolve().parents[3] / "examples" / "ingestion" / "generic_local.toml"
    )

    runner = IngestionRunner(profile_path)

    assert runner.profile.corpus_id == "example-corpus"
    assert set(runner.profile.formats) == {".pdf", ".txt"}


@pytest.mark.parametrize(
    ("replacement", "message"),
    [
        ('root = "input"\ninclude = []', "source.include must contain at least one item"),
        ('root = "input"\ninclude = ["**/*.txt"]\nextra = true', "Unknown source key"),
    ],
)
def test_profile_rejects_invalid_source_tables(
    tmp_path: Path, replacement: str, message: str
) -> None:
    profile = _write_profile(tmp_path)
    raw = profile.read_text(encoding="utf-8")
    old = 'root = "input"\ninclude = ["**/*.txt"]\nexclude = []'
    profile.write_text(raw.replace(old, replacement), encoding="utf-8")

    with pytest.raises(ProfileError, match=message):
        load_profile(profile)


def test_profile_rejects_output_root_inside_source_root(tmp_path: Path) -> None:
    profile = _write_profile(tmp_path)
    raw = profile.read_text(encoding="utf-8").replace('root = "output"', 'root = "input/output"')
    profile.write_text(raw, encoding="utf-8")

    with pytest.raises(ProfileError, match="must not be inside source.root"):
        load_profile(profile)


def test_custom_registered_extractor_processes_an_unlisted_format(tmp_path: Path) -> None:
    profile = _write_profile(tmp_path, extension=".md", adapter="markdown")
    source = tmp_path / "input" / "guide.md"
    source.write_text("custom source", encoding="utf-8")

    class MarkdownAdapter:
        def extract(self, data, source_name, *, options, asset_directory):
            del source_name, options, asset_directory
            return ExtractionResult(
                (ExtractedUnit(data.decode(), {"line_start": 1, "line_end": 1}),)
            )

    class PassthroughChunker:
        def split(self, text, *, max_chars, overlap_chars):
            del overlap_chars
            return tuple(
                text[index : index + max_chars] for index in range(0, len(text), max_chars)
            )

    registry = AdapterRegistry()
    registry.register_extractor("markdown", MarkdownAdapter())
    registry.register_chunker("paragraph_chars", PassthroughChunker())

    result = IngestionRunner(profile, registry=registry).run()

    assert result.status == "succeeded"
    assert result.promoted is True
    document = _jsonl(result.output_path / "documents.jsonl")[0]
    assert document["source"]["format"] == "md"
    assert document["content_units"][0]["text"] == "custom source"


def test_installed_extractor_entry_point_registers_for_cli_profiles(monkeypatch) -> None:
    class PluginExtractor:
        def extract(self, data, source_name, *, options, asset_directory):
            del data, source_name, options, asset_directory
            return ExtractionResult((ExtractedUnit("plugin content", {"page_number": 1}),))

    entry = SimpleNamespace(name="plugin_format", load=lambda: PluginExtractor)
    monkeypatch.setattr(
        ingestion_adapters,
        "entry_points",
        lambda *, group: [entry] if group == "speccipher.ingestion.extractors" else [],
    )

    registry = ingestion_adapters.default_registry()

    assert isinstance(registry.extractor("plugin_format"), PluginExtractor)


def test_duplicate_hashes_are_reported_and_identifiers_are_deterministic(tmp_path: Path) -> None:
    first_root = tmp_path / "first"
    second_root = tmp_path / "second"
    first_profile = _write_profile(first_root)
    second_profile = _write_profile(second_root)
    content = "Title: A sample\nID: DOC-42\n\nBody text for ingestion."
    (first_root / "input" / "a.txt").write_text(content, encoding="utf-8")
    (first_root / "input" / "b.txt").write_text(content, encoding="utf-8")
    (second_root / "input" / "a.txt").write_text(content, encoding="utf-8")

    first = IngestionRunner(first_profile).run()
    second = IngestionRunner(second_profile).run()

    assert first.status == second.status == "succeeded"
    assert first.processed_count == 1
    assert first.duplicate_count == 1
    assert _jsonl(first.output_path / "duplicates.jsonl")[0]["duplicate_of"] == "a.txt"
    first_document = _jsonl(first.output_path / "documents.jsonl")[0]
    second_document = _jsonl(second.output_path / "documents.jsonl")[0]
    assert first_document["document_id"] == second_document["document_id"]
    assert first_document["identifiers"][0]["value"] == "DOC-42"
    assert first_document["identifiers"][0]["locator"]["line_start"] == 2
    assert first_document["metadata_evidence"]["title"][0]["value"] == "Title: A sample"
    assert (
        _jsonl(first.output_path / "chunks.jsonl")[0]["chunk_id"]
        == _jsonl(second.output_path / "chunks.jsonl")[0]["chunk_id"]
    )
    pointer = json.loads((first_root / "output" / "CURRENT").read_text(encoding="utf-8"))
    manifest_bytes = (first.output_path / "manifest.json").read_bytes()
    assert pointer["run_id"] == first.run_id
    assert pointer["manifest_sha256"] == f"sha256:{hashlib.sha256(manifest_bytes).hexdigest()}"


def test_required_metadata_error_keeps_stage_and_does_not_promote(tmp_path: Path) -> None:
    profile = _write_profile(tmp_path, required_title=True)
    (tmp_path / "input" / "missing-title.txt").write_text("Body without title.", encoding="utf-8")
    current = tmp_path / "output" / "CURRENT"
    current.parent.mkdir(parents=True)
    current.write_text("previous snapshot", encoding="utf-8")

    result = IngestionRunner(profile).run()

    assert result.status == "failed"
    assert result.failure_count == 1
    assert result.promoted is False
    assert result.output_path is not None and result.output_path.parent.name == ".staging"
    assert current.read_text(encoding="utf-8") == "previous snapshot"
    assert (
        _jsonl(result.output_path / "failures.jsonl")[0]["error_class"] == "DocumentValidationError"
    )
    assert _jsonl(result.output_path / "documents.jsonl")[0]["findings"][0]["severity"] == "error"


def test_oversized_source_is_reported_and_does_not_promote(tmp_path: Path) -> None:
    profile = _write_profile(tmp_path, max_file_bytes=8)
    (tmp_path / "input" / "large.txt").write_text("larger than eight bytes", encoding="utf-8")

    result = IngestionRunner(profile).run()

    assert result.status == "failed"
    assert result.failure_count == 1
    failure = _jsonl(result.output_path / "failures.jsonl")[0]
    assert failure["source_path"] == "large.txt"
    assert "max_file_bytes" in failure["message"]
    assert str(tmp_path) not in failure["message"]
    assert not (tmp_path / "output" / "CURRENT").exists()


def test_selected_unconfigured_format_is_reported(tmp_path: Path) -> None:
    profile = _write_profile(tmp_path)
    raw = profile.read_text(encoding="utf-8").replace(
        'include = ["**/*.txt"]', 'include = ["**/*"]'
    )
    profile.write_text(raw, encoding="utf-8")
    (tmp_path / "input" / "document.csv").write_text("a,b", encoding="utf-8")

    result = IngestionRunner(profile).run()

    assert result.status == "failed"
    assert result.failure_count == 1
    failure = _jsonl(result.output_path / "failures.jsonl")[0]
    assert failure["source_path"] == "document.csv"
    assert "No format adapter" in failure["message"]


def test_batch_continues_after_multiple_source_failures(tmp_path: Path) -> None:
    profile = _write_profile(tmp_path, max_file_bytes=4)
    (tmp_path / "input" / "first.txt").write_text("too large", encoding="utf-8")
    (tmp_path / "input" / "second.txt").write_text("also too large", encoding="utf-8")

    result = IngestionRunner(profile).run()

    assert result.status == "failed"
    assert result.discovered_count == 2
    assert result.failure_count == 2
    failures = _jsonl(result.output_path / "failures.jsonl")
    assert {row["source_path"] for row in failures} == {"first.txt", "second.txt"}


def test_check_mode_extracts_without_writing_output(tmp_path: Path) -> None:
    profile = _write_profile(tmp_path)
    (tmp_path / "input" / "sample.txt").write_text("Title: A sample", encoding="utf-8")

    result = IngestionRunner(profile).run(check_only=True)

    assert result.status == "succeeded"
    assert result.check_only is True
    assert result.output_path is None
    assert not (tmp_path / "output").exists()


def test_check_mode_reports_every_failure_without_creating_output(tmp_path: Path) -> None:
    profile = _write_profile(tmp_path, max_file_bytes=4)
    (tmp_path / "input" / "first.txt").write_text("too large", encoding="utf-8")
    (tmp_path / "input" / "second.txt").write_text("also too large", encoding="utf-8")

    result = IngestionRunner(profile).run(check_only=True)

    payload = result.to_dict()
    assert result.status == "failed"
    assert result.output_path is None
    assert {failure["source_path"] for failure in payload["failures"]} == {
        "first.txt",
        "second.txt",
    }
    assert not (tmp_path / "output").exists()


def test_pdf_adapter_extracts_pages_and_reports_sparse_text(tmp_path: Path) -> None:
    pymupdf = pytest.importorskip("pymupdf")
    pdf = pymupdf.open()
    page = pdf.new_page()
    page.insert_text((72, 72), "A generic PDF page with enough searchable text.")
    pdf.new_page()
    data = pdf.tobytes()
    pdf.close()

    extracted = PyMuPDFAdapter().extract(
        data,
        "nested/source.pdf",
        options={"extract_tables": False, "sparse_text_threshold": 20},
        asset_directory=tmp_path,
    )

    assert len(extracted.units) == 2
    assert "generic PDF" in extracted.units[0].text
    assert extracted.warnings[0][0] == "ocr_required"
    assert extracted.warnings[0][2] == {"page_number": 2}


def test_pdf_adapter_rejects_encrypted_and_corrupt_files() -> None:
    pymupdf = pytest.importorskip("pymupdf")
    pdf = pymupdf.open()
    pdf.new_page()
    encrypted = pdf.tobytes(
        encryption=pymupdf.PDF_ENCRYPT_AES_256,
        owner_pw="owner-password",
        user_pw="user-password",
    )
    pdf.close()
    adapter = PyMuPDFAdapter()

    with pytest.raises(ValueError, match="Encrypted PDF"):
        adapter.extract(encrypted, "secret.pdf", options={}, asset_directory=None)
    with pytest.raises(pymupdf.FileDataError):
        adapter.extract(b"not a pdf", "corrupt.pdf", options={}, asset_directory=None)


def test_pdf_adapter_preserves_table_elements() -> None:
    pymupdf = pytest.importorskip("pymupdf")
    pdf = pymupdf.open()
    page = pdf.new_page(width=360, height=360)
    for x in (30, 130, 230):
        page.draw_line((x, 90), (x, 150))
    for y in (90, 110, 130, 150):
        page.draw_line((30, y), (230, y))
    for point, value in [
        ((35, 105), "Grade"),
        ((135, 105), "Value"),
        ((35, 125), "A"),
        ((135, 125), "10"),
    ]:
        page.insert_text(point, value)
    data = pdf.tobytes()
    pdf.close()

    extracted = PyMuPDFAdapter().extract(
        data, "table.pdf", options={"extract_tables": True}, asset_directory=None
    )

    tables = [element for element in extracted.units[0].elements if element.kind == "table"]
    assert tables
    assert tables[0].attributes["headers"] == ["Grade", "Value"]
    assert tables[0].attributes["rows"] == [["A", "10"]]
    assert "Grade: A; Value: 10" in tables[0].text


def test_standard_projection_is_opt_in_and_keeps_recommendation_eligibility_false(
    tmp_path: Path,
) -> None:
    pymupdf = pytest.importorskip("pymupdf")
    profile = _write_profile(tmp_path, extension=".pdf", adapter="pymupdf")
    raw = profile.read_text(encoding="utf-8").replace(
        'media_type = "text/plain"', 'media_type = "application/pdf"'
    )
    profile.write_text(
        raw
        + '\n[compatibility]\nprojection = "speccipher_standard_v1"\n'
        + '[compatibility.options]\nidentifier_scheme = "document_code"\n'
        + 'metadata_fields = { title = "title" }\n',
        encoding="utf-8",
    )
    pdf = pymupdf.open()
    page = pdf.new_page()
    page.insert_text((72, 72), "Title: Example Standard\nID: STD-1\n\nScope requirements.")
    (tmp_path / "input" / "standard.pdf").write_bytes(pdf.tobytes())
    pdf.close()

    result = IngestionRunner(profile).run()

    assert result.status == "succeeded"
    generic = _jsonl(result.output_path / "documents.jsonl")[0]
    projected = json.loads(
        (
            result.output_path / "compatibility" / "documents" / f"{generic['document_id']}.json"
        ).read_text(encoding="utf-8")
    )
    assert generic["metadata"] == {"title": "Example Standard"}
    assert projected["metadata"]["standard_number"] == "STD-1"
    assert projected["metadata"]["recommendation_eligible"] is False
    assert projected["pages"][0]["page_number"] == 1


def test_domain_record_rejects_windows_path_traversal() -> None:
    with pytest.raises(ValueError, match="source_path must be relative"):
        CanonicalDocument(
            corpus_id="c",
            document_id="d",
            source_path="..\\outside.pdf",
            source_filename="outside.pdf",
            source_format="pdf",
            media_type="application/pdf",
            content_sha256="0" * 64,
            size_bytes=1,
            metadata={},
            metadata_evidence={},
            identifiers=(),
            content_units=(),
        )


def test_cli_ingest_check_does_not_load_runtime_settings(
    tmp_path: Path, monkeypatch, capsys
) -> None:
    profile = _write_profile(tmp_path)
    (tmp_path / "input" / "sample.txt").write_text("Title: Sample", encoding="utf-8")
    monkeypatch.setattr(
        manage.Settings,
        "from_env",
        classmethod(lambda cls: (_ for _ in ()).throw(AssertionError("settings must not load"))),
    )

    result = manage.main(["ingest", "--profile", str(profile), "--check"])

    output = json.loads(capsys.readouterr().out)
    assert result == 0
    assert output["check_only"] is True
    assert output["promoted"] is False
    assert output["processed_count"] == 1
