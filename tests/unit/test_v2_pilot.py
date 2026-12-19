from types import SimpleNamespace

from scripts.run_v2_pilot import run_text


def test_matching_standard_with_wrong_citation_fails_pilot_case():
    case = {
        "kind": "match",
        "input": "Concrete sample strength acceptance",
        "evidence": {
            "code": "IS 456",
            "source_file": "456.pdf",
            "pages": [42],
            "sections": [["15.3", "15.4"], ["16.1"]],
        },
    }
    evidence = [
        {
            "source_file": "ref",
            "section_number": section,
            "chunk_id": section,
            "absolute_page_start": page,
            "absolute_page_end": page,
        }
        for section, page in (("15.4", 42), ("16.1", 41))
    ]

    def post(*_args, **_kwargs):
        return SimpleNamespace(
            status_code=200,
            json={
                "result_state": "recommendations",
                "recommendations": [{"standard_id": {"code": "IS 456"}, "evidence": evidence}],
            },
        )

    client = SimpleNamespace(post=post)
    result = run_text(client, case, {"ref": "456.pdf"}, None)
    assert result["expected_rank"] == 1
    assert not result["passed"]
    evidence[1].update(absolute_page_start=42, absolute_page_end=42)
    assert run_text(client, case, {"ref": "456.pdf"}, None)["passed"]
