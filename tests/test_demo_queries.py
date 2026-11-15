from __future__ import annotations

import importlib
import sys

import pytest
from backend.qwen_reasoning import ExplanationOutcome

pytestmark = pytest.mark.e2e


@pytest.fixture(scope="module")
def app_module():
    sys.modules.pop("backend.app", None)
    return importlib.import_module("backend.app")


@pytest.mark.parametrize(
    ("query", "expected_state", "expected_standard"),
    (
        ("general-purpose centrifugal pumps for industrial water service", "no_match", None),
        ("centrifugal pumps", "no_match", None),
        ("induction motors", "no_match", None),
        ("quantum satellite launch licensing", "no_match", None),
        ("industrial pumps", "no_match", None),
        ("plain and reinforced concrete code of practice", "recommendations", "IS 456"),
        ("concrete structures for storage of liquids and water tanks", "recommendations", "IS 3370 (Part 1)"),
        ("integral waterproofing compounds for cement mortar and concrete", "recommendations", "IS 2645"),
    ),
)
def test_demo_queries_respect_source_corpus_applicability(
    query: str,
    expected_state: str,
    expected_standard: str | None,
    app_module,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Only queries aligned with the current officialBIS-derived standards are recommended."""
    monkeypatch.setattr(
        app_module.qwen_reasoner,
        "explain",
        lambda *_args, **_kwargs: ExplanationOutcome(None),
    )
    response = app_module.app.test_client().post("/get_result", json={"user_input": query})

    assert response.status_code == 200
    payload = response.get_json()
    assert payload["result_state"] == expected_state
    if expected_state == "no_match":
        assert payload["recommendations"] == []
        assert "No sufficiently supported" in payload["warnings"][0]
    else:
        assert payload["recommendations"]
        assert payload["recommendations"][0]["standard_number"] == expected_standard
