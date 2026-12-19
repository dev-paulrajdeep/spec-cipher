"""Bounded text extraction for the tender analysis endpoint."""

from __future__ import annotations

import re
from threading import Lock
from typing import NamedTuple

MAX_UPLOAD_BYTES = 10 * 1024 * 1024
MAX_PAGES = 100
MAX_CLAUSES = 100
MAX_CLAUSE_CHARACTERS = 4000
_PDF_LOCK = Lock()
_PARAGRAPH_BREAK = re.compile(r"\n[^\S\n]*\n")


class TenderInputError(ValueError):
    def __init__(self, message: str, status: int = 422) -> None:
        super().__init__(message)
        self.status = status


class TenderClause(NamedTuple):
    text: str
    page: int | None


class Tender(NamedTuple):
    clauses: list[TenderClause]
    page_count: int | None
    pages_without_text: list[int]


def _append_clauses(
    clauses: list[TenderClause], text: str, page: int | None
) -> None:
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    for paragraph in _PARAGRAPH_BREAK.split(text):
        paragraph = " ".join(paragraph.split())
        if not paragraph:
            continue
        if len(paragraph) > MAX_CLAUSE_CHARACTERS:
            raise TenderInputError(
                f"Each paragraph or PDF text block must fit within {MAX_CLAUSE_CHARACTERS} characters.",
                413,
            )
        if len(clauses) >= MAX_CLAUSES:
            raise TenderInputError(f"Tender exceeds the limit of {MAX_CLAUSES} clauses.", 413)
        clauses.append(TenderClause(paragraph, page))


def tender_from_text(text: str) -> Tender:
    clauses: list[TenderClause] = []
    _append_clauses(clauses, text, None)
    if not clauses:
        raise TenderInputError("Document text must not be empty.", 400)
    return Tender(clauses, None, [])


def tender_from_pdf(data: bytes) -> Tender:
    if b"%PDF-" not in data[:1024]:
        raise TenderInputError("The uploaded file is not a PDF.")
    try:
        import pymupdf
    except ImportError as error:
        raise TenderInputError("PDF support requires the project build extra.", 503) from error

    clauses: list[TenderClause] = []
    pages_without_text: list[int] = []
    try:
        # MuPDF access is serialized in the threaded serving process.
        with _PDF_LOCK, pymupdf.open(stream=data, filetype="pdf") as document:
            if not document.is_pdf or document.page_count < 1:
                raise TenderInputError("The uploaded PDF has no pages.")
            if document.needs_pass:
                raise TenderInputError("Upload an unlocked copy of the PDF.")
            page_count = document.page_count
            if page_count > MAX_PAGES:
                raise TenderInputError(f"PDF exceeds the limit of {MAX_PAGES} pages.", 413)
            for page_index in range(page_count):
                page = page_index + 1
                start = len(clauses)
                for block in document.load_page(page_index).get_text("blocks", sort=True):
                    if block[6] == 0:
                        _append_clauses(clauses, block[4], page)
                if len(clauses) == start:
                    pages_without_text.append(page)
    except pymupdf.FileDataError as error:
        raise TenderInputError("The uploaded PDF is empty, damaged or unreadable.") from error

    if not clauses:
        raise TenderInputError("PDF has no extractable text. Run OCR and retry, or submit text.")
    return Tender(clauses, page_count, pages_without_text)
