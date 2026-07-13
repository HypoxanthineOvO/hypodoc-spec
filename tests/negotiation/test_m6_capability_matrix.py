from __future__ import annotations

from copy import deepcopy
import json
from pathlib import Path

import hypodoc


ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "fixtures/m6/canonical/full-surface.md"
CAPABILITY = json.loads(
    (ROOT / "fixtures/m6/capability/compatible.json").read_text(encoding="utf-8")
)
EXPECTED = json.loads(
    (ROOT / "fixtures/expected/m6/negotiation.json").read_text(encoding="utf-8")
)


def _ir() -> dict:
    result = hypodoc.validate_path(SOURCE, mode="canonical")
    assert result.valid and result.ir is not None, result.to_dict()
    assert result.ir["spec_version"] == "0.2.0-rc.1"
    assert result.ir["pandoc_api_version"] == [1, 23, 1, 2]
    return result.ir


def _assert_projection(actual: dict, expected: dict) -> None:
    assert all(actual[key] == value for key, value in expected.items())
    assert set(actual) == {
        "protocol", "compatible", "exit_code", "stage", "code", "renderer",
        "renderer_version", "actual", "expected",
    }


def test_capability_failures_are_structured_and_follow_fixed_stage_order():
    ir = _ir()
    manifest = deepcopy(CAPABILITY)
    manifest.update(
        {
            "spec_version_range": ">=9,<10",
            "ir_versions": ["hypodoc.ir/v999"],
            "pandoc_api_versions": [[9, 9, 9, 9]],
            "profiles": ["unsupported-profile"],
            "features": [],
        }
    )
    repairs = [
        ("spec_version", lambda value: value.__setitem__("spec_version_range", CAPABILITY["spec_version_range"])),
        ("ir_version", lambda value: value.__setitem__("ir_versions", [ir["ir_version"]])),
        ("pandoc_api", lambda value: value.__setitem__("pandoc_api_versions", [ir["pandoc_api_version"]])),
        ("profile", lambda value: value.__setitem__("profiles", [ir["profile"]])),
        ("features", lambda value: value.__setitem__("features", ir["features_used"])),
    ]
    for stage, repair in repairs:
        observed = hypodoc.negotiate(ir, manifest).to_dict()
        _assert_projection(observed, EXPECTED[stage])
        assert observed["actual"] is not None and observed["expected"] is not None
        repair(manifest)
    _assert_projection(hypodoc.negotiate(ir, manifest).to_dict(), EXPECTED["complete"])


def test_schema_failure_precedes_every_semantic_mismatch_without_downgrade():
    invalid = json.loads(
        (ROOT / "fixtures/m6/capability/schema-invalid.json").read_text(encoding="utf-8")
    )
    observed = hypodoc.negotiate(_ir(), invalid).to_dict()
    _assert_projection(observed, EXPECTED["schema"])
    assert observed["actual"] and observed["expected"]
