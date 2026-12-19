"""Local PDF jobs with durable page and clause checkpoints."""

from __future__ import annotations

import json
import logging
import sqlite3
from collections import defaultdict
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from functools import lru_cache
from pathlib import Path
from threading import Lock, Thread
from typing import BinaryIO
from uuid import uuid4

from speccipher.api.tender import TenderInputError
from speccipher.api.tender_pages import (
    HINDI,
    MAX_JOB_BYTES,
    extract_page,
    open_tender_pdf,
    technical_signature,
)

_SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs (
    id TEXT PRIMARY KEY, filename TEXT NOT NULL, release TEXT NOT NULL,
    total INTEGER NOT NULL, next_page INTEGER NOT NULL DEFAULT 1,
    stage TEXT NOT NULL DEFAULT 'extracting', paused INTEGER NOT NULL DEFAULT 0,
    error TEXT, created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS pages (
    job TEXT NOT NULL, number INTEGER NOT NULL, warning TEXT,
    PRIMARY KEY (job, number)
);
CREATE TABLE IF NOT EXISTS clauses (
    id INTEGER PRIMARY KEY, job TEXT NOT NULL, page INTEGER NOT NULL,
    text TEXT NOT NULL, method TEXT NOT NULL, label TEXT, hindi INTEGER NOT NULL,
    reason TEXT, approved TEXT, translation TEXT, recommendations TEXT,
    state TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS clauses_job_state ON clauses(job, state, id);
CREATE INDEX IF NOT EXISTS clauses_job_page ON clauses(job, page, id);
"""
logger = logging.getLogger(__name__)


class TenderWorkspace:
    def __init__(
        self,
        root: Path,
        release: str,
        tessdata: Path | None,
        analyze: Callable[[str], list[dict]],
        translate: Callable[[str], str],
    ) -> None:
        self.root = root
        self.release = release
        self.tessdata = tessdata
        self.analyze = analyze
        self.translate = translate
        self._guard = Lock()
        self._worker: Thread | None = None
        self._active_job: str | None = None
        self._recommendations = lru_cache(maxsize=128)(self._analyze_clause)
        root.mkdir(parents=True, exist_ok=True)
        with self.connection() as db:
            db.executescript(_SCHEMA)

    @contextmanager
    def connection(self) -> Iterator[sqlite3.Connection]:
        db = sqlite3.connect(self.root / "tenders.sqlite", timeout=10)
        db.row_factory = sqlite3.Row
        try:
            with db:
                yield db
        finally:
            db.close()

    def pdf(self, job_id: str) -> Path:
        return self.root / f"{job_id}.pdf"

    def submit(self, filename: str, stream: BinaryIO) -> str:
        job_id = uuid4().hex
        path = self.pdf(job_id)
        output = path.open("xb")
        try:
            with output:
                size = 0
                while block := stream.read(1024 * 1024):
                    if not size and b"%PDF-" not in block[:1024]:
                        raise TenderInputError("Upload a PDF document.")
                    size += len(block)
                    if size > MAX_JOB_BYTES:
                        raise TenderInputError("The PDF exceeds 100 MB.", 413)
                    output.write(block)
            with open_tender_pdf(path) as document:
                pages = document.page_count
            with self.connection() as db:
                db.execute(
                    "INSERT INTO jobs(id, filename, release, total) VALUES (?, ?, ?, ?)",
                    (
                        job_id,
                        filename.replace("\\", "/").rsplit("/", 1)[-1][:255],
                        self.release,
                        pages,
                    ),
                )
        except Exception:
            path.unlink(missing_ok=True)
            raise
        self.start()
        return job_id

    def start(self) -> None:
        with self._guard:
            if self._worker is None or not self._worker.is_alive():
                self._worker = Thread(target=self._run, name="tender-workspace", daemon=True)
                self._worker.start()

    def _run(self) -> None:
        # This separate database supplies a cross-process worker lock. It
        # never locks the checkpoint database while OCR or inference runs.
        lease = sqlite3.connect(self.root / "worker.sqlite", timeout=0)
        try:
            try:
                lease.execute("BEGIN EXCLUSIVE")
            except sqlite3.OperationalError:
                return
            while True:
                with self._guard, self.connection() as db:
                    job = db.execute(
                        "SELECT * FROM jobs WHERE paused=0 AND error IS NULL AND release=? "
                        "AND stage IN ('extracting', 'analyzing') ORDER BY rowid LIMIT 1",
                        (self.release,),
                    ).fetchone()
                    self._active_job = job["id"] if job else None
                if job is None:
                    return
                try:
                    self._step(job)
                except Exception:
                    logger.exception("Tender job %s stopped", job["id"])
                    with self.connection() as db:
                        db.execute(
                            "UPDATE jobs SET error=? WHERE id=?",
                            ("Processing stopped. Resume to retry the saved step.", job["id"]),
                        )
                finally:
                    with self._guard:
                        self._active_job = None
        finally:
            lease.close()

    def _analyze_clause(self, _job_id: str, text: str) -> str:
        # Exact text in one job uses the same release and analyzer. Each
        # occurrence still keeps its own page, review state and checkpoint.
        return json.dumps(self.analyze(text), ensure_ascii=False)

    def _step(self, job: sqlite3.Row) -> None:
        job_id = job["id"]
        if job["stage"] == "extracting":
            page = job["next_page"]
            if page > job["total"]:
                self._prepare_analysis(job_id)
                return
            rows, warning = extract_page(self.pdf(job_id), page, self.tessdata)
            with self.connection() as db:
                db.execute("INSERT INTO pages VALUES (?, ?, ?)", (job_id, page, warning))
                for row in rows:
                    db.execute(
                        "INSERT INTO clauses(job,page,text,method,label,hindi,reason,state)"
                        " VALUES(?,?,?,?,?,?,?,?)",
                        (
                            job_id,
                            page,
                            row["text"],
                            row["method"],
                            row["label"],
                            row["hindi"],
                            row["reason"],
                            "held" if row["reason"] else "queued",
                        ),
                    )
                db.execute("UPDATE jobs SET next_page=? WHERE id=?", (page + 1, job_id))
            return

        with self.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            clause = db.execute(
                "SELECT * FROM clauses WHERE job=? AND state='queued' ORDER BY id LIMIT 1",
                (job_id,),
            ).fetchone()
            if clause is None:
                db.execute("UPDATE jobs SET stage='complete' WHERE id=?", (job_id,))
                return
        original = clause["text"]
        text = clause["approved"] or original
        translation = None
        if HINDI.search(text):
            try:
                translation = self.translate(text)
            except (OSError, ValueError):
                translation = None
            if (
                not translation
                or not translation.strip()
                or len(translation) > 4000
                or HINDI.search(translation)
                or technical_signature(text) != technical_signature(translation)
            ):
                with self.connection() as db:
                    db.execute(
                        "UPDATE clauses SET state='held', reason='translation_needs_review', "
                        "translation=? WHERE id=?",
                        (translation, clause["id"]),
                    )
                return
            text = translation
        recommendations = self._recommendations(job_id, text)
        with self.connection() as db:
            db.execute(
                "UPDATE clauses SET state='analyzed', translation=?, recommendations=? WHERE id=?",
                (translation, recommendations, clause["id"]),
            )

    def _prepare_analysis(self, job_id: str) -> None:
        with self.connection() as db:
            groups: dict[str, list[sqlite3.Row]] = defaultdict(list)
            for row in db.execute(
                "SELECT id,label,text,hindi FROM clauses WHERE job=? AND label IS NOT NULL",
                (job_id,),
            ):
                groups[row["label"]].append(row)
            for rows in groups.values():
                if {row["hindi"] for row in rows} == {0, 1}:
                    reason = (
                        "bilingual_conflict"
                        if len({technical_signature(row["text"]) for row in rows}) > 1
                        else "bilingual_needs_review"
                    )
                    db.executemany(
                        "UPDATE clauses SET state='held', reason=? WHERE id=?",
                        [(reason, row["id"]) for row in rows],
                    )
            db.execute("UPDATE jobs SET stage='analyzing' WHERE id=?", (job_id,))

    def jobs(self) -> list[dict]:
        with self.connection() as db:
            return [dict(r) for r in db.execute("SELECT * FROM jobs ORDER BY rowid DESC")]

    def job(self, job_id: str) -> dict | None:
        with self._guard, self.connection() as db:
            row = db.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone()
            if row is None:
                return None
            counts = dict(
                db.execute(
                    "SELECT state, COUNT(*) FROM clauses WHERE job=? GROUP BY state",
                    (job_id,),
                ).fetchall()
            )
            warnings = [
                dict(r)
                for r in db.execute(
                    "SELECT number, warning FROM pages WHERE job=? AND warning IS NOT NULL ORDER BY number",
                    (job_id,),
                )
            ]
            return {
                **dict(row),
                "counts": counts,
                "warnings": warnings,
                "pause_pending": bool(row["paused"] and self._active_job == job_id),
            }

    def clauses(self, job_id: str, page: int) -> list[dict]:
        with self.connection() as db:
            rows = db.execute(
                "SELECT * FROM clauses WHERE job=? AND page=? ORDER BY id", (job_id, page)
            ).fetchall()
            output = []
            for row in rows:
                item = dict(row)
                item["recommendations"] = json.loads(row["recommendations"] or "[]")
                if (
                    row["reason"] in {"bilingual_conflict", "bilingual_needs_review"}
                    and row["label"]
                ):
                    item["alternatives"] = [
                        dict(peer)
                        for peer in db.execute(
                            "SELECT page,text FROM clauses WHERE job=? AND label=? AND hindi<>?",
                            (job_id, row["label"], row["hindi"]),
                        )
                    ]
                output.append(item)
            return output

    def approve(self, job_id: str, clause_id: int, value: str) -> bool:
        with self.connection() as db:
            result = db.execute(
                "UPDATE clauses SET approved=?, state='queued' WHERE job=? AND id=? AND state='held' "
                "AND EXISTS (SELECT 1 FROM jobs WHERE id=? AND stage<>'extracting' AND release=?)",
                (value, job_id, clause_id, job_id, self.release),
            )
            if result.rowcount != 1:
                return False
            db.execute("UPDATE jobs SET stage='analyzing' WHERE id=?", (job_id,))
        self.start()
        return True

    def pause(self, job_id: str, paused: bool) -> None:
        with self._guard, self.connection() as db:
            db.execute(
                "UPDATE jobs SET paused=?, error=CASE WHEN ? THEN error ELSE NULL END "
                "WHERE id=? AND release=?",
                (paused, paused, job_id, self.release),
            )
        if not paused:
            self.start()
