# SpecCipher

### AI-Assisted Standards Recommendation Engine
**Smart India Hackathon 2026 — Problem Statement SIH26108**

[![Architecture: 7-Layer Modular Monolith](https://img.shields.io/badge/Architecture-7--Layer%20Monolith-blue.svg)](docs/ARCHITECTURE.md)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Python: 3.11+](https://img.shields.io/badge/Python-3.11%2B-green.svg)](pyproject.toml)
[![Documentation](https://img.shields.io/badge/Docs-Index-blue.svg)](docs/index.md)

SpecCipher is an AI-assisted decision-support system designed to identify potentially applicable **technical standards** (such as Indian Standards / National Building Code) from unstructured procurement requirements, tender documents, and engineering specifications.

Instead of answering *"Which documents contain these keywords?"*, SpecCipher answers:
> **"Which standard is applicable to this requirement, why does it match, what clauses provide evidence, and what related standards must be considered?"**

---

## 🚀 Quickstart

### Prerequisites
- Python 3.11+
- Virtual environment with project dependencies:
  ```powershell
  python -m venv .venv
  .\.venv\Scripts\Activate.ps1
  pip install -r requirements.txt
  ```

### 1. Verify Active Release
SpecCipher mounts an immutable, verified corpus release (default: `data/releases/CURRENT`):
```powershell
.\.venv\Scripts\python.exe -m speccipher.cli.manage release verify data\releases\CURRENT
```

### 2. Launch the Application
On Windows, open `Start-SpecCipher.cmd` from the checkout. The launcher
verifies the release, starts the local server and opens the browser. It uses
the locally cached embedding model. Close the server with Ctrl+C.

To mount a staged candidate on a separate port:
```powershell
.\Start-SpecCipher.cmd --release .tmp/bis-next-20261213/releases/CURRENT --port 5082 --device cpu
```

For development, start Flask directly:
```powershell
.\.venv\Scripts\python.exe backend\app.py
```
Open **[http://localhost:5000](http://localhost:5000)** in your browser.

### Local tender workspace

Open **Tender workspace** in the navigation to upload a PDF and return to
saved jobs. Set `SPEC_CIPHER_TESSDATA` to a local folder with
`eng.traineddata` and `hin.traineddata` before launching. The workflow uses
the existing PyMuPDF build extra. Hindi translation uses the local Ollama
model `qwen3:4b-instruct-2507-q4_K_M` by default. Set
`SPEC_CIPHER_TENDER_TRANSLATION_MODEL` to select another already installed
model.

The Windows workspace defaults to `%LOCALAPPDATA%\SpecCipher\Workspace`.
Set `SPEC_CIPHER_TENDER_WORKSPACE` to choose another local directory. Jobs
save at the end of each page and clause. Reopening the workspace after a
restart resumes jobs that were running. Paused jobs require **Resume**.
Use the same corpus release to continue a saved job.

### 3. Run Automated Tests
```powershell
# Run unit and contract tests
$env:OPENBLAS_NUM_THREADS = "1"
.\.venv\Scripts\python.exe -m pytest tests --disable-warnings -p no:cacheprovider

# Verify architectural layer contracts (Import Linter)
.\.venv\Scripts\python.exe -m importlinter --config pyproject.toml
```

---

## 💡 Key Capabilities

- **🔎 Natural Language Requirement Understanding**: Ingests unstructured technical specifications, extracting product terms, materials, intended applications, and numerical operating conditions deterministically.
- **🧠 Hybrid Semantic & Lexical Retrieval**: Combines dense semantic vectors (`BAAI/bge-m3` via FAISS `IndexFlatIP`) with full-text lexical search (SQLite FTS5 BM25) fused with Reciprocal Rank Fusion (RRF, \(k=60\)).
- **📊 Decomposed Applicability & Confidence**: Evaluates candidate fit across product, application, and material dimensions. Assigns categorical confidence (`HIGH`, `MEDIUM`, `LOW`) with explicit reason codes, preventing misleading percentage claims.
- **📄 Tender & Specification Document Analysis**: Accepts complete tender PDFs or multi-clause text via `POST /v1/analyze/document`, analyzing individual clauses against non-stub catalog standards.
- **🔗 Contextual Standards Graph**: Maps normative references, test methods, safety standards, and allied documents rather than treating all citations as equivalent.
- **🛡️ Evidence-Grounded, Fail-Open Explanation**: Anchors every recommendation to verified section numbers, clause headings, and page ranges. Generative reasoning (Ollama / Qwen) fails open to deterministic clause summaries without stalling or mutating recommendations.

---

## 🏛️ System Architecture

SpecCipher is engineered as a **7-layer modular monolith** (`src/speccipher`) with a strict separation between the **Offline Plane** (PDF extraction, catalog indexing, and immutable release building) and the **Serving Plane** (stateless Flask API, hybrid retrieval, and decision engine).

```mermaid
graph TD
    subgraph Presentation
        API["Flask API (/v1, /get_result)"]
        CLI["CLI Management Tools"]
    end

    subgraph Orchestration
        Container["ApplicationContainer (Composition Root)"]
        Services["Analysis & Explanation Services"]
    end

    subgraph Core Engines
        Retrieval["Hybrid Retrieval (BGE-M3 + FTS5)"]
        Decision["Decision & Confidence Engine"]
        Ingestion["Profile Ingestion Engine"]
        Understanding["Requirement Understanding"]
        Explanation["Fail-Open Reasoner (Ollama)"]
    end

    subgraph Storage & Release
        Catalog["SQLite Catalog & FTS5"]
        Release["Immutable Release (CURRENT)"]
        Settings["Settings (Environment Config)"]
    end

    subgraph Kernel
        Domain["Pure Domain Kernel (Models & Value Objects)"]
    end

    API --> Container
    CLI --> Release
    Container --> Services
    Services --> Retrieval
    Services --> Decision
    Services --> Explanation
    Retrieval --> Catalog
    Decision --> Catalog
    Release --> Catalog
    Container --> Settings
    Core Engines --> Domain
```

For complete details on layer constraints and import contracts, see **[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)** and the **[ADR Index](docs/adr/README.md)**.

---

## 📚 Documentation Directory

| Document | Purpose |
| --- | --- |
| **[Documentation Index](docs/index.md)** | Complete sitemap of all guides, specifications, and reports. |
| **[Architecture Guide](docs/ARCHITECTURE.md)** | 7-layer modular monolith, two-plane separation, and layer contracts. |
| **[API Specification](API.md)** | Endpoints: `/v1/analyze`, `/v1/explain`, `/v1/analyze/document`, `/v1/standards`, and `/health`. |
| **[Corpus Operations](CORPUS.md)** | PDF extraction, canonical models, structure chunking, and generic TOML profiles. |
| **[Retrieval Specification](RETRIEVAL.md)** | Vector embeddings, FAISS persistence bundle, cosine similarity, and hybrid search. |
| **[Intelligence & Decision](INTELLIGENCE.md)** | Hard constraints, multi-dimensional applicability, and confidence policy. |
| **[Release Operations](docs/RELEASES.md)** | Staged releases, SHA-256 payload verification, and atomic `CURRENT` rollback. |
| **[Agent Working Rules](AGENTS.md)** | Developer rules, verified CLI commands, and evidence guidelines. |
| **[Corpus Glossary](CONTEXT.md)** | Standard definitions of logical documents, source files, and page provenance. |

---

## ⚙️ Data & Release Operations

### Adding Authentic PDFs
1. Place authentic technical standards or building codes in:
   ```text
   officialBIS/
   ```
2. Ingest PDFs into canonical documents and chunk records:
   ```powershell
   .\.venv\Scripts\python.exe scripts\update_corpus.py
   ```
3. Build and publish an immutable release:
   ```powershell
   .\.venv\Scripts\python.exe scripts\build_release.py --release-id release_bis_core_v2 --batch-size 8 --device cpu
   ```
4. Verify or rollback active release:
   ```powershell
   .\.venv\Scripts\python.exe -m speccipher.cli.manage release verify data\releases\CURRENT
   .\.venv\Scripts\python.exe -m speccipher.cli.manage release rollback <previous_release_id>
   ```

---

## 🗺️ Project Roadmap & Status

### Phase 1: Core Architecture & Ingestion (Completed)
- [x] Establish 7-layer modular monolith under `src/speccipher`
- [x] Pure domain kernel with zero external framework dependencies
- [x] Multimodal PDF extraction, clause detection, and structure-aware chunking
- [x] TOML profile-driven ingestion for generic local corpora

### Phase 2: Hybrid Retrieval & Releases (Completed)
- [x] Dense BGE-M3 FAISS `IndexFlatIP` semantic retrieval
- [x] Lexical SQLite FTS5 search with BM25 ranking
- [x] Reciprocal Rank Fusion (RRF, \(k=60\)) combining candidate streams
- [x] Immutable release pipeline with SHA-256 validation and atomic `CURRENT` pointer

### Phase 3: Decision Engine & Versioned API (Completed)
- [x] Multi-dimensional decomposed applicability scoring
- [x] Categorical confidence policy (`HIGH`, `MEDIUM`, `LOW`) with reason codes
- [x] Versioned REST API (`POST /v1/analyze`, `POST /v1/explain`, `POST /v1/analyze/document`)
- [x] RFC 7807 Problem Details for all 4xx/5xx error responses
- [x] Fail-open explanation with deterministic evidence fallback

### Phase 4: Expansion & Hackathon Showcase (Active)
- [x] Multi-tier E2E testing suite and Playwright acceptance automation
- [x] MIT Open Source License attribution
- [x] Comprehensive documentation overhaul and ADR indexing
- [ ] Multi-volume layout expansion for additional BIS publication families

---

## 👥 Team

### SpecCipher — SIH26108

| Member | Responsibility | Department |
| --- | --- | --- |
| **Rajdeep** | AI / ML | ECE |
| **Saptak** | Backend / Flask | CSE |
| **Daksh** | Backend / Flask | MnC |
| **Siddhartha** | Frontend / HTML, CSS, JS | CSE |
| **Kush** | Frontend / EE | EE |
| **Asmita** | SQL backend support + Frontend support | MnC |

---

## ⚠️ Disclaimer

> **SpecCipher is an AI-assisted decision-support tool.**

Recommendations are **indicative** and must be verified against the **current official BIS publication** before being used for:
- Procurement specifications & tenders
- Contracts & commercial obligations
- Compliance & statutory certification decisions

**SpecCipher is an independent academic project and is not affiliated with, operated by, or an official product of the Bureau of Indian Standards (BIS).**

---

## 📄 License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.
