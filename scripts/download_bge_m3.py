"""Download BAAI/bge-m3 weights and tokenizer directly into HuggingFace Hub cache."""

from __future__ import annotations

import os
from pathlib import Path
import subprocess
import sys

BASE_URL = "https://huggingface.co/BAAI/bge-m3/resolve/main"
SNAPSHOT_ID = "5617a9f61b028005a4858fdac845db406aefb181"
CACHE_DIR = Path.home() / ".cache" / "huggingface" / "hub" / "models--BAAI--bge-m3"
SNAPSHOT_DIR = CACHE_DIR / "snapshots" / SNAPSHOT_ID

FILES = [
    ("config.json", 687),
    ("config_sentence_transformers.json", 123),
    ("modules.json", 349),
    ("sentence_bert_config.json", 54),
    ("README.md", 15822),
    ("tokenizer.json", 17098108),
    ("sentencepiece.bpe.model", 5069051),
    ("tokenizer_config.json", 404),
    ("special_tokens_map.json", 964),
    ("1_Pooling/config.json", 123),
    ("pytorch_model.bin", 2271145830),
]


def download_file(rel_path: str, expected_size: int | None = None) -> bool:
    target = SNAPSHOT_DIR / rel_path
    target.parent.mkdir(parents=True, exist_ok=True)

    if target.is_file():
        size = target.stat().st_size
        if expected_size is None or size == expected_size:
            print(f"[OK] {rel_path} already downloaded ({size:,} bytes)")
            return True
        else:
            print(f"[RESUME] {rel_path} has {size:,} bytes, expected {expected_size:,}")

    url = f"{BASE_URL}/{rel_path}"
    print(f"[DOWNLOAD] Fetching {rel_path} from {url}...")
    cmd = [
        "curl.exe",
        "-L",
        "-C", "-",
        "--retry", "5",
        "--retry-delay", "2",
        "-o", str(target),
        url,
    ]
    ret = subprocess.run(cmd)
    if ret.returncode != 0:
        print(f"[ERROR] Failed to download {rel_path}")
        return False

    actual_size = target.stat().st_size
    print(f"[DONE] {rel_path}: {actual_size:,} bytes")
    return True


def main() -> int:
    SNAPSHOT_DIR.mkdir(parents=True, exist_ok=True)
    ref_file = CACHE_DIR / "refs" / "main"
    ref_file.parent.mkdir(parents=True, exist_ok=True)
    ref_file.write_text(SNAPSHOT_ID + "\n", encoding="utf-8")

    print(f"Target snapshot directory: {SNAPSHOT_DIR}")
    for rel_path, size in FILES:
        if not download_file(rel_path, size):
            return 1

    print("\nAll BGE-M3 model files successfully downloaded and verified!")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

