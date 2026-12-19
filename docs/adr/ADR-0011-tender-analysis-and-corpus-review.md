# ADR 0011 — Tender analysis and corpus review

- Tender uploads need physical page provenance and the same recommendation rules as single requirements.
- Apply a multipart limit at the tender endpoint so small JSON endpoints retain their existing request limits.
- Run bounded, page-aware extraction with the existing PDF adapter library. Report pages without text and defer OCR and job queues.
- Normalize explicit BIS references during release assembly so legacy canonical files can be reused. Keep generic links when their targets exist in the projected catalog.
- Report editorial quality as unassessed until edition coverage, extraction and relevance have been evaluated separately from release integrity.
