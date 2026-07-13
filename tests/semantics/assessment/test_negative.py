from __future__ import annotations

import json
from pathlib import Path

import pytest

import hypodoc


ROOT = Path(__file__).resolve().parents[3]
FIXTURES = ROOT / "fixtures/m4"
EXPECTED = json.loads((ROOT / "fixtures/expected/m4/diagnostics.json").read_text())


CASES = [
    "missing-qa-id", "missing-kind", "invalid-kind", "missing-choice-id",
    "duplicate-choice-id", "dangling-answer-ref", "wrong-parent",
    "duplicate-question", "missing-question", "empty-choices", "missing-choices",
    "duplicate-choices", "qa-ordinary-content", "choices-ordinary-content",
    "single-multiple-selected", "single-missing-selection",
    "multiple-missing-selection", "open-with-choices",
    "associated-answer-outside-qa", "forbidden-correct",
]


@pytest.mark.parametrize("case", CASES)
def test_each_canonical_negative_has_one_stable_located_repairable_diagnostic(case):
    expected = EXPECTED[case]
    result = hypodoc.validate_path(FIXTURES / f"negative/{case}.md", mode="canonical").to_dict()
    assert result["valid"] is False and result["exit_code"] == 1 and result["ir"] is None
    assert len(result["diagnostics"]) == 1, result["diagnostics"]
    diagnostic = result["diagnostics"][0]
    assert diagnostic["code"] == expected["code"]
    assert diagnostic["rule_id"] == expected["rule_id"]
    assert diagnostic["severity"] == "error"
    assert diagnostic["source_range"] is not None
    assert diagnostic["source_range"]["start"]["line"] == expected["line"]
    assert diagnostic["repair"]["kind"] == expected["repair_kind"]


@pytest.mark.parametrize("attribute", ["correct", "label", "style"])
def test_choice_rejects_correctness_display_and_renderer_attributes(attribute):
    source = (
        '::::: {.qa #q1 kind="single-choice"}\n'
        '::: {.question}\nPrompt.\n:::\n'
        f':::: {{.choices}}\n::: {{.choice #choice-a {attribute}="x"}}\nA.\n:::\n::::\n'
        '::: {.answer choices="choice-a"}\nAnswer.\n:::\n:::::\n'
    )
    result = hypodoc.validate_text(source, "forbidden-choice-attribute.md", mode="canonical").to_dict()
    assert result["valid"] is False and result["ir"] is None
    diagnostic = result["diagnostics"][0]
    assert diagnostic["code"] == "UNKNOWN_ATTRIBUTE"
    assert diagnostic["rule_id"] == "surface.attribute.known"
    assert diagnostic["source_range"] is not None
    assert diagnostic["repair"] == {"kind": "remove", "replacement": ""}


def test_negative_diagnostics_are_deterministic():
    path = FIXTURES / "negative/dangling-answer-ref.md"
    first = hypodoc.validate_path(path).to_json()
    second = hypodoc.validate_path(path).to_json()
    assert first == second
