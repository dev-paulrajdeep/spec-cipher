# Corpus release operations

SpecCipher treats a release directory as immutable after publication. Staged releases live under `data/staging/<release_id>/`; published releases live under `data/releases/<release_id>/`. `data/releases/CURRENT` contains the release ID and SHA-256 digest of `release.json`, and is replaced atomically after verification. Legacy one-line pointers remain readable during migration; the publisher writes the digest-bearing format.

Use the project virtual environment from the repository root:

```powershell
\.venv\Scripts\python.exe -m speccipher.cli.manage release verify data\releases\CURRENT
\.venv\Scripts\python.exe -m speccipher.cli.manage release verify data\releases\<release_id>
\.venv\Scripts\python.exe -m speccipher.cli.manage release publish <release_id>
\.venv\Scripts\python.exe -m speccipher.cli.manage release rollback <previous_release_id>
```

`publish` expects a fully built release in `data/staging/<release_id>/`. It verifies the schema, payload SHA-256 digests, catalog and FTS integrity, chunk provenance, and FAISS dimension/count before atomically moving the directory and updating `CURRENT`. Staging and releases must be on the same filesystem. A release ID cannot be published over an existing release.

`rollback` verifies the selected release and changes only `CURRENT`; it does not modify release contents. Keep older release directories available until rollback is no longer needed.

The repository includes a builder for canonical documents, but not a single source-PDF-to-release command. `scripts/update_corpus.py` performs PDF ingestion separately; `scripts/build_release.py` reads `corpus/data/documents/*.json`, builds the catalog, FTS index, embeddings, manifest, and quality report, then publishes the release. It accepts `--release-id`, `--batch-size`, and `--device`; it does not accept input or output directory arguments. It may download BGE-M3 when the model is not cached. The configured release must contain every payload listed in the release manifest, including `QUALITY.json`.

```powershell
\.venv\Scripts\python.exe scripts\build_release.py --release-id <release_id> --batch-size 8 --device cpu
```

An existing staging directory is preserved and causes the builder to fail. Use a new release ID or inspect and remove staged data manually. An existing published release is returned unchanged; publication never overwrites it. Multipart source groups still require explicit volume layouts and operator overrides through the canonical-record projection workflow; the current one-command builder does not yet accept those declarations.

## Building the SQLite catalog

The offline `speccipher.offline.indexing.fts_build.build_catalog_payloads` function and `speccipher catalog` command build `catalog.sqlite` and ordered `chunks.jsonl` from already-extracted records. They do not discover or parse PDFs. Pass document, source-file, and chunk records with explicit IDs and page metadata; records with missing document/source links or inconsistent physical-to-absolute page mapping are rejected. The destinations must not exist.

```python
from speccipher.offline.indexing.fts_build import build_catalog_payloads

build_catalog_payloads(
    "data/staging/<release_id>/catalog.sqlite",
    "data/staging/<release_id>/chunks.jsonl",
    documents=documents,
    source_files=source_files,
    chunks=chunks,
    relationships=relationships,
    scope_texts=scope_texts,
)
```

The CLI accepts a JSON object with `documents`, `source_files`, and `chunks` arrays, plus optional `relationships`, `scope_texts`, `operator_overrides`, and `missing_volumes` arrays:

```powershell
.\.venv\Scripts\speccipher.exe catalog <release_id> catalog-records.json
```

The builder creates the catalog and FTS5 schema consumed by the read-only serving repository, checks SQLite and FTS integrity, and atomically creates each destination. Unresolved document and chunk identities remain SQL `NULL`; the schema also preserves identity status, operator audit evidence, and declared missing-volume page ranges.

The offline projection helper converts already extracted canonical document records without reading PDFs. Its `volume_layouts`, `operator_overrides`, and `missing_volumes` arguments must be explicit evidence keyed by source path or publication identity:

```python
from speccipher.offline.assembly.records import records_from_canonical_documents

catalog_records = records_from_canonical_documents(
    canonical_documents,
    # Every member of a multipart group declares the same logical ID and
    # its absolute page range; matching standard numbers alone are insufficient.
    volume_layouts=volume_layouts,
    operator_overrides=operator_overrides,
    missing_volumes=missing_volumes,
)
```

The returned mapping has the arrays accepted by `speccipher catalog`. Multipart groups require declared page ranges plus one shared `logical_document_id`; no order is inferred from filenames, and declared gaps do not create synthetic chunks. This projection is not a source-PDF ingestion command; PDF discovery and extraction remain the responsibility of `scripts/update_corpus.py`.

## Writing the staged manifest

Build the dense payloads first from the staged `chunks.jsonl`. The command uses the configured embedding model and keeps model loading inside the offline CLI process:

```powershell
.\.venv\Scripts\speccipher.exe index <release_id>
```

After all five payloads exist, write the checksummed manifest with the CLI or `speccipher.offline.publishing.manifest.write_release_manifest`. It reads document and chunk counts from the catalog, checks vector count against `chunk_ids.json`, records hashes and byte sizes, and refuses to replace an existing manifest. The release verifier still checks the actual FAISS index dimension, type, and vector count before publication.

```powershell
.\.venv\Scripts\speccipher.exe manifest <release_id> `
  --embedding-model BAAI/bge-m3 `
  --embedding-revision main `
  --chunking-version 2.0 `
  --git-sha <source-commit>
```

```python
from speccipher.offline.publishing.manifest import write_release_manifest

write_release_manifest(
    "data/staging/<release_id>",
    embedding_model="BAAI/bge-m3",
    embedding_revision="main",
    git_sha="<source-commit>",
    chunking_version="2.0",
)
```
