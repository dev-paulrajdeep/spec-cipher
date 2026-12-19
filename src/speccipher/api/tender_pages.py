"""Extract pages and identify material discrepancies before recommendation."""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from speccipher.api.tender import _PDF_LOCK, TenderInputError

MAX_JOB_BYTES = 100_000_000
MAX_JOB_PAGES = 500
MAX_PIXELS = 24_000_000
HINDI = re.compile(r"[\u0900-\u097f]")
CLAUSE_NUMBER = re.compile(r"^\s*(?:(?:clause|खंड)\s+)?(\d+(?:\.\d+)+)(?=[\s.)])", re.I)
_NUMBER = re.compile(r"(?<!\w)[+-]?\d+(?:[.,]\d+)*%?")
_UNIT = re.compile(r"(?<=\d)\s*((?:mm|cm|m|km|mpa|kpa|pa|kn|kg|n)(?:²|³|\^[23])?)(?!\w)", re.I)
_GRADE = re.compile(r"\b(?:fe|m)\s*\d+[a-z]*\b", re.I)
_STANDARD = re.compile(r"\b(?:is|sp|irc|nbc|iso|astm)\s*[: -]?\s*\d+\b", re.I)
_NEGATIVE = re.compile(r"\b(?:not|never|prohibited|नहीं|निषिद्ध)\b", re.I)


def normalize(text: str) -> str:
    return "".join(str(unicodedata.decimal(c)) if c.isdecimal() else c for c in text)


def technical_signature(text: str) -> tuple:
    text = normalize(text).lower()
    for hindi, english in (
        ("मिलीमीटर", "mm"),
        ("मिमी", "mm"),
        ("सेंटीमीटर", "cm"),
        ("मीटर", "m"),
        ("किलोग्राम", "kg"),
        ("मेगापास्कल", "mpa"),
    ):
        text = text.replace(hindi, english)
    return (
        tuple(_NUMBER.findall(text)),
        tuple(unit.replace("²", "^2").replace("³", "^3") for unit in _UNIT.findall(text)),
        tuple(g.replace(" ", "") for g in _GRADE.findall(text)),
        tuple(re.sub(r"[\s:-]", "", code) for code in _STANDARD.findall(text)),
        bool(_NEGATIVE.search(text) or "नहीं" in text or "निषिद्ध" in text),
    )


@contextmanager
def open_tender_pdf(path: Path) -> Iterator[Any]:
    try:
        import pymupdf
    except ImportError as error:
        raise TenderInputError("PDF support requires the project build extra.", 503) from error
    try:
        with _PDF_LOCK, pymupdf.open(path, filetype="pdf") as document:
            if not document.is_pdf or not 1 <= document.page_count <= MAX_JOB_PAGES:
                raise TenderInputError(f"Upload a PDF with 1 to {MAX_JOB_PAGES} pages.")
            if document.needs_pass:
                raise TenderInputError("Upload an unlocked copy of the PDF.")
            yield document
    except pymupdf.FileDataError as error:
        raise TenderInputError("The PDF is unreadable.") from error


def extract_page(
    path: Path, page_number: int, tessdata: Path | None
) -> tuple[list[dict], str | None]:
    import pymupdf

    with open_tender_pdf(path) as document:
        page = document[page_number - 1]
        flags = pymupdf.TEXTFLAGS_DICT & ~pymupdf.TEXT_PRESERVE_IMAGES
        content = page.get_text("dict", flags=flags, sort=True)["blocks"]
        images = page.get_image_info()
        warning = None
        used_ocr = False
        if images or not content:
            dpi = 200
            pixels = page.rect.width * page.rect.height * (dpi / 72) ** 2
            if pixels > MAX_PIXELS or any(i["height"] * i["width"] > MAX_PIXELS for i in images):
                warning = "This page exceeds the OCR raster limit. Review the original page."
            elif not tessdata or not all(
                (tessdata / f"{lng}.traineddata").is_file() for lng in ("eng", "hin")
            ):
                warning = "Local English and Hindi OCR data is missing. Review the original page."
            else:
                try:
                    textpage = page.get_textpage_ocr(
                        flags=flags,
                        language="eng+hin",
                        dpi=dpi,
                        full=not content,
                        tessdata=str(tessdata),
                    )
                    content = page.get_text("dict", textpage=textpage, sort=True)["blocks"]
                    used_ocr = True
                except (RuntimeError, ValueError):
                    warning = "Local OCR could not read this page. Review the original page."
        rows = []
        for block in content:
            lines = block.get("lines", [])
            spans = [span for line in lines for span in line["spans"]]
            value = " ".join(
                "".join(span["text"] for span in line["spans"]).strip() for line in lines
            ).strip()
            if not value:
                continue
            ocr = used_ocr and any("GlyphLessFont" in span["font"] for span in spans)
            reason = "ocr_unverified" if ocr else None
            box = pymupdf.Rect(block["bbox"])
            if box.get_area() and any(
                (box & pymupdf.Rect(image["bbox"])).get_area() >= box.get_area() / 2
                for image in images
            ):
                reason = reason or "text_needs_review"
            if "\ufffd" in value or len(value) > 4000:
                reason = reason or "text_needs_review"
            label = CLAUSE_NUMBER.match(normalize(value))
            rows.append(
                {
                    "text": value,
                    "method": "ocr" if ocr else "native",
                    "label": label.group(1) if label else None,
                    "hindi": bool(HINDI.search(value)),
                    "reason": reason,
                }
            )
        if not rows:
            warning = warning or "No readable text was found on this page."
        return rows, warning


def preview_page(path: Path, page: int) -> bytes:
    import pymupdf

    with open_tender_pdf(path) as document:
        source = document[page - 1]
        scale = min(2.0, 1400 / max(source.rect.width, source.rect.height, 1))
        return source.get_pixmap(matrix=pymupdf.Matrix(scale, scale), alpha=False).tobytes("png")
