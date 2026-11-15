"""Fetch authentic BIS standards from verified public repositories into officialBIS/."""

from __future__ import annotations

import argparse
import hashlib
import os
from pathlib import Path
import sys
import time
import urllib.error
import urllib.request

STANDARDS = [
    {
        "code": "IS 456:2000",
        "filename": "is.456.2000.pdf",
        "url": "https://law.resource.org/pub/in/bis/S03/is.456.2000.pdf",
        "expected_bytes": 7445902,
        "title": "Plain and Reinforced Concrete - Code of Practice",
    },
    {
        "code": "IS 800:2007",
        "filename": "is.800.2007.pdf",
        "url": "https://law.resource.org/pub/in/bis/S03/is.800.2007.pdf",
        "expected_bytes": 11379693,
        "title": "General Construction in Steel - Code of Practice",
    },
    {
        "code": "IS 1893 (Part 1):2002",
        "filename": "is.1893.1.2002.pdf",
        "url": "https://law.resource.org/pub/in/bis/S03/is.1893.1.2002.pdf",
        "expected_bytes": 4018795,
        "title": "Criteria for Earthquake Resistant Design of Structures",
    },
    {
        "code": "IS 875 (Part 3):1987",
        "filename": "is.875.3.1987.pdf",
        "url": "https://law.resource.org/pub/in/bis/S03/is.875.3.1987.pdf",
        "expected_bytes": 4836317,
        "title": "Code of Practice for Design Loads (Wind Loads)",
    },
    {
        "code": "IS 3370 (Part 1):2009",
        "filename": "is.3370.1.2009.pdf",
        "url": "https://law.resource.org/pub/in/bis/S03/is.3370.1.2009.pdf",
        "expected_bytes": 10367614,
        "title": "Concrete Structures for Storage of Liquids",
    },
    {
        "code": "IS 2645:2003",
        "filename": "is.2645.2003.pdf",
        "url": "https://law.resource.org/pub/in/bis/S03/is.2645.2003.pdf",
        "expected_bytes": 1457584,
        "title": "Integral Waterproofing Compounds for Cement Mortar and Concrete",
    },
    {
        "code": "IS 1786:2008",
        "filename": "is.1786.2008.pdf",
        "url": "https://law.resource.org/pub/in/bis/S03/is.1786.2008.pdf",
        "expected_bytes": 1940113,
        "title": "High Strength Deformed Steel Bars and Wires for Concrete Reinforcement",
    },
    {
        "code": "IS 13920:1993",
        "filename": "is.13920.1993.pdf",
        "url": "https://law.resource.org/pub/in/bis/S03/is.13920.1993.pdf",
        "expected_bytes": 2239741,
        "title": "Ductile Detailing of Reinforced Concrete Structures Subjected to Seismic Forces",
    },
]

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_TARGET_DIR = PROJECT_ROOT / "officialBIS"


def verify_pdf_file(path: Path) -> tuple[bool, str]:
    """Verify that a path exists, has non-trivial size, and has %PDF- header."""
    if not path.is_file():
        return False, "File does not exist"
    size = path.stat().st_size
    if size < 100_000:
        return False, f"File size too small ({size} bytes)"
    try:
        with path.open("rb") as f:
            header = f.read(5)
            if header != b"%PDF-":
                return False, f"Invalid PDF header: {header!r}"
    except OSError as exc:
        return False, f"Read error: {exc}"
    return True, f"OK ({size:,} bytes)"


def download_standard(
    standard: dict[str, object],
    target_dir: Path,
    *,
    max_retries: int = 3,
    chunk_size: int = 64 * 1024,
) -> bool:
    code = str(standard["code"])
    filename = str(standard["filename"])
    url = str(standard["url"])
    target_path = target_dir / filename
    temp_path = target_dir / f".{filename}.download.tmp"

    is_valid, reason = verify_pdf_file(target_path)
    if is_valid:
        print(f"[{code}] Already present and verified: {filename} ({reason})")
        return True

    print(f"[{code}] Fetching {filename} from {url}...")
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) SpecCipher/0.2.0",
        "Accept": "application/pdf,*/*",
    }

    for attempt in range(1, max_retries + 1):
        try:
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=30) as response:
                total_bytes = int(response.headers.get("Content-Length", 0))
                downloaded = 0
                hasher = hashlib.sha256()

                with temp_path.open("wb") as out_file:
                    while True:
                        chunk = response.read(chunk_size)
                        if not chunk:
                            break
                        out_file.write(chunk)
                        hasher.update(chunk)
                        downloaded += len(chunk)
                        if total_bytes > 0:
                            pct = downloaded / total_bytes * 100
                            print(
                                f"\r  [{code}] Progress: {downloaded:,} / {total_bytes:,} bytes ({pct:.1f}%)",
                                end="",
                                flush=True,
                            )
                        else:
                            print(
                                f"\r  [{code}] Progress: {downloaded:,} bytes",
                                end="",
                                flush=True,
                            )

                print()

            # Verify downloaded file
            is_valid, err = verify_pdf_file(temp_path)
            if not is_valid:
                raise ValueError(f"Downloaded file failed verification: {err}")

            # Atomically replace target
            if target_path.exists():
                target_path.unlink()
            temp_path.replace(target_path)
            digest = hasher.hexdigest()
            print(f"  [{code}] Successfully downloaded to {filename} (SHA256: {digest[:16]}...)")
            return True

        except (urllib.error.URLError, OSError, ValueError) as exc:
            if temp_path.exists():
                temp_path.unlink(missing_ok=True)
            print(f"\n  [{code}] Attempt {attempt}/{max_retries} failed: {exc}")
            if attempt < max_retries:
                backoff = 2**attempt
                print(f"  Waiting {backoff}s before retry...")
                time.sleep(backoff)

    return False


def check_all(target_dir: Path) -> int:
    print(f"Checking official BIS standards in: {target_dir}")
    all_ok = True
    for item in STANDARDS:
        code = str(item["code"])
        filename = str(item["filename"])
        target_path = target_dir / filename
        ok, msg = verify_pdf_file(target_path)
        status = "PASSED" if ok else "FAILED"
        print(f"  [{status}] {code:25} {filename:22} : {msg}")
        if not ok:
            all_ok = False

    if all_ok:
        print("\nAll 8 core BIS standards present and verified.")
        return 0
    else:
        print("\nSome standards are missing or corrupted.")
        return 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--target-dir",
        type=Path,
        default=DEFAULT_TARGET_DIR,
        help="Target directory for downloaded standards (default: officialBIS/)",
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="Only check existing files in target-dir without downloading",
    )
    args = parser.parse_args(argv)

    target_dir = args.target_dir.resolve()
    target_dir.mkdir(parents=True, exist_ok=True)

    if args.check:
        return check_all(target_dir)

    print(f"Target directory: {target_dir}")
    success_count = 0
    for std in STANDARDS:
        if download_standard(std, target_dir):
            success_count += 1

    print(f"\nSummary: {success_count}/{len(STANDARDS)} standards downloaded/verified.")
    if success_count == len(STANDARDS):
        return check_all(target_dir)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

