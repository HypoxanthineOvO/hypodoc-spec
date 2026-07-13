from __future__ import annotations

import json
from pathlib import Path
import re


ROOT = Path(__file__).resolve().parents[2]
REGISTRY = json.loads((ROOT / "registry/features.json").read_text())
EXPECTED = json.loads((ROOT / "fixtures/expected/m3/core-surface.json").read_text())
SPEC = (ROOT / "spec/features.md").read_text(encoding="utf-8")


def _coverage_block():
    section = SPEC.split("## Executable Features", 1)[1].split("## Assessment Graph", 1)[0]
    rows = re.findall(r"^\| `([^`]+)` \| `[^`]+` \| ([^|]+?) \|", section, flags=re.MULTILINE)
    assert rows, "normative feature table must be machine-readable"
    implemented = sorted(feature_id for feature_id, status in rows if status.strip() == "implemented")
    pending = sorted(feature_id for feature_id, status in rows if status.strip().startswith("pending"))
    return {"implemented": implemented, "pending": pending}


def test_registry_and_normative_prose_have_bidirectional_feature_coverage():
    implemented = sorted(item["id"] for item in REGISTRY["features"] if item["status"] == "implemented")
    pending = sorted(item["id"] for item in REGISTRY["features"] if item["status"] == "pending")
    coverage = _coverage_block()
    assert sorted(coverage["implemented"]) == implemented
    assert sorted(coverage["pending"]) == pending
    assert set(EXPECTED["implemented_directives"]) <= set(implemented)


def test_every_implemented_feature_has_actionable_guidance():
    for feature in REGISTRY["features"]:
        if feature["status"] != "implemented":
            continue
        guidance = feature.get("guidance")
        assert isinstance(guidance, dict), feature["id"]
        assert isinstance(guidance.get("use_when"), str) and guidance["use_when"].strip(), feature["id"]
        assert isinstance(guidance.get("not_when"), str) and guidance["not_when"].strip(), feature["id"]
        assert isinstance(guidance.get("contrast_with"), list), feature["id"]
        assert all(isinstance(item, str) and item for item in guidance["contrast_with"]), feature["id"]


def test_registered_constraints_use_the_public_generic_vocabulary():
    registered_rules = {rule["id"] for rule in REGISTRY["rules"]}
    used = {
        constraint["kind"]
        for feature in REGISTRY["features"]
        if feature["status"] == "implemented"
        for constraint in feature.get("constraints", [])
    }
    assert used
    constraints = [constraint for feature in REGISTRY["features"] if feature["status"] == "implemented" for constraint in feature.get("constraints", [])]
    assert all(constraint["rule_id"] in registered_rules for constraint in constraints)
    rule_ids = {constraint["rule_id"] for constraint in constraints}
    assert {"symbol.definition.unique", "symbol.reference.resolved"} <= rule_ids


def test_remaining_planned_surfaces_are_explicitly_pending_not_implemented():
    status = {item["id"]: item["status"] for item in REGISTRY["features"]}
    for feature_id in EXPECTED["pending_directives"]:
        assert status.get(feature_id) == "pending"
    coverage = _coverage_block()
    assert set(EXPECTED["pending_directives"]) <= set(coverage["pending"])
    assert not set(EXPECTED["pending_directives"]) & set(coverage["implemented"])
