from __future__ import annotations

import json
from pathlib import Path

import hypodoc


ROOT = Path(__file__).resolve().parents[3]
FIXTURES = ROOT / "fixtures/m4"
EXPECTED = json.loads((ROOT / "fixtures/expected/m4/diagnostics.json").read_text())


def test_unambiguous_legacy_open_normalizes_deterministically_to_canonical_structure():
    path = FIXTURES / "compatibility/legacy-open.md"
    first = hypodoc.validate_path(path, mode="compatibility").to_dict()
    second = hypodoc.validate_path(path, mode="compatibility").to_dict()
    canonical = hypodoc.validate_path(FIXTURES / "canonical/legacy-open-replacement.md", mode="canonical").to_dict()
    assert first == second
    assert first["valid"] and canonical["valid"]
    legacy_qa = next(node for node in first["ir"]["semantic_nodes"].values() if node["feature_id"] == "qa")
    assert isinstance(legacy_qa.get("source_id"), str) and legacy_qa["source_id"]
    assert sum(node.get("source_id") == legacy_qa["source_id"] for node in first["ir"]["semantic_nodes"].values()) == 1
    assert first["ir"]["document"] == canonical["ir"]["document"]
    assert first["ir"]["semantic_nodes"] == canonical["ir"]["semantic_nodes"]
    assert first["ir"]["compatibility_extensions"]
    assert canonical["ir"]["compatibility_extensions"] == {}


def test_legacy_open_is_rejected_in_canonical_mode():
    result = hypodoc.validate_path(FIXTURES / "compatibility/legacy-open.md", mode="canonical").to_dict()
    assert result["valid"] is False and result["ir"] is None
    assert result["diagnostics"][0]["code"] == "PARENT_INVALID"


def test_ambiguous_legacy_association_fails_without_guessing():
    expected = EXPECTED["ambiguous-open"]
    result = hypodoc.validate_path(FIXTURES / "compatibility/ambiguous-open.md", mode="compatibility").to_dict()
    assert result["valid"] is False and result["exit_code"] == 1 and result["ir"] is None
    assert len(result["diagnostics"]) == 1
    diagnostic = result["diagnostics"][0]
    assert diagnostic["code"] == expected["code"]
    assert diagnostic["rule_id"] == expected["rule_id"]
    assert diagnostic["source_range"] is not None
    assert diagnostic["repair"]["kind"] == expected["repair_kind"]
