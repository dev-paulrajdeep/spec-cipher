# SpecCipher API Specification

SpecCipher serves both a modern, versioned REST API (`/v1/*`) with RFC 7807 Problem Details and a backward-compatible legacy endpoint (`POST /get_result`) for the static web client.

---

## 1. Overview & Content Negotiation

- **Base URL**: `http://127.0.0.1:5000` (configurable via `SPEC_CIPHER_HOST` and `SPEC_CIPHER_PORT`).
- **Standard Media Type**: `application/json; charset=utf-8`.
- **Error Media Type**: `application/problem+json` for `/v1/*` endpoints or when requested via `Accept: application/problem+json`.
- **Request Tracing**: All `/v1/*` requests generate or propagate an `X-Request-ID` header.

---

## 2. Health & Monitoring

### `GET /health/live`
Kubernetes/process liveness probe. Returns `200 OK` as long as the HTTP process is running.

```json
{
  "status": "live",
  "timestamp": "2026-11-19T01:40:00.000000Z"
}
```

### `GET /health/ready`
Readiness probe verifying that the active corpus release is mounted, catalog is open, and retrieval engines are initialized.
- **Status Codes**: `200 OK` when ready; `503 Service Unavailable` if the release is not mounted or corrupted.

```json
{
  "ready": true,
  "release_id": "release_bis_core_v2",
  "chunk_count": 1177,
  "standard_count": 1,
  "model_loaded": true
}
```

### `GET /health`
Comprehensive diagnostic status endpoint.

```json
{
  "status": "ready",
  "release_id": "release_bis_core_v2",
  "corpus_origin": "release",
  "chunk_count": 1177,
  "standard_count": 1,
  "embedding_model": "BAAI/bge-m3",
  "embedding_device": "cuda",
  "hf_offline": true,
  "model_loaded": true,
  "ollama_model": "qwen3-4b-thinking:latest",
  "explanation_optional": true,
  "limitations": "Recommendations are deterministic; generative explanation is optional."
}
```

---

## 3. Standards Recommendation & Analysis (`/v1`)

### `POST /v1/analyze`
Submits an unstructured procurement requirement to the hybrid retrieval and decision pipeline.

#### Request
```json
{
  "requirement": "waterproofing compound for cement concrete in underground reservoir",
  "options": {
    "top_k": 5,
    "min_applicability": 0.35
  }
}
```

| Field | Type | Description | Default |
| --- | --- | --- | --- |
| `requirement` | `string` | **Required**. Natural language procurement requirement, technical spec, or query. | — |
| `options.top_k` | `integer` | Maximum number of recommendations to return (1–20). | `5` |
| `options.min_applicability` | `float` | Minimum applicability threshold for recommendations. | `0.35` |

#### Response: `200 OK`
```json
{
  "status": "success",
  "request_id": "c1f7b8e2-4d2a-4a8e-9b3b-1a2b3c4d5e6f",
  "requirement": "waterproofing compound for cement concrete in underground reservoir",
  "recommendation_count": 1,
  "recommendations": [
    {
      "standard_id": {
        "code": "SP 7:2026",
        "family": "SP",
        "number": "7",
        "year": 2026
      },
      "title": "National Building Code of India 2026",
      "status": "current",
      "scores": {
        "dense_similarity": 0.542,
        "lexical_score": 12.45,
        "rrf_score": 0.0328,
        "final_score": 0.785
      },
      "confidence": {
        "level": "HIGH",
        "reasons": ["strong_lexical_dense_alignment", "multiple_concordant_clauses"]
      },
      "applicability": {
        "product_match": 0.85,
        "application_match": 0.90,
        "material_match": 0.80,
        "overall_fit": 0.85
      },
      "evidence": [
        {
          "chunk_id": "sp7_2026_vol1_c411",
          "source_file": "SP 7_2026-1-400.pdf",
          "absolute_page_start": 185,
          "absolute_page_end": 186,
          "section_number": "4.1.11",
          "section_title": "Waterproofing and Damp-Proofing Requirements",
          "text": "Waterproofing compounds used in underground water-retaining structures shall conform to..."
        }
      ],
      "relationships": [
        {
          "target_code": "IS 2645",
          "relationship_type": "normative_reference",
          "direction": "outward"
        }
      ]
    }
  ]
}
```

> [!NOTE]
> `scores.dense_similarity` represents cosine similarity (-1.0 to 1.0) and `scores.final_score` represents a bounded decision priority score. Neither should be displayed as a calibrated percentage.

---

### `POST /v1/explain`
Requests an on-demand, fail-open explanation for a specific standard and evidence chunks returned by `POST /v1/analyze`.

#### Request
```json
{
  "requirement": "waterproofing compound for cement concrete in underground reservoir",
  "standard_id": {
    "code": "SP 7:2026"
  },
  "evidence": [
    {
      "chunk_id": "sp7_2026_vol1_c411"
    }
  ]
}
```

#### Response: `200 OK`
```json
{
  "status": "success",
  "standard_code": "SP 7:2026",
  "mode": "generative",
  "explanation": "SP 7:2026 Section 4.1.11 provides mandatory waterproofing and damp-proofing criteria specifically for underground water-retaining concrete structures, referencing IS 2645 for admixture conformance.",
  "evidence_chunk_ids": ["sp7_2026_vol1_c411"],
  "warnings": []
}
```

- **Fail-Open Fallback**: If Ollama or Qwen is unavailable, offline, or times out, the endpoint returns HTTP `200` with `mode: "deterministic"`, providing a verified summary of cited section numbers and pages. Explanation failure **never** mutates the recommendation or scores.

---

### `POST /v1/analyze/document`
Extracts and analyzes clauses from a complete procurement specification, tender document, or RFQ.

#### Request
Accepts either:
- **`multipart/form-data`**: File upload via form key `file`.
- **`application/json`**: Body containing `{"document_text": "Clause 1...\n\nClause 2..."}`.

```bash
curl -X POST http://127.0.0.1:5000/v1/analyze/document \
  -F "file=@tender_specification.pdf"
```

#### Response: `200 OK`
```json
{
  "status": "processed",
  "request_id": "7d9b231c-1a2f-4e8c-bb01-e5d4a3b2c1f0",
  "paragraphs_analyzed": 4,
  "clauses": [
    {
      "clause_text": "The contractor shall provide integral waterproofing compound for all basement concrete...",
      "matched_standards": ["SP 7:2026", "IS 2645"]
    }
  ],
  "extracted_requirements": [
    {
      "clause_text": "The contractor shall provide integral waterproofing compound for all basement concrete...",
      "matched_standards": ["SP 7:2026", "IS 2645"]
    }
  ]
}
```

---

## 4. Catalog Endpoints (`/v1`)

### `GET /v1/standards`
Searches or lists standards available in the mounted release catalog.

- **Query Parameters**:
  - `q` (string): Text filter on code or title.
  - `limit` (integer): Maximum items to return (default: `10`).

```json
{
  "count": 1,
  "standards": [
    {
      "code": "SP 7:2026",
      "family": "SP",
      "number": "7",
      "year": 2026,
      "title": "National Building Code of India 2026",
      "is_stub": 0,
      "is_eligible": 1,
      "status": "current"
    }
  ]
}
```

### `GET /v1/standards/<path:std_id>`
Retrieves full catalog metadata and relationship graph links for a single standard code (e.g. `/v1/standards/SP 7:2026`).

```json
{
  "standard": {
    "code": "SP 7:2026",
    "family": "SP",
    "number": "7",
    "year": 2026,
    "title": "National Building Code of India 2026",
    "is_stub": 0,
    "is_eligible": 1,
    "status": "current"
  },
  "relationships": [
    {
      "source_code": "SP 7:2026",
      "target_code": "IS 2645",
      "relationship_type": "normative_reference",
      "direction": "outward"
    }
  ]
}
```

---

## 5. Legacy Route: `POST /get_result`

Provided for backward compatibility with the static frontend client (`frontend/js/app.js`).

### Request
```json
{
  "user_input": "industrial water centrifugal pump"
}
```

### Response: `200 OK`
```json
{
  "status": "success",
  "result_state": "recommendations",
  "user_input": "industrial water centrifugal pump",
  "retrieved_candidate_count": 5,
  "reranked_candidate_count": 3,
  "rejected_candidate_count": 2,
  "recommendations": [
    {
      "standard_number": "IS 5120",
      "title": "Technical requirements for general-purpose centrifugal pumps",
      "score": 0.642,
      "rank": 1,
      "source": {
        "chunk_id": "chunk_is5120_p1",
        "source_file": "IS_5120.pdf",
        "page_start": 1,
        "page_end": 2
      },
      "source_evidence": {
        "page_start": 1,
        "page_end": 2,
        "section_number": "1.1",
        "section_name": "Scope and Field of Application"
      },
      "evidence": [
        {
          "standard_number": "IS 5120",
          "chunk_id": "chunk_is5120_p1",
          "source_file": "IS_5120.pdf",
          "page_start": 1,
          "page_end": 2,
          "section_number": "1.1",
          "section_title": "Scope and Field of Application",
          "text": "This standard specifies requirements for general-purpose centrifugal pumps...",
          "relevance_score": 0.642
        }
      ],
      "explanation": "Recommendation supported by retrieved source evidence.",
      "explanation_mode": "deterministic",
      "warnings": []
    }
  ],
  "warnings": []
}
```

When no candidate passes the decision gates, returns `"result_state": "no_match"` with an empty recommendations array.

---

## 6. RFC 7807 Error Handling

When calling `/v1/*` endpoints or when `Accept: application/problem+json` is supplied, errors return RFC 7807 problem payloads with status-specific details:

```json
{
  "type": "about:blank",
  "title": "Invalid Request",
  "status": 400,
  "detail": "user_input or requirement is required.",
  "instance": "/v1/analyze",
  "request_id": "e9b2c3d4-1a2b-4c5d-6e7f-8a9b0c1d2e3f",
  "result_state": "invalid_request"
}
```

### Standard Error Status Codes

| Status | Title | Description |
| --- | --- | --- |
| `400 Bad Request` | `Invalid Request` | Missing required parameters or malformed JSON. |
| `404 Not Found` | `Not Found` | Standard code or endpoint path does not exist in the catalog. |
| `405 Method Not Allowed` | `Method Not Allowed` | HTTP method not supported for this route. |
| `413 Payload Too Large` | `Payload Too Large` | Request body exceeds configured `max_input_characters`. |
| `415 Unsupported Media Type` | `Unsupported Media Type` | Missing or invalid `Content-Type: application/json`. |
| `500 Internal Server Error` | `Internal Server Error` | Unhandled exception during processing. |
| `503 Service Unavailable` | `Service Unavailable` | Active release unmounted, FAISS missing, or offline engine not ready. |
