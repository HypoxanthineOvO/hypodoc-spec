from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest


FIXTURES = Path(__file__).resolve().parents[2] / "fixtures" / "m1"


def assert_diagnostic(actual: dict[str, Any], expected: dict[str, Any]) -> None:
    expected_contains = expected.get("expected_contains", [])
    actual_contains = expected.get("actual_contains", [])
    for field, value in expected.items():
        if field in {"expected_contains", "actual_contains"}:
            continue
        assert field in actual, f"diagnostic is missing stable field {field!r}"
        assert actual[field] == value, f"diagnostic field {field!r} is not canonical"
    for field in ("code", "rule_id", "severity", "source_range", "actual", "expected", "repair"):
        assert field in actual, f"diagnostic is missing stable field {field!r}"
    encoded_expected = json.dumps(actual["expected"], sort_keys=True)
    for value in expected_contains:
        assert value in encoded_expected
    encoded_actual = json.dumps(actual["actual"], sort_keys=True)
    for value in actual_contains:
        assert value in encoded_actual


def _validate(public_api, result_data, path, mode="canonical"):
    return result_data(public_api.validate_path(path, mode=mode))


def _question_node(ir):
    nodes = ir["semantic_nodes"]
    assert isinstance(nodes, dict) and len(nodes) == 1
    path, node = next(iter(nodes.items()))
    return path, node


def test_canonical_question_emits_deterministic_minimal_ir(public_api, result_data):
    source = FIXTURES / "canonical" / "question.md"
    expected = json.loads((FIXTURES / "expected" / "canonical-question.json").read_text(encoding="utf-8"))

    first = _validate(public_api, result_data, source)
    second = _validate(public_api, result_data, source)

    assert first == second
    assert first["valid"] is True
    assert first["diagnostics"] == []
    assert first["ir"] is not None
    ir = first["ir"]
    for field in ("spec_version", "ir_version", "registry_digest", "source_sha256", "document", "semantic_nodes"):
        assert field in ir
    for field in (
        "protocol", "pandoc_version", "pandoc_api_version", "profile",
        "features_used", "validation_mode", "compatibility_extensions",
    ):
        assert ir[field] == expected[field]
    path, node = _question_node(ir)
    assert isinstance(path, str) and path
    assert node["ast_path"] == expected["question"]["ast_path"]
    assert node["feature_id"] == expected["question"]["feature_id"]
    for name, value in expected["question"]["attributes_contains"].items():
        assert node["attributes"][name] == value


def test_validate_text_and_validate_path_have_the_same_public_result(public_api, result_data):
    path = FIXTURES / "canonical" / "question.md"
    path_result = result_data(public_api.validate_path(path, mode="canonical"))
    text_result = result_data(
        public_api.validate_text(path.read_text(encoding="utf-8"), source_name=path.name, mode="canonical")
    )
    assert text_result == path_result


@pytest.mark.parametrize(
    ("style", "end_byte", "end_column"),
    [
        ("text", 53, 54),
        ("plain", 54, 55),
        ("outline", 56, 57),
        ("card", 53, 54),
        ("inline", 55, 56),
        ("invented", 57, 58),
    ],
)
def test_canonical_mode_rejects_every_style_attribute(
    public_api, result_data, expected_diagnostics, style, end_byte, end_column
):
    source = f'::: {{.question title="Contract Question" style="{style}"}}\nPrompt.\n:::\n'
    result = result_data(public_api.validate_text(source, source_name="style.md", mode="canonical"))
    assert result["valid"] is False
    assert result["ir"] is None
    assert len(result["diagnostics"]) == 1
    expected = dict(expected_diagnostics["strict_style"], actual_contains=[style])
    assert_diagnostic(result["diagnostics"][0], expected)
    assert result["diagnostics"][0]["source_range"] == {
        "start": {"byte_offset": 41, "line": 1, "column": 42},
        "end": {"byte_offset": end_byte, "line": 1, "column": end_column},
    }


def test_compatibility_style_text_is_sidecar_only_and_core_equal(public_api, result_data):
    canonical = _validate(public_api, result_data, FIXTURES / "canonical" / "question.md")["ir"]
    compatible = _validate(
        public_api, result_data, FIXTURES / "compatibility" / "question-style-text.md", "compatibility"
    )
    assert compatible["valid"] is True
    assert compatible["diagnostics"] == []
    ir = compatible["ir"]
    assert ir["document"] == canonical["document"]
    assert ir["semantic_nodes"] == canonical["semantic_nodes"]
    node_id, _ = _question_node(ir)
    extensions = ir["compatibility_extensions"]
    assert set(extensions) == {node_id}
    hints = extensions[node_id]
    assert isinstance(hints, dict) and hints
    assert all(("." in key or "/" in key) for key in hints)
    encoded_hints = json.dumps(hints, sort_keys=True)
    assert "style" in encoded_hints and "text" in encoded_hints
    assert "style" not in json.dumps(ir["semantic_nodes"], sort_keys=True)


@pytest.mark.parametrize("style", ["plain", "outline", "card", "inline"])
def test_compatibility_mode_accepts_m3_evidenced_style_values(public_api, result_data, style):
    source = f'::: {{.question style="{style}"}}\nPrompt.\n:::\n'
    result = result_data(public_api.validate_text(source, source_name="legacy.md", mode="compatibility"))
    assert result["valid"] is True
    assert result["diagnostics"] == []
    node_id, node = _question_node(result["ir"])
    assert "style" not in node["attributes"]
    assert style in json.dumps(result["ir"]["compatibility_extensions"][node_id], sort_keys=True)


def test_compatibility_mode_rejects_truly_unenumerated_style_value(
    public_api, result_data, expected_diagnostics
):
    style = "invented"
    source = f'::: {{.question style="{style}"}}\nPrompt.\n:::\n'
    result = result_data(public_api.validate_text(source, source_name="legacy.md", mode="compatibility"))
    assert result["valid"] is False
    assert result["ir"] is None
    expected = dict(expected_diagnostics["compatibility_style_value"], actual_contains=[style])
    assert_diagnostic(result["diagnostics"][0], expected)
    assert result["diagnostics"][0]["source_range"] == {
        "start": {"byte_offset": 15, "line": 1, "column": 16},
        "end": {"byte_offset": 31, "line": 1, "column": 32},
    }


@pytest.mark.parametrize(
    ("fixture", "expected_key"),
    [("unknown-directive.md", "unknown_directive"), ("unknown-attribute.md", "unknown_attribute")],
)
def test_invalid_surface_has_stable_diagnostic_and_never_emits_ir(
    public_api, result_data, expected_diagnostics, fixture, expected_key
):
    result = _validate(public_api, result_data, FIXTURES / "negative" / fixture)
    assert result["valid"] is False
    assert result["ir"] is None
    assert len(result["diagnostics"]) == 1
    assert_diagnostic(result["diagnostics"][0], expected_diagnostics[expected_key])


def test_ir_contains_no_renderer_output_or_machine_local_tokens(public_api, result_data):
    ir = _validate(public_api, result_data, FIXTURES / "canonical" / "question.md")["ir"]
    encoded = json.dumps(ir, sort_keys=True)
    for forbidden in ("RawBlock", "\\begin{", "<html", str(FIXTURES.resolve()), "timestamp"):
        assert forbidden not in encoded
