# Corpus layer

The corpus layer turns **arbitrary technical/standards PDFs** into deterministic,
retrieval-ready data. It deliberately stops before embeddings, vector search,
ranking, applicability decisions, serving, or graph storage.

This pipeline is **general-purpose**. Indian Standards (IS) are one current use
case, not an architectural special case. The same flow accepts ISO, IEC, ASTM,
company specifications, and engineering manuals without Python changes per
document.

## Source vs generated vs runtime

| Layer | Location | Role |
| --- | --- | --- |
| SOURCE DATA | Profile-selected local directory; the legacy workflow uses `officialBIS/` | User-supplied sources only. Never generated, never committed. |
| GENERATED ARTIFACTS | `corpus/data/documents/`, `corpus.chunks.jsonl`, `manifest.json`, `retrieval-index/` | Produced only by `scripts/update_corpus.py`. |
| GENERIC SNAPSHOTS | Profile-selected output root with `runs/`, `.staging/`, and `CURRENT` | Produced only by `speccipher ingest --profile ...`; independent of the serving release. |
| LEGACY DEMO DATA | `corpus/data/IS_Codes_for_Industrial_Pumps_Engineer_Checklist.json` | Historical checklist for demo serving when no authentic source-derived corpus exists. Not an official PDF extraction. |
| RUNTIME STATE | Flask process | Loads the persisted FAISS bundle. **Does not parse PDFs.** |

## Profile-driven local ingestion

For a text-only review of local `officialBIS/` PDFs, see the
[BIS source register and readiness checks](docs/reports/2026-12-13-bis-readiness.md).

Use the profile-driven command when the corpus is not the existing standards
corpus, or when you want ingestion output without building retrieval indexes.
It accepts configured local formats and writes generic canonical document and
chunk records. The built-in adapters support PDF and UTF-8 text; profiles choose
the file patterns, extraction options, metadata and identifier rules, safety
limits, chunker, and output root.

Copy [the example profile](examples/ingestion/generic_local.toml) and create its
`input/` directory. Paths in the profile are relative to the profile file.
Inspect a run without writing output:

```powershell
.\.venv\Scripts\python.exe -m speccipher.cli.manage ingest --profile examples\ingestion\generic_local.toml --check
```

Run ingestion and write an isolated snapshot:

```powershell
.\.venv\Scripts\python.exe -m speccipher.cli.manage ingest --profile examples\ingestion\generic_local.toml
```

Successful runs are promoted under `output/runs/<run-id>/` and atomically
selected by `output/CURRENT`. Failed runs retain their report and partial
artifacts under `output/.staging/<run-id>/`; they do not change `CURRENT`.
Identical file bytes are recorded in `duplicates.jsonl`. Any extraction or
required-evidence error blocks promotion. Check mode runs validation and
extraction without writing staged files or assets.

Each successful or failed run contains `documents.jsonl`, `chunks.jsonl`,
`duplicates.jsonl`, `failures.jsonl`, and `manifest.json`. Canonical document
records keep relative source paths, content hashes, configurable metadata with
evidence, identifiers with evidence, located content units, and findings.
Chunk records retain their document and unit IDs, locations, and configured
chunking version. Run IDs vary, while document and chunk IDs are deterministic
for the same profile identity, relative source path, and extracted content.

PDF profiles require the optional PyMuPDF build extra, installed with
`python -m pip install -e ".[build]"`. The built-in PDF adapter extracts page
text and detected tables. Sparse pages are reported as requiring OCR; this
command does not run OCR. It does not build embeddings, a search index, a
catalog, or a serving release.

Additional formats and chunkers can be installed as Python entry points in the
`speccipher.ingestion.extractors` and `speccipher.ingestion.chunkers` groups.
Each entry point must export an adapter object or a no-argument factory. A
profile selects its registered ID in the matching format table's `adapter`
field or `chunking.adapter`. Application code can also supply an
`AdapterRegistry` directly. Projection adapters use the
`speccipher.ingestion.projections` group. The optional
`speccipher_standard_v1` projection requires an explicit identifier scheme and
metadata field mapping; generic ingestion never assigns standard identity or
recommendation eligibility on its own.

For example, an installed adapter package can register a Markdown extractor in
its `pyproject.toml`:

```toml
[project.entry-points."speccipher.ingestion.extractors"]
markdown = "my_package.adapters:MarkdownAdapter"
```

The TOML profile then selects `adapter = "markdown"` for the `.md` format.

This path is separate from the existing standards-specific update workflow
below. `scripts/update_corpus.py` continues to build the legacy standard corpus
and retrieval index.

## Adding a PDF to the standards corpus

1. Place the PDF in `officialBIS/` (nested folders are fine).
2. Run:

```powershell
.\.venv\Scripts\python.exe scripts\update_corpus.py
```

3. Verify the update summary (discovered / processed / duplicates / unresolved /
   failed / chunks / vectors).
4. Start the application.

Optional check mode:

```powershell
.\.venv\Scripts\python.exe scripts\update_corpus.py --check
```

Useful flags: `--source`, `--output`, `--device`, `--allow-cpu-fallback`, `--force`.

## Legacy standards updater flow

```text
LOCAL PDF DIRECTORY
        ↓
PDF discovery (recursive, PDF-only, path-safe, deterministic)
        ↓
document validation (size/pages/encryption)
        ↓
PDF text extraction (PyMuPDF)
        ↓
conservative metadata + document identity
        ↓
structure-aware chunking (section → paragraph → controlled split)
        ↓
canonical document JSON + JSONL chunks
        ↓
BGE-M3 embeddings (normalized) → FAISS IndexFlatIP
        ↓
manifest / provenance / corpus fingerprint
```

## Identity resolution (conservative)

`corpus.update.identity.DocumentIdentity` resolves **document-level** identity:

- filename identity
- PDF metadata title
- single clear header identifier

Supported number families include IS/SP, ISO, IEC, EN, BS, ASTM, and
conservative structured ids. Unknown fields stay `null`.

Rules:

- Mentions of other document numbers inside a PDF are **references**, not new
  corpus documents.
- Catalog/list PDFs that only mention many numbers are rejected.
- Unresolved but ingestible PDFs (for example an engineering manual with no
  number) may be stored with `document_number=null` and a fingerprint-based
  `document_id`. They cannot become recommendations.
- Different content sharing the same document number is a conflict, never a
  silent merge.
- Identical bytes are treated as duplicates.

## Chunk JSONL schema

One line = one retrieval chunk. Field ordering is sorted for determinism.

```json
{
  "chunk_id": "...",
  "chunking_version": "1.1",
  "document_fingerprint": "...",
  "document_id": "...",
  "page_end": 1,
  "page_start": 1,
  "section_number": "... or null",
  "section_title": "... or null",
  "source_file": "...",
  "source_path": "relative/path.pdf",
  "standard_number": "... or null",
  "text": "...",
  "title": "... or null"
}
```

`standard_number` is the generic document/standard number field (IS, ISO, etc.,
or `null`). Absolute developer machine paths are never persisted.

## Chunking strategy

`DocumentChunker` is structure-aware:

1. Detect numbered sections / annexes / appendices.
2. Chunk within a section.
3. Split oversized sections at paragraph, then sentence boundaries.
4. Apply small controlled overlap only when packing units.

Same inputs + same chunking version ⇒ same JSONL.

## OCR

PyMuPDF is the normal PDF path. Pages with fewer than 20 extracted text
characters are routed only when a caller supplies an `OCRPageProvider`.
If no provider is configured, the page is kept and an `uncertain` validation
issue records that OCR is required. Image-only PDFs are reported as failures
with remediation; the pipeline does not pretend OCR ran.

## Legacy canonical record

The profile-driven path emits generic `CanonicalDocument` and `CanonicalChunk`
records. The legacy standards updater emits `StandardDocument` records with
`schema_version`, `metadata`, `pages`, `sections`, `relationships`, `chunks`,
`validation`, and optional `raw_asset_directory`.

## Manifest

The standards updater's `corpus/data/manifest.json` records schema, ingestion,
and chunking versions, source directory identity, document and chunk counts,
fingerprints, unresolved and failed documents, and embedding/index identity
after rebuild. Startup can detect stale indexes when fingerprints diverge.

## Historical demo checklist

The checked-in checklist JSON is **legacy/demo data**. It is never overwritten
by `update_corpus.py`. When authentic source-derived `corpus.chunks.jsonl` is
absent, runtime may fall back to that checklist for demonstration only.

## Tests

Corpus update tests use **synthetic fixture PDFs only**. Production code does
not hard-code fixture identities. Profile-driven ingestion tests cover custom
formats, deterministic generic IDs, failure staging, and PDF extraction. Run:

```powershell
.\.venv\Scripts\python.exe -m pytest tests --disable-warnings --maxfail=1 -p no:cacheprovider
```
