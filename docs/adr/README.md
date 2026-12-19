# Architectural Decision Records (ADRs)

This directory documents the key architectural decisions shaping **SpecCipher 2.0**. Each record outlines the architectural context, decision rationale, rejected alternatives, and operational consequences.

---

## Index of Decisions

| ADR | Title | Status | Scope | Summary |
| --- | --- | --- | --- | --- |
| **[ADR-0001](ADR-0001-modular-monolith.md)** | Modular Monolith under `src/speccipher` | Accepted | System Architecture | Established a 7-layer modular monolith structure with machine-enforced directional dependencies. |
| **[ADR-0002](ADR-0002-src-layout-and-namespace.md)** | `src/` Layout and Single Namespace | Accepted | Packaging | Adopted the standard `src/speccipher` layout to prevent root import bleed and enforce single-namespace imports. |
| **[ADR-0003](ADR-0003-domain-purity.md)** | Domain Purity | Accepted | Domain Model | Isolated business rules and models (`Requirement`, `Standard`, `Recommendation`) with zero external or infrastructure dependencies. |
| **[ADR-0004](ADR-0004-composition-root.md)** | Composition Root & Application Container | Accepted | Lifecycle & DI | Centralized resource initialization in `ApplicationContainer` with zero heavy imports on module load and graceful teardown. |
| **[ADR-0005](ADR-0005-immutable-corpus-releases.md)** | Immutable Corpus Releases | Accepted | Release Management | Governed staged release publishing with SHA-256 validation and atomic promotion via `data/releases/CURRENT`. |
| **[ADR-0006](ADR-0006-hybrid-retrieval-and-score-separation.md)** | Hybrid Retrieval & Score Separation | Accepted | Retrieval & Scoring | Combined dense BGE-M3 FAISS vectors with lexical SQLite FTS5 via Reciprocal Rank Fusion (k=60), separating similarity from confidence. |
| **[ADR-0007](ADR-0007-release-backed-decision-policy.md)** | Release-Backed Decision Policy | Accepted | Decision Engine | Grounded recommendation rules, hard constraints, and scope evaluations strictly on release catalog metadata. |
| **[ADR-0008](ADR-0008-optional-fail-open-explanation.md)** | Optional Fail-Open Explanations | Accepted | LLM Reasoning | Decoupled generative explanation (Ollama / Qwen) so service failures fallback to deterministic summaries without mutating recommendations. |
| **[ADR-0009](ADR-0009-versioned-api-and-backward-compatibility.md)** | Versioned API & Backward Compatibility | Accepted | HTTP Delivery | Introduced `/v1/analyze`, `/v1/explain`, and RFC 7807 problem details while retaining legacy `/get_result` for the static UI. |
| **[ADR-0010](ADR-0010-profile-driven-ingestion.md)** | Profile-Driven Ingestion | Accepted | Corpus Pipeline | Implemented extensible TOML profile-driven ingestion for multi-format sources independent of the standards serving index. |
| **[ADR-0011](ADR-0011-tender-analysis-and-corpus-review.md)** | Tender Analysis and Corpus Review | Accepted | API and Corpus | Use page-aware bounded extraction, shared recommendations and explicit reporting of corpus assessment status. |
| **[ADR-0012](ADR-0012-civil-ranking.md)** | Civil Ranking | Accepted | Retrieval and Decision | Preserve document diversity and separate title credit from evidence admission. |
| **[ADR-0013](ADR-0013-local-tender-workspace.md)** | Local Tender Workspace | Accepted | API and Workspace | Save page and clause progress independently of the browser request. |

---

## Architectural Enforcement

All ADR constraints—including layer hierarchies, module independence, and domain purity—are automatically validated in tests using `import-linter`:

```powershell
.\.venv\Scripts\python.exe -m importlinter --config pyproject.toml
```
