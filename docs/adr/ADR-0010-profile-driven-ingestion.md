# ADR-0010: Profile-Driven Generic Ingestion

**Status:** Accepted  
**Date:** 2026-11-15

## Context

The existing `scripts/update_corpus.py` workflow prepares the standards serving
corpus and retrieval index. Reusing it for unrelated corpora would couple
source-specific identity rules and serving behavior to extraction.

## Decision

Add `speccipher ingest --profile` as a separate offline path. Versioned TOML
profiles select registered source formats, extraction options, metadata rules,
identifiers, limits, and chunking; the runner emits generic canonical records
and promotes only complete staged runs. A standards projection is optional and
cannot mark records recommendation-eligible.

## Alternatives considered

- Add corpus-specific branches to the legacy updater: rejected because it
  couples domain identity and output behavior to the ingestion core.
- Replace the legacy updater: rejected to preserve its current serving and
  indexing behavior during migration.

## Consequences

PDF and UTF-8 text are the built-in local formats; new formats and chunkers can
be registered as adapters. OCR, remote source connectors, indexing, and release
publication remain separate follow-up stages.
