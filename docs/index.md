# SpecCipher Documentation Index

Welcome to the **SpecCipher** documentation hub. SpecCipher is an AI-assisted decision-support system designed for identifying potentially applicable Indian Standards (IS) and technical standards from unstructured procurement requirements (Smart India Hackathon 2026, SIH26108).

---

## 🏛️ Architecture & Design

- **[System Architecture](ARCHITECTURE.md)**: SpecCipher 2.0 7-layer modular monolith, two-plane separation (offline ingestion vs. online serving), domain purity, and import boundaries.
- **[Architectural Decision Records (ADRs)](adr/README.md)**: Architectural decisions ADR-0001 through ADR-0010 covering modularity, immutable releases, hybrid retrieval, fail-open explanations, and versioned APIs.
- **[Target Architecture & Design](../SpecCipher%20Target%20Architecture%20and%20Repository%20Design.md)**: Target architecture blueprint, gap analyses, and multi-phase implementation roadmap.

---

## 🔌 API & Integration

- **[Backend API Specification](../API.md)**: Comprehensive reference for `/v1/analyze`, `/v1/explain`, `/v1/analyze/document`, `/v1/standards`, `/health`, RFC 7807 Problem Details, and the `/get_result` compatibility route.

---

## ⚙️ Pipelines & Core Engines

- **[Corpus Layer](../CORPUS.md)**: Ingestion pipelines, PDF extraction, document identity resolution, structure-aware chunking, and generic profile-driven ingestion (`examples/ingestion/`).
- **[Retrieval Layer](../RETRIEVAL.md)**: Semantic retrieval with BGE-M3, exact normalized FAISS indexing, persistence bundles, cosine similarity semantics, and hybrid search foundations.
- **[Intelligence & Decision Engine](../INTELLIGENCE.md)**: Binary constraints, reranking, multi-dimensional applicability scoring, relationship traversal, and evidence assembly.
- **[Corpus Release Operations](RELEASES.md)**: Release directory immutability, `data/releases/CURRENT` pointer, staging, integrity verification, publication, and rollback.

---

## 📚 Domain & Conventions

- **[Corpus & Provenance Glossary](../CONTEXT.md)**: Definitions of logical documents, physical vs. absolute pages, source files, missing volumes, and standard stubs.
- **[Agent Working Rules](../AGENTS.md)**: Contributor and agent rules, operational commands, test instructions, and zero-fabrication guidelines.
- **[License](../LICENSE)**: MIT License terms and copyright attribution.

---

## 📜 Historical Reports & Baselines

- **[Phase 0 Baseline Report](reports/2026-11-12-phase0-baseline.md)**: Baseline check results, test findings, and architectural gap audit from Phase 0.
- **[Historical Retrieval Stress Test](../STRESS_TEST_REPORT.md)**: Adversarial stress test of the retrieval layer (historical context).
- **[Historical Retrieval Handover](../HANDOVER.md)**: Initial retrieval component integration contract (historical context).
