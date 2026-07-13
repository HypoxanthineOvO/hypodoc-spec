from __future__ import annotations

import json
from pathlib import Path

import pytest

import hypodoc


ROOT = Path(__file__).resolve().parents[3]
CASES = json.loads((ROOT / "fixtures/m3/core-feature-cases.json").read_text())
EXPECTED = json.loads((ROOT / "fixtures/expected/m3/core-surface.json").read_text())


def _data(result):
    return result.to_dict()


def _nodes_for(ir, feature):
    return [node for node in ir["semantic_nodes"].values() if node["feature_id"] == feature]


@pytest.mark.parametrize("case", CASES["cases"], ids=lambda case: case["feature"])
def test_every_m3_directive_has_a_canonical_compatibility_negative_triple(case):
    canonical = _data(hypodoc.validate_text(case["source"], f"{case['feature']}.md", mode="canonical"))
    assert canonical["valid"] is True, canonical["diagnostics"]
    nodes = _nodes_for(canonical["ir"], case["feature"])
    assert len(nodes) == 1
    assert nodes[0]["attributes"] == case["attributes"]

    compatible = _data(hypodoc.validate_text(case["source"], f"{case['feature']}.md", mode="compatibility"))
    assert compatible["valid"] is True, compatible["diagnostics"]
    assert compatible["ir"]["document"] == canonical["ir"]["document"]
    assert compatible["ir"]["semantic_nodes"] == canonical["ir"]["semantic_nodes"]
    assert compatible["ir"]["compatibility_extensions"] == {}

    marker = f".{case['feature']}"
    attribute_end = case["source"].index("}", case["source"].index(marker))
    unknown = case["source"][:attribute_end] + ' mystery="not-allowed"' + case["source"][attribute_end:]
    rejected = _data(hypodoc.validate_text(unknown, f"{case['feature']}-unknown.md", mode="compatibility"))
    assert rejected["valid"] is False and rejected["exit_code"] == 1
    diagnostic = rejected["diagnostics"][0]
    assert diagnostic["code"] == "UNKNOWN_ATTRIBUTE"
    assert diagnostic["rule_id"] == "surface.attribute.known"
    assert diagnostic["source_range"] is not None
    assert diagnostic["actual"] == {"attribute": "mystery", "value": "not-allowed"}


def test_core_metadata_is_normalized_and_profile_is_classified():
    path = ROOT / "fixtures/m3/canonical/metadata-profile.md"
    result = _data(hypodoc.validate_path(path, mode="canonical"))
    assert result["valid"] is True, result["diagnostics"]
    ir = result["ir"]
    assert ir["profile"] == EXPECTED["profile"]
    assert sorted(ir["document"]["meta"]) == sorted(EXPECTED["metadata_keys"] + ["profile"])


def test_duplicate_symbols_and_dangling_references_are_located_and_repairable():
    expected = json.loads((ROOT / "fixtures/expected/m3/symbol-diagnostics.json").read_text())
    result = _data(hypodoc.validate_path(ROOT / "fixtures/m3/negative/symbols.md", mode="canonical"))
    assert result["valid"] is False and result["exit_code"] == 1
    assert len(result["diagnostics"]) == len(expected["diagnostics_contains"])
    for actual, projection in zip(result["diagnostics"], expected["diagnostics_contains"], strict=True):
        assert all(actual[key] == value for key, value in projection.items())


def test_symbol_diagnostics_are_deterministic():
    path = ROOT / "fixtures/m3/negative/symbols.md"
    assert _data(hypodoc.validate_path(path)) == _data(hypodoc.validate_path(path))


def test_ordinary_markdown_and_codeblocks_remain_opaque():
    source = "# Heading\n\nParagraph.\n\n```markdown\n::: {.note title=\"Not semantic\"}\n:::\n```\n"
    canonical = _data(hypodoc.validate_text(source, "opaque.md", mode="canonical"))
    compatible = _data(hypodoc.validate_text(source, "opaque.md", mode="compatibility"))
    assert canonical["valid"] and compatible["valid"]
    assert canonical["ir"]["semantic_nodes"] == {}
    assert compatible["ir"]["semantic_nodes"] == {}
    assert compatible["ir"]["document"] == canonical["ir"]["document"]
    codeblocks = [block for block in canonical["ir"]["document"]["blocks"] if block["t"] == "CodeBlock"]
    assert codeblocks[0]["c"][1] == '::: {.note title="Not semantic"}\n:::'
