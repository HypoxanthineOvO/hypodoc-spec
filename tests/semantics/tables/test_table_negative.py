from __future__ import annotations

import json
from pathlib import Path

import pytest

import hypodoc


ROOT = Path(__file__).resolve().parents[3]
FIXTURES = ROOT / "fixtures/m5"
EXPECTED = json.loads(
    (ROOT / "fixtures/expected/m5/diagnostics.json").read_text(encoding="utf-8")
)


CASES = [
    ("missing-id", "canonical"),
    ("missing-table", "canonical"),
    ("multiple-tables", "canonical"),
    ("extra-block", "canonical"),
    ("invalid-kind", "canonical"),
    ("strict-yaml-config", "canonical"),
    ("unknown-legacy-key", "compatibility"),
    ("unknown-legacy-value", "compatibility"),
    ("malformed-legacy-config", "compatibility"),
    ("extra-legacy-config", "compatibility"),
    ("non-leading-legacy-config", "compatibility"),
    ("non-yaml-leading-config", "compatibility"),
]


@pytest.mark.parametrize(("case", "mode"), CASES)
def test_table_authoring_failures_are_located_stable_and_emit_no_ir(case, mode):
    expected = EXPECTED[case]
    result = hypodoc.validate_path(
        FIXTURES / f"negative/{case}.md", mode=mode
    ).to_dict()
    assert result["valid"] is False
    assert result["exit_code"] == 1
    assert result["ir"] is None
    matches = [
        item
        for item in result["diagnostics"]
        if item["code"] == expected["code"]
        and item["rule_id"] == expected["rule_id"]
    ]
    assert len(matches) == 1, result["diagnostics"]
    diagnostic = matches[0]
    assert diagnostic["severity"] == expected["severity"] == "error"
    assert diagnostic["source_range"] is not None
    assert diagnostic["source_range"]["start"]["line"] == expected["line"]
    assert diagnostic["actual"] is not None
    assert diagnostic["expected"] is not None
    assert diagnostic["repair"]["kind"] == expected["repair_kind"]
    assert "replacement" in diagnostic["repair"]


@pytest.mark.parametrize(
    ("case", "required_tokens"),
    [
        ("missing-table", ["Table"]),
        ("multiple-tables", ["Table"]),
        ("extra-block", ["Para", "Table"]),
        ("strict-yaml-config", ["CodeBlock", "Table"]),
        ("non-leading-legacy-config", ["CodeBlock", "Table"]),
        ("non-yaml-leading-config", ["CodeBlock", "Table"]),
    ],
)
def test_exact_one_table_diagnostics_describe_the_observed_block_shape(
    case, required_tokens
):
    mode = "canonical" if case in {"missing-table", "multiple-tables", "extra-block", "strict-yaml-config"} else "compatibility"
    result = hypodoc.validate_path(
        FIXTURES / f"negative/{case}.md", mode=mode
    ).to_dict()
    rule_id = (
        "structure.cardinality.valid"
        if case in {"missing-table", "multiple-tables"}
        else "structure.content.valid"
    )
    diagnostic = next(
        item
        for item in result["diagnostics"]
        if item["rule_id"] == rule_id
    )
    evidence = json.dumps(
        {"actual": diagnostic["actual"], "expected": diagnostic["expected"]},
        sort_keys=True,
    )
    for token in required_tokens:
        assert token in evidence


def test_strict_mode_never_decodes_or_normalizes_legacy_yaml_configuration():
    path = FIXTURES / "negative/strict-yaml-config.md"
    first = hypodoc.validate_path(path, mode="canonical").to_dict()
    second = hypodoc.validate_path(path, mode="canonical").to_dict()
    assert first == second
    assert first["valid"] is False and first["exit_code"] == 1
    assert first["ir"] is None
    assert any(
        item["code"] == "CONTENT_MODEL_INVALID"
        and item["rule_id"] == "structure.content.valid"
        for item in first["diagnostics"]
    )
