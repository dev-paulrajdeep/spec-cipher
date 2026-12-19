"""Build and publish a Schema 2.0 corpus release from canonical document records."""

from __future__ import annotations

import argparse
import glob
import json
import os
import re
import sys
import time
from pathlib import Path

os.environ["HF_HUB_DISABLE_PROGRESS_BARS"] = "1"
os.environ["TOKENIZERS_PARALLELISM"] = "false"

PROJECT_ROOT = Path(__file__).resolve().parents[1]
_RELEASE_ID_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*\Z")
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))
if str(PROJECT_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT / "src"))

def _read_chunk_records(path: Path):
    with path.open(encoding="utf-8") as stream:
        for line in stream:
            if not line.strip():
                continue
            val = json.loads(line)
            yield val


def build_release(
    release_id: str,
    *,
    batch_size: int = 8,
    device: str = "cpu",
    allow_download: bool = True,
) -> Path:
    if not isinstance(release_id, str) or _RELEASE_ID_PATTERN.fullmatch(release_id) is None:
        raise ValueError(f"Invalid release ID: {release_id!r}")

    data_root = PROJECT_ROOT / "data"
    staging_root = data_root / "staging"
    releases_root = data_root / "releases"
    stage_dir = staging_root / release_id
    published_dir = releases_root / release_id

    if published_dir.exists():
        print(f"Release {release_id} is already published at {published_dir}")
        return published_dir

    if stage_dir.exists():
        raise FileExistsError(
            f"Staging directory {stage_dir} already exists; refusing to remove or overwrite it. "
            "Use a new --release-id or inspect and remove the staged data manually."
        )

    from speccipher.offline.assembly.records import records_from_canonical_documents
    from speccipher.offline.indexing.faiss_build import build_dense_payloads
    from speccipher.offline.indexing.fts_build import build_catalog_payloads
    from speccipher.offline.publishing.manifest import write_release_manifest
    from speccipher.release.manifest import verify_release
    from speccipher.release.publisher import ReleasePublisher

    stage_dir.mkdir(parents=True, exist_ok=True)
    print(f"Building Schema 2.0 release '{release_id}' in staging: {stage_dir}")

    # 1. Load canonical documents
    doc_paths = sorted(glob.glob(str(PROJECT_ROOT / "corpus" / "data" / "documents" / "*.json")))
    if not doc_paths:
        raise RuntimeError("No canonical documents found in corpus/data/documents/")
    print(f"Found {len(doc_paths)} canonical document files.")

    canonical_docs = []
    for dp in doc_paths:
        with open(dp, encoding="utf-8") as f:
            doc_data = json.load(f)
            canonical_docs.append(doc_data)

    # 2. Project canonical documents into catalog records
    print("Projecting canonical documents into catalog records...")
    records = records_from_canonical_documents(canonical_docs)
    doc_count = len(records["documents"])
    chunk_count = len(records["chunks"])
    source_file_count = len(records["source_files"])
    print(f"Records projected: {doc_count} documents ({source_file_count} sources), {chunk_count} chunks.")

    # 3. Build SQLite catalog + FTS5 index & chunks.jsonl
    catalog_path = stage_dir / "catalog.sqlite"
    chunks_path = stage_dir / "chunks.jsonl"
    print(f"Building SQLite catalog with FTS5: {catalog_path}")
    build_catalog_payloads(
        catalog_path,
        chunks_path,
        **records,
    )
    print("Catalog and chunks.jsonl built successfully.")

    # 4. Dense embeddings with BGE-M3
    print("Building FAISS dense index with BAAI/bge-m3 embeddings...")
    vectors_path = stage_dir / "vectors.faiss"
    chunk_ids_path = stage_dir / "chunk_ids.json"

    # If model is cached locally, enforce offline mode to avoid HuggingFace 403 API errors
    hf_cache_snapshot = Path.home() / ".cache" / "huggingface" / "hub" / "models--BAAI--bge-m3" / "snapshots" / "5617a9f61b028005a4858fdac845db406aefb181"
    is_cached = (hf_cache_snapshot / "pytorch_model.bin").is_file()

    if is_cached:
        print("BGE-M3 cached model detected; enforcing offline local loading.")
        os.environ["HF_HUB_OFFLINE"] = "1"
        os.environ["TRANSFORMERS_OFFLINE"] = "1"
        use_local_only = True
    elif allow_download:
        os.environ["SPEC_CIPHER_ALLOW_MODEL_DOWNLOAD"] = "1"
        os.environ.pop("HF_HUB_OFFLINE", None)
        os.environ.pop("TRANSFORMERS_OFFLINE", None)
        use_local_only = False
    else:
        use_local_only = True

    import torch
    torch.set_num_threads(4)

    from retrieval.embeddings.model import SentenceTransformerEncoder

    encoder = SentenceTransformerEncoder(
        model_name="BAAI/bge-m3",
        batch_size=batch_size,
        normalize_embeddings=True,
        device=device,
        allow_cpu_fallback=True,
        max_seq_length=1024,
        embedding_dimension=1024,
        use_fp16=False if device == "cpu" else True,
        model_version="main",
        local_files_only=use_local_only,
    )

    class LoggingBatchEncoder:
        def __init__(self, inner, total_chunks: int, b_size: int):
            self.inner = inner
            self.total = total_chunks
            self.batch_size = b_size
            self.encoded = 0
            self.t_start = time.time()

        def encode_batch(self, texts: list[str]):
            vecs = self.inner.encode_batch(texts)
            self.encoded += len(texts)
            elapsed = time.time() - self.t_start
            rate = self.encoded / max(0.1, elapsed)
            remaining = (self.total - self.encoded) / max(0.1, rate)
            if self.encoded % (self.batch_size * 5) == 0 or self.encoded >= self.total:
                pct = self.encoded / self.total * 100
                print(f"  [BGE-M3] Encoded {self.encoded}/{self.total} chunks ({pct:.1f}%) - {rate:.1f} chunks/s - ETA: {remaining:.0f}s", flush=True)
            return vecs

    t0 = time.time()
    logging_encoder = LoggingBatchEncoder(encoder, chunk_count, batch_size)
    try:
        vector_count = build_dense_payloads(
            _read_chunk_records(chunks_path),
            logging_encoder,
            vectors_path,
            chunk_ids_path,
            dimension=1024,
            batch_size=batch_size,
        )
    finally:
        encoder.release()
    elapsed = time.time() - t0
    print(f"FAISS index built: {vector_count} vectors encoded in {elapsed:.1f}s ({elapsed/max(1,vector_count)*1000:.1f} ms/chunk).")

    # 5. Write QUALITY.json
    quality_path = stage_dir / "QUALITY.json"
    quality_data = {
        "release_id": release_id,
        "schema_version": "2.0",
        "created_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "total_documents": doc_count,
        "total_chunks": chunk_count,
        "status": "unassessed",
        "quality_gate": "NOT_ASSESSED",
        "eligible_documents": sum(d["is_eligible"] for d in records["documents"]),
        "reference_stubs": sum(d["is_stub"] for d in records["documents"]),
        "standards": [d["code"] for d in records["documents"] if d["is_eligible"]],
    }
    quality_path.write_text(json.dumps(quality_data, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print("QUALITY.json written.")

    # 6. Write release.json manifest
    print("Writing release manifest (release.json)...")
    manifest = write_release_manifest(
        stage_dir,
        embedding_model="BAAI/bge-m3",
        embedding_revision="main",
        git_sha="official-bis-core",
        chunking_version="2.0",
    )
    print(f"Manifest written with {len(manifest['files'])} verified payloads.")

    # 7. Publish to data/releases/
    print("Promoting staged release to production...")
    publisher = ReleasePublisher(staging_root, releases_root)
    final_path = publisher.publish(stage_dir)
    print(f"Successfully published release to: {final_path}")
    print(f"CURRENT pointer updated to point to {release_id}")

    # 8. Final verification
    verified_manifest = verify_release(final_path, check_fts_integrity=True)
    print("Release integrity verified: ALL CHECKS PASSED")
    print(f"  Release ID: {verified_manifest['release_id']}")
    print(f"  Schema: {verified_manifest['schema_version']}")
    print(f"  Documents: {verified_manifest['counts']['documents']}")
    print(f"  Chunks: {verified_manifest['counts']['chunks']}")
    print(f"  Vectors: {verified_manifest['counts']['vectors']}")
    return final_path


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--release-id",
        type=str,
        default="release_bis_core_v2",
        help="Release ID for the new immutable release (default: release_bis_core_v2)",
    )
    parser.add_argument(
        "--batch-size",
        type=int,
        default=8,
        help="Batch size for dense embedding (default: 8)",
    )
    parser.add_argument(
        "--device",
        type=str,
        default="cpu",
        choices=["cpu", "cuda", "auto"],
        help="Embedding device (default: cpu)",
    )
    return parser


def main() -> int:
    sys.stderr = sys.stdout
    args = _build_parser().parse_args()

    try:
        build_release(
            args.release_id,
            batch_size=args.batch_size,
            device=args.device,
            allow_download=True,
        )
        return 0
    except Exception as exc:
        print(f"Build failed: {exc}", file=sys.stdout, flush=True)
        import traceback
        traceback.print_exc(file=sys.stdout)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
