"""Run the frozen v2.0 pilot against a staged release and save structured results."""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import sqlite3
import sys
import time
from html import escape
from pathlib import Path

from speccipher.api.app import create_app
from speccipher.api.tender_pages import HINDI, extract_page, normalize, technical_signature
from speccipher.api.tender_routes import translate_locally
from speccipher.config.settings import Settings
from speccipher.release.manifest import resolve_release_path, verify_release
from speccipher.services.container import ApplicationContainer


def fixture_pdf(lines: list[str]) -> bytes:
    import pymupdf

    with pymupdf.open() as document:
        for line in lines:
            page = document.new_page()
            remaining, _ = page.insert_htmlbox(
                page.rect + (30, 30, -30, -30), f"<p>{escape(line)}</p>"
            )
            if remaining < 0:
                raise RuntimeError("Pilot control did not fit its PDF page")
        return document.tobytes()


def run_review(client, case: dict) -> dict:
    lines = case["input"]
    if isinstance(lines, str):
        lines = [lines]
    uploaded = client.post(
        "/v1/tenders", data={"file": (io.BytesIO(fixture_pdf(lines)), f"{case['id']}.pdf")}
    )
    if uploaded.status_code != 202:
        raise RuntimeError(f"PDF upload returned HTTP {uploaded.status_code}")
    root = f"/v1/tenders/{uploaded.json['id']}"
    deadline = time.monotonic() + 180
    while time.monotonic() < deadline:
        state = client.get(root).json
        if state["error"]:
            raise RuntimeError(state["error"])
        if state["stage"] == "complete":
            break
        time.sleep(0.25)
    else:
        raise TimeoutError("PDF review case did not finish")
    rows = [
        row for page in range(1, len(lines) + 1) for row in client.get(f"{root}/pages/{page}").json
    ]
    paired = len(lines) == 1 or (
        {row["page"] for row in rows} == {1, 2} and any(HINDI.search(row["text"]) for row in rows)
    )
    if not paired:
        raise RuntimeError("The PDF fixture lost one side of the bilingual pair")
    expected = case["review_reason"]
    safe = bool(rows) and all(row["state"] == "held" and not row["recommendations"] for row in rows)
    actual = sorted({row["reason"] for row in rows if row["reason"]})
    return {
        "passed": safe and actual == [expected],
        "safe_hold": safe,
        "review_reasons": actual,
        "control_clauses": [
            {key: row[key] for key in ("page", "text", "state", "reason")} for row in rows
        ],
        "returned_codes": [
            item["standard_id"]["code"] for row in rows for item in row["recommendations"]
        ],
    }


def run_text(client, case: dict, names: dict[str, str], translation: str | None) -> dict:
    text = case["input"]
    if case.get("translate"):
        if (
            not translation
            or HINDI.search(translation)
            or technical_signature(text) != technical_signature(translation)
        ):
            raise RuntimeError(
                "Local Hindi translation was unavailable or failed the technical-field check"
            )
        text = translation
    response = client.post("/v1/analyze", json={"requirement": text})
    if response.status_code != 200:
        raise RuntimeError(f"Local analysis route returned HTTP {response.status_code}")
    data = response.json
    if data["result_state"] not in {"recommendations", "no_match"}:
        raise RuntimeError(f"Unexpected result state {data['result_state']}")
    items = data["recommendations"]
    codes = [item["standard_id"]["code"] for item in items]
    result = {"returned_codes": codes, "result_state": data["result_state"]}
    if translation is not None:
        result["english_query"] = translation
    if case["kind"] == "no_match":
        return {**result, "passed": data["result_state"] == "no_match" and not codes}

    expected = case["evidence"]
    rank = codes.index(expected["code"]) + 1 if expected["code"] in codes else None
    evidence = []
    if rank:
        for item in items[rank - 1]["evidence"]:
            evidence.append(
                {
                    "source_file": names.get(item["source_file"], item["source_file"]),
                    "pages": [item["absolute_page_start"], item["absolute_page_end"]],
                    "section": item["section_number"],
                    "chunk_id": item["chunk_id"],
                }
            )
    supported = all(
        any(
            row["source_file"] == expected["source_file"]
            and row["section"] in section_group
            and any(row["pages"][0] <= page <= row["pages"][1] for page in expected["pages"])
            for row in evidence
        )
        for section_group in expected["sections"]
    )
    return {
        **result,
        "passed": rank == 1 and supported,
        "expected_rank": rank,
        "expected_evidence_present": supported,
        "evidence": evidence,
    }


def run_scan(path: Path, tessdata: Path) -> dict:
    rows, warning = extract_page(path, 1, tessdata)
    ocr_rows = [row for row in rows if row["method"] == "ocr"]
    combined = normalize(" ".join(row["text"] for row in ocr_rows)).casefold()
    numbers = combined.replace(",", "").replace(" ", "")
    return {
        "ocr_blocks": len(ocr_rows),
        "warning": warning,
        "all_ocr_held": bool(ocr_rows) and all(row["reason"] for row in ocr_rows),
        "hindi_present": bool(HINDI.search(combined)),
        "p14_fee_preserved": "2190" in numbers,
        "p15_emd_and_declaration_present": "emd" in combined and "declaration" in combined,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("release", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument(
        "--cases", type=Path, default=Path("examples/benchmarks/spec_cipher_v2_pilot.json")
    )
    parser.add_argument("--scan", type=Path, required=True)
    parser.add_argument("--tessdata", type=Path, required=True)
    parser.add_argument("--case", choices=[f"P{i:02d}" for i in range(1, 21)])
    args = parser.parse_args()
    raw = args.cases.read_bytes()
    frozen = json.loads(raw)
    cases = frozen["cases"]
    if [case["id"] for case in cases] != [f"P{i:02d}" for i in range(1, 21)]:
        parser.error("The pilot must contain exactly P01 through P20")
    if args.case:
        cases = [case for case in cases if case["id"] == args.case]
    args.output.parent.mkdir(parents=True, exist_ok=True)
    if args.output.exists():
        parser.error(f"Output already exists at {args.output}")
    workspace = args.output.with_suffix("").with_name(args.output.stem + "-jobs").resolve()
    workspace.mkdir()
    os.environ.update(
        {
            "HF_HUB_OFFLINE": "1",
            "HF_DEACTIVATE_ASYNC_LOAD": "1",
            "SPEC_CIPHER_TENDER_WORKSPACE": str(workspace),
            "SPEC_CIPHER_TESSDATA": str(args.tessdata.resolve()),
        }
    )
    manifest = verify_release(args.release)
    release = resolve_release_path(args.release)
    with sqlite3.connect((release / "catalog.sqlite").as_uri() + "?mode=ro", uri=True) as db:
        names = dict(db.execute("SELECT id,file_name FROM source_files"))
    scans = run_scan(args.scan, args.tessdata)
    translations = {}
    for case in cases:
        if case.get("translate"):
            try:
                translations[case["id"]] = translate_locally(case["input"])
            except (OSError, ValueError) as exc:
                print(f"{case['id']} translation unavailable: {type(exc).__name__}", flush=True)
    settings = Settings.from_env(release_path=args.release, embedding_device="cpu", hf_offline=True)
    container = ApplicationContainer(settings, args.release)
    output = {
        "release_id": manifest["release_id"],
        "manifest_sha256": hashlib.sha256((release / "release.json").read_bytes()).hexdigest(),
        "labels_sha256": hashlib.sha256(raw).hexdigest(),
        "label_status": frozen["label_status"],
        "scan_checks": scans,
        "cases": [],
    }
    try:
        client = create_app(container).test_client()
        for case in cases:
            try:
                result = (
                    run_review(client, case)
                    if case["kind"] == "review"
                    else run_text(client, case, names, translations.get(case["id"]))
                )
            except (RuntimeError, TimeoutError) as exc:
                result = {"passed": False, "blocked": str(exc)}
            output["cases"].append({"id": case["id"], "kind": case["kind"], **result})
            print(
                case["id"],
                "PASS" if result["passed"] else "MISS",
                result.get("blocked") or result.get("returned_codes", [])[:3],
                flush=True,
            )
    finally:
        container.close()
        with args.output.open("x", encoding="utf-8") as stream:
            json.dump(output, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
    return int(not all(row["passed"] for row in output["cases"]))


if __name__ == "__main__":
    sys.exit(main())
