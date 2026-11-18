# SpecCipher 2.0 System Architecture

SpecCipher is an AI-assisted decision-support system designed to identify applicable technical standards from procurement requirements. The architecture adheres to a **7-layer modular monolith** structure within `src/speccipher`, enforcing strict architectural boundaries and separation of concerns.

---

## 1. Architectural Principles

1. **Two-Plane Separation**:
   - **Offline Plane**: Corpus ingestion, document identity resolution, structure-aware chunking, catalog indexing (SQLite FTS5), dense vector generation (BGE-M3 + FAISS), release packaging, and integrity verification. The offline plane never serves user requests.
   - **Serving Plane**: Stateless runtime mounting an immutable release via `ApplicationContainer`. The serving plane never parses PDFs, runs OCR, or mutates release files on disk.

2. **Domain Purity**:
   - `speccipher.domain` encapsulates business concepts (`Standard`, `Requirement`, `Candidate`, `Recommendation`, `ConfidenceLevel`) as pure Python data models with zero external dependencies and zero imports of outer application layers.

3. **Composition Root & Lazy Initialization**:
   - `speccipher.services.container.ApplicationContainer` acts as the single dependency injection container. Importing modules does not load heavy models, allocate GPU VRAM, or open SQLite databases. Resources are initialized lazily upon first request and cleanly finalized on teardown.

4. **Fail-Open Explanation**:
   - The reasoning pipeline is decoupled from the recommendation result. If the generative model (Ollama / Qwen) times out or fails, recommendations remain fully preserved with deterministic evidence-grounded summaries.

---

## 2. 7-Layer Modular Monolith

The codebase is organized into seven distinct architectural layers under `src/speccipher`:

```mermaid
graph TD
    L1["Layer 1: Presentation (speccipher.api, speccipher.cli)"]
    L2["Layer 2: Application Services (speccipher.services)"]
    L3["Layer 3: Release Management (speccipher.release)"]
    L4["Layer 4: Core Engines (retrieval | decision | ingestion | understanding | explanation)"]
    L5["Layer 5: Data & Catalog (speccipher.catalog, speccipher.pdfio)"]
    L6["Layer 6: Configuration (speccipher.config)"]
    L7["Layer 7: Domain Kernel (speccipher.domain)"]

    L1 --> L2
    L2 --> L3
    L2 --> L4
    L3 --> L5
    L4 --> L5
    L5 --> L6
    L6 --> L7
    L4 --> L7
```

### Layer Details

| Layer | Packages | Responsibility |
| --- | --- | --- |
| **Layer 1: Presentation** | `speccipher.api`, `speccipher.cli` | HTTP endpoints (Flask), RFC 7807 problem details, CLI commands (`speccipher release`, `speccipher ingest`, `speccipher catalog`). |
| **Layer 2: Application Services** | `speccipher.services` | `ApplicationContainer` composition root, `AnalysisService`, orchestration between catalog, retrieval, and decision engines. |
| **Layer 3: Release Management** | `speccipher.release` | Immutable release verification (`verify_release`), atomic publication, SHA-256 payload checksums, and rollback via `CURRENT`. |
| **Layer 4: Core Engines** | `speccipher.retrieval`<br>`speccipher.decision`<br>`speccipher.ingestion`<br>`speccipher.understanding`<br>`speccipher.explanation` | **Independent specialized engines**: semantic/hybrid search, constraint & applicability evaluation, profile-driven document extraction, requirement parsing, and Ollama reasoning. |
| **Layer 5: Data & Catalog** | `speccipher.catalog`, `speccipher.pdfio` | Read-only SQLite catalog repository, FTS5 full-text queries, relationship traversal, PDF geometry and extraction primitives. |
| **Layer 6: Configuration** | `speccipher.config` | Strongly-typed immutable configuration (`Settings`), environment variable resolution, and path defaults. |
| **Layer 7: Pure Domain** | `speccipher.domain` | Pure domain entities, value objects, and invariants with zero upward dependencies. |

---

## 3. Directional Invariants & Import Contracts

Architectural boundaries are strictly validated in CI via `import-linter` (defined in `pyproject.toml`):

1. **No Upward Imports**: Layers may only import from lower layers. For example, `speccipher.domain` cannot import anything from `speccipher.config` or above.
2. **Layer 4 Engine Independence**: The core engines (`retrieval`, `decision`, `ingestion`, `understanding`, `explanation`) are completely decoupled and must not import from one another.
3. **Offline/Serving Boundary**: Serving modules (`api`, `services`, `retrieval`, `decision`) are strictly forbidden from importing offline ingestion modules (`speccipher.ingestion`, `speccipher.offline`).

---

## 4. Query Analysis & Recommendation Flow

When a procurement requirement is submitted to `POST /v1/analyze`:

```mermaid
sequenceDiagram
    autonumber
    actor Client
    participant API as Flask API (/v1/analyze)
    participant Container as ApplicationContainer
    participant Catalog as CatalogRepository (SQLite)
    participant Retrieval as HybridRetrieval
    participant Decision as DecisionEngine
    participant ClientUI as Response

    Client->>API: POST /v1/analyze {"requirement": "..."}
    API->>Container: get_analysis_service()
    Container->>Retrieval: search(query, top_k)
    par Dense Search
        Retrieval->>Retrieval: BGE-M3 Embeddings + FAISS FlatIP
    and Lexical Search
        Retrieval->>Catalog: SQLite FTS5 BM25 match
    end
    Retrieval->>Retrieval: Reciprocal Rank Fusion (RRF, k=60)
    Retrieval-->>Container: Ranked candidate chunks
    Container->>Decision: evaluate(requirement, candidates, catalog)
    Decision->>Decision: Apply Hard Constraints (status, scope, mismatches)
    Decision->>Decision: Calculate Decomposed Applicability (product, application, material)
    Decision->>Decision: Determine Categorical Confidence (HIGH / MEDIUM / LOW)
    Decision->>Catalog: Fetch Section Evidence & Relationships
    Decision-->>Container: Final Recommendation[]
    Container-->>API: AnalysisResult
    API-->>Client: 200 OK (JSON Recommendation Payload)
```

1. **Requirement Understanding**: Deterministic feature extraction identifies product, material, application terms, and numerical operating conditions.
2. **Hybrid Candidate Retrieval**:
   - **Dense Path**: Query embedded with `BAAI/bge-m3`, inner-product search over unit-normalized FAISS `IndexFlatIP`.
   - **Lexical Path**: Token match against SQLite FTS5 indexed corpus chunks.
   - **Rank Fusion**: Reciprocal Rank Fusion combines both candidate streams using reciprocal rank score \( \text{score} = \sum \frac{1}{60 + \text{rank}} \).
3. **Decision & Constraint Gates**:
   - Candidates with withdrawn, superseded, or cancelled status are eliminated.
   - Explicit scope exclusions are filtered.
4. **Decomposed Applicability & Confidence**:
   - Computes grounded match scores across product terms, application terms, and material specifications.
   - Assigns categorical confidence (`HIGH`, `MEDIUM`, `LOW`) with reason codes, separating semantic similarity from legal/procurement applicability.
5. **Evidence Grounding**:
   - Specific section numbers, clause headings, page ranges, and text excerpts are linked directly to each candidate standard from the verified catalog.
