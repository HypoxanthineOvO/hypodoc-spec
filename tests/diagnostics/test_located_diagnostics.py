from __future__ import annotations

import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
FIXTURES = ROOT / "fixtures" / "m2"
EXPECTED = ROOT / "fixtures" / "expected" / "m2"


def _validate(public_api, result_data, relative):
    return result_data(public_api.validate_path(FIXTURES / relative, mode="canonical"))


def _assert_unknown(diagnostic, *, name, value, start, end, expected):
    assert diagnostic["code"] == "UNKNOWN_ATTRIBUTE"
    assert diagnostic["rule_id"] == "surface.attribute.known"
    assert diagnostic["severity"] == "error"
    assert diagnostic["source_range"] == {"start": start, "end": end}
    assert diagnostic["actual"] == {"attribute": name, "value": value}
    assert diagnostic["expected"] == expected
    assert diagnostic["repair"] == {"kind": "remove", "replacement": ""}


def test_nested_unknown_attributes_map_to_their_exact_source_tokens(public_api, result_data):
    result = _validate(public_api, result_data, "negative/nested-unknown-attributes.md")
    assert result["valid"] is False and result["exit_code"] == 1 and result["ir"] is None
    assert len(result["diagnostics"]) == 2
    _assert_unknown(
        result["diagnostics"][0],
        name="outerbad",
        value="A",
        start={"byte_offset": 26, "line": 1, "column": 27},
        end={"byte_offset": 38, "line": 1, "column": 39},
        expected=["title"],
    )
    _assert_unknown(
        result["diagnostics"][1],
        name="innerbad",
        value="B",
        start={"byte_offset": 72, "line": 4, "column": 25},
        end={"byte_offset": 84, "line": 4, "column": 37},
        expected=["title"],
    )


def test_multi_error_order_and_json_are_deterministic(public_api, result_data):
    first = _validate(public_api, result_data, "negative/multi-error.md")
    second = _validate(public_api, result_data, "negative/multi-error.md")
    assert first == second
    assert first["valid"] is False and first["exit_code"] == 1 and first["ir"] is None
    assert all(isinstance(item["actual"], dict) for item in first["diagnostics"])
    assert [item["actual"]["attribute"] for item in first["diagnostics"]] == ["zeta", "alpha"]
    assert [item["source_range"]["start"]["byte_offset"] for item in first["diagnostics"]] == [15, 56]
    assert [item["source_range"]["end"]["byte_offset"] for item in first["diagnostics"]] == [27, 70]
    assert all(item["repair"] == {"kind": "remove", "replacement": ""} for item in first["diagnostics"])


def test_bom_crlf_unicode_range_uses_utf8_bytes_and_display_columns(public_api, result_data):
    source = '\ufeff::: {.question title="问题" mystery="值"}\r\n正文\r\n:::\r\n'
    expected_range = json.loads((EXPECTED / "unicode-range.json").read_text(encoding="utf-8"))
    result = result_data(public_api.validate_text(source, source_name="unicode-crlf.md", mode="canonical"))
    assert result["valid"] is False and result["exit_code"] == 1 and result["ir"] is None
    diagnostic = result["diagnostics"][0]
    assert diagnostic["source_range"] == expected_range
    assert diagnostic["actual"] == {"attribute": "mystery", "value": "值"}
    assert diagnostic["repair"] == {"kind": "remove", "replacement": ""}


def test_malformed_yaml_reports_pandoc_location_without_guessed_span(public_api, result_data):
    result = _validate(public_api, result_data, "negative/malformed-yaml.md")
    assert result["valid"] is False and result["exit_code"] == 2 and result["ir"] is None
    diagnostic = result["diagnostics"][0]
    assert isinstance(diagnostic["code"], str) and diagnostic["code"]
    assert isinstance(diagnostic["rule_id"], str) and diagnostic["rule_id"]
    encoded_actual = json.dumps(diagnostic["actual"], sort_keys=True).lower()
    assert "line" in encoded_actual and "1" in encoded_actual
    assert "column" in encoded_actual and "1" in encoded_actual
    source_range = diagnostic["source_range"]
    assert source_range is not None
    assert source_range["start"] == {"byte_offset": 4, "line": 2, "column": 1}
    assert source_range["end"] == {"byte_offset": 5, "line": 2, "column": 2}
