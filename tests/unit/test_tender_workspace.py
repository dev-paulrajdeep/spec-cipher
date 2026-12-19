import io
import time
from threading import Event

import pytest
from flask import Flask

from speccipher.api import tender_workspace
from speccipher.api.tender_pages import technical_signature
from speccipher.api.tender_routes import tender_routes

pymupdf = pytest.importorskip("pymupdf")


def fixture_pdf() -> bytes:
    with pymupdf.open() as document:
        for text in (
            "2.1 Minimum concrete cover is 25 mm.",
            "2.1 न्यूनतम कंक्रीट कवर ३५ मिमी।",
            "Wind loads on buildings and structures.",
        ):
            page = document.new_page()
            page.insert_htmlbox(pymupdf.Rect(50, 50, 550, 680), f"<p>{text}</p>")
        return document.tobytes()


def make_app(analyze):
    app = Flask(__name__)
    app.register_blueprint(tender_routes(lambda: "test-release", analyze))
    return app


def wait_for(client, identifier, condition):
    deadline = time.monotonic() + 8
    while time.monotonic() < deadline:
        job = client.get(f"/v1/tenders/{identifier}").json
        if condition(job):
            return job
        time.sleep(0.02)
    pytest.fail(f"Job did not reach expected state: {job}")


def test_saved_job_resumes_without_reprocessing_and_holds_conflicts(tmp_path, monkeypatch):
    monkeypatch.setenv("SPEC_CIPHER_TENDER_WORKSPACE", str(tmp_path))
    seen = []

    def analyzer(text):
        seen.append(text)
        if len(seen) == 1:
            raise RuntimeError("Simulated worker interruption at a saved clause")
        return [{"test": text}]

    first = make_app(analyzer).test_client()
    response = first.post("/v1/tenders", data={"file": (io.BytesIO(fixture_pdf()), "tender.pdf")})
    assert response.status_code == 202
    job_id = response.json["id"]
    job = wait_for(first, job_id, lambda job: job["error"])
    assert job["next_page"] == 4
    assert job["counts"] == {"held": 2, "queued": 1}

    second = make_app(analyzer).test_client()
    root = f"/v1/tenders/{job_id}"
    clause = second.get(f"{root}/pages/1").json[0]
    assert clause["reason"] == "bilingual_conflict"
    assert clause["alternatives"][0]["page"] == 2
    assert not clause["recommendations"]
    assert second.get(f"{root}/pages/1/preview").mimetype == "image/png"
    assert second.post(f"{root}/control", json={"action": "resume"}).status_code == 200
    assert wait_for(second, job_id, lambda job: job["stage"] == "complete")["counts"] == {
        "held": 2,
        "analyzed": 1,
    }
    assert len(seen) == 2

    corrected = "2.1 Minimum concrete cover is 25 mm."
    path = f"{root}/clauses/{clause['id']}/approve"
    assert second.post(path, json={"text": corrected}).status_code == 200
    assert wait_for(second, job_id, lambda job: job["stage"] == "complete")["counts"] == {
        "held": 1,
        "analyzed": 2,
    }
    third = make_app(analyzer).test_client()
    saved = third.get(f"{root}/pages/1").json[0]
    assert saved["approved"] == corrected
    assert saved["recommendations"] == [{"test": corrected}]
    assert third.post(path, json={"text": corrected}).status_code == 409


def test_rejects_cross_site_upload_and_invalid_pdf(tmp_path, monkeypatch):
    monkeypatch.setenv("SPEC_CIPHER_TENDER_WORKSPACE", str(tmp_path))
    client = make_app(lambda _: []).test_client()
    assert client.get("/v1/tenders", headers={"Origin": "https://example.com"}).status_code == 403
    assert client.get("/v1/tenders", headers={"Host": "untrusted.example"}).status_code == 403
    bad = client.post("/v1/tenders", data={"file": (io.BytesIO(b"hello"), "fake.pdf")})
    assert bad.status_code == 422
    assert client.get("/v1/tenders").json == []


def test_technical_signature_normalizes_hindi_values_and_preserves_units():
    assert technical_signature("२५ मिमी") == technical_signature("25 mm")
    assert technical_signature("२५ मिमी") != technical_signature("25 cm")
    assert technical_signature("२५ मिमी") != technical_signature("35 mm")
    assert technical_signature("25 mm²") != technical_signature("25 mm")
    assert technical_signature("IS 875") != technical_signature("SP 875")


def test_page_limit_rejects_501_pages_before_queueing(tmp_path, monkeypatch):
    monkeypatch.setenv("SPEC_CIPHER_TENDER_WORKSPACE", str(tmp_path))
    with pymupdf.open() as pdf:
        for _ in range(501):
            pdf.new_page()
        content = pdf.tobytes()
    client = make_app(lambda _: []).test_client()
    result = client.post("/v1/tenders", data={"file": (io.BytesIO(content), "large.pdf")})
    assert result.status_code == 422
    assert "500 pages" in result.json["error"]
    assert client.get("/v1/tenders").json == []


def test_interrupted_extraction_restarts_at_first_unsaved_page(tmp_path, monkeypatch):
    monkeypatch.setenv("SPEC_CIPHER_TENDER_WORKSPACE", str(tmp_path))
    original = tender_workspace.extract_page
    attempts = []

    def extract(path, page, tessdata):
        attempts.append(page)
        if attempts == [1, 2]:
            raise RuntimeError("Interrupted page")
        return original(path, page, tessdata)

    monkeypatch.setattr(tender_workspace, "extract_page", extract)
    client = make_app(lambda _: []).test_client()
    submitted = client.post("/v1/tenders", data={"file": (io.BytesIO(fixture_pdf()), "tender.pdf")})
    identifier = submitted.json["id"]
    failed = wait_for(client, identifier, lambda job: job["error"])
    assert failed["next_page"] == 2
    restarted = make_app(lambda _: []).test_client()
    restarted.post(f"/v1/tenders/{identifier}/control", json={"action": "resume"})
    job = wait_for(restarted, identifier, lambda job: job["stage"] == "complete")
    assert attempts == [1, 2, 2, 3]
    assert job["next_page"] == 4
    assert job["counts"] == {"analyzed": 1, "held": 2}


def test_pause_reports_in_flight_step_and_identical_clauses_share_inference(tmp_path, monkeypatch):
    monkeypatch.setenv("SPEC_CIPHER_TENDER_WORKSPACE", str(tmp_path))
    entered, finish = Event(), Event()
    calls = []

    def analyze(text):
        calls.append(text)
        entered.set()
        assert finish.wait(5)
        return []

    with pymupdf.open() as pdf:
        for _ in range(3):
            pdf.new_page().insert_text((40, 60), "Wind loads on buildings and structures.")
        payload = pdf.tobytes()
    client = make_app(analyze).test_client()
    response = client.post("/v1/tenders", data={"file": (io.BytesIO(payload), "repeat.pdf")})
    job_id = response.json["id"]
    root = f"/v1/tenders/{job_id}"
    try:
        assert entered.wait(5)
        client.post(f"{root}/control", json={"action": "pause"})
        assert client.get(root).json.get("pause_pending") is True
    finally:
        finish.set()
    paused = wait_for(client, job_id, lambda job: not job["pause_pending"])
    assert paused["counts"] == {"analyzed": 1, "queued": 2}
    client.post(f"{root}/control", json={"action": "resume"})
    assert wait_for(client, job_id, lambda job: job["stage"] == "complete")["counts"] == {
        "analyzed": 3
    }
    assert calls == ["Wind loads on buildings and structures."]
