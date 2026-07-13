from __future__ import annotations

import json
from pathlib import Path
import re


ROOT = Path(__file__).resolve().parents[3]
REGISTRY = json.loads((ROOT / "registry/features.json").read_text())


def _features():
    return {feature["id"]: feature for feature in REGISTRY["features"]}


def test_assessment_registry_declares_exact_public_typed_surface():
    features = _features()
    assert features["qa"]["status"] == "implemented"
    assert features["choices"]["status"] == "implemented"
    assert features["choice"]["status"] == "implemented"
    assert features["qa"]["syntax"]["allow_identifier"] is True
    assert features["choice"]["syntax"]["allow_identifier"] is True
    assert features["qa"]["attributes"]["kind"]["values"] == ["open", "single-choice", "multiple-choice"]
    assert features["qa"]["attributes"]["kind"]["required"] is True
    assert "list" in features["answer"]["attributes"]["choices"]["type"]


def test_assessment_constraints_are_registry_driven_and_rules_are_registered():
    features = _features()
    rules = {rule["id"] for rule in REGISTRY["rules"]}
    constraints = {
        feature_id: feature["constraints"]
        for feature_id, feature in features.items()
        if feature_id in {"qa", "question", "choices", "choice", "hint", "answer", "solution"}
    }
    used_kinds = {item["kind"] for items in constraints.values() for item in items}
    assert {"content_model", "child_cardinality", "symbol_definition", "symbol_reference"} <= used_kinds
    assert all(item["rule_id"] in rules for items in constraints.values() for item in items)
    assert any(item["rule_id"] == "structure.parent.valid" for items in constraints.values() for item in items)
    assert {"surface.identifier.required", "structure.parent.valid", "compatibility.assessment.association"} <= rules


def test_assessment_features_have_actionable_guidance():
    for feature_id in ("qa", "question", "choices", "choice", "hint", "answer", "solution"):
        guidance = _features()[feature_id]["guidance"]
        assert isinstance(guidance["use_when"], str) and guidance["use_when"].strip()
        assert isinstance(guidance["not_when"], str) and guidance["not_when"].strip()
        assert isinstance(guidance["contrast_with"], list)


def test_normative_assessment_table_matches_registry_status_and_attributes():
    prose = (ROOT / "spec/features.md").read_text(encoding="utf-8")
    section = prose.split("## Executable Features", 1)
    assert len(section) == 2, "normative prose must expose the executable feature table"
    rows = re.findall(
        r"^\| `([^`]+)` \| [^|]+? \| ([^|]+?) \| ([^|]+?) \|",
        section[1].split("## ", 1)[0],
        flags=re.MULTILINE,
    )
    table = {feature_id: (status.strip(), attributes.strip()) for feature_id, status, attributes in rows}
    features = _features()
    for feature_id in ("qa", "question", "choices", "choice", "hint", "answer", "solution"):
        assert table[feature_id][0] == features[feature_id]["status"]
        registered = set(features[feature_id]["attributes"])
        documented = set(re.findall(r"`([^`]+)`", table[feature_id][1]))
        assert documented == registered
