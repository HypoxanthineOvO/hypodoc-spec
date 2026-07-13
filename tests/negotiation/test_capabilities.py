from __future__ import annotations

from copy import deepcopy
import json
import os
from pathlib import Path
import shutil
import subprocess

import hypodoc


ROOT = Path(__file__).resolve().parents[2]
HISTORICAL_MANIFEST = json.loads(
    (ROOT / "fixtures/m3/capability/compatible.json").read_text()
)
MANIFEST = json.loads(
    (ROOT / "fixtures/m6/capability/m3-compatible.json").read_text()
)
STAGES = json.loads((ROOT / "fixtures/expected/m3/negotiation-stages.json").read_text())


def _json(value):
    return value.to_dict() if hasattr(value, "to_dict") else value


def _canonical_ir():
    result = hypodoc.validate_path(ROOT / "fixtures/m3/canonical/metadata-profile.md", mode="canonical").to_dict()
    assert result["valid"], result["diagnostics"]
    return result["ir"]


def _negotiate(ir, manifest):
    assert hasattr(hypodoc, "negotiate"), "M3 public API must export negotiate"
    assert hasattr(hypodoc, "NegotiationResult"), "M3 public result model must be exported"
    return _json(hypodoc.negotiate(ir, manifest))


def test_compatible_manifest_negotiates_through_public_api():
    result = _negotiate(_canonical_ir(), deepcopy(MANIFEST))
    assert result["protocol"] == "hypodoc.negotiation/v1"
    assert result["compatible"] is True
    assert result["exit_code"] == 0
    assert result["stage"] == "complete" and result["code"] is None
    assert result["renderer"] == MANIFEST["renderer"]
    assert result["renderer_version"] == MANIFEST["renderer_version"]


def test_historical_m3_manifest_is_rejected_at_spec_version():
    result = _negotiate(_canonical_ir(), deepcopy(HISTORICAL_MANIFEST))
    assert result["compatible"] is False
    assert result["exit_code"] == 1
    assert result["stage"] == "spec_version"
    assert result["code"] == STAGES["spec"]


def test_manifest_cannot_embed_semantic_rules():
    for forbidden in ("defaults", "syntax", "content_model", "semantic_rules"):
        manifest = deepcopy(MANIFEST)
        manifest[forbidden] = {"question": "renderer-owned-redefinition"}
        result = _negotiate(_canonical_ir(), manifest)
        assert result["compatible"] is False
        assert result["stage"] == "schema"
        assert result["code"] == STAGES["schema"]


def test_negotiation_failure_order_is_stable_and_contractual():
    ir = _canonical_ir()
    manifest = deepcopy(MANIFEST)
    manifest.update({
        "spec_version_range": ">=9,<10",
        "ir_versions": ["hypodoc.ir/v999"],
        "pandoc_api_versions": [[9, 9, 9, 9]],
        "profiles": ["unsupported-profile"],
        "features": ["unsupported-feature"],
    })
    fixes = [
        (
            "spec",
            lambda value: value.__setitem__(
                "spec_version_range", MANIFEST["spec_version_range"]
            ),
        ),
        ("ir", lambda value: value.__setitem__("ir_versions", [ir["ir_version"]])),
        ("pandoc_api", lambda value: value.__setitem__("pandoc_api_versions", [ir["pandoc_api_version"]])),
        ("profile", lambda value: value.__setitem__("profiles", [ir["profile"]])),
        ("features", lambda value: value.__setitem__("features", ir["features_used"])),
    ]
    result_stages = {"spec": "spec_version", "ir": "ir_version", "pandoc_api": "pandoc_api", "profile": "profile", "features": "features"}
    for stage, fix in fixes:
        result = _negotiate(ir, manifest)
        assert result["compatible"] is False
        assert result["stage"] == result_stages[stage]
        assert result["code"] == STAGES[stage]
        fix(manifest)
    assert _negotiate(ir, manifest)["compatible"] is True


def test_invalid_schema_precedes_all_semantic_mismatches():
    manifest = deepcopy(MANIFEST)
    manifest["unknown"] = True
    manifest["spec_version_range"] = ">=9"
    manifest["ir_versions"] = []
    result = _negotiate(_canonical_ir(), manifest)
    assert result["stage"] == "schema"
    assert result["code"] == STAGES["schema"]


def test_capability_contract_advertises_renderer_id_and_version():
    schema = json.loads((ROOT / "schemas/capability-manifest.schema.json").read_text())
    renderer = schema["properties"]["renderer"]
    if renderer.get("type") == "object":
        assert {"id", "version"} <= set(renderer.get("required", []))
    else:
        assert "renderer_version" in schema["properties"]
        assert "renderer_version" in schema["required"]


def test_negotiate_cli_matches_public_api(tmp_path):
    ir = _canonical_ir()
    expected = _negotiate(ir, deepcopy(MANIFEST))
    ir_path = tmp_path / "ir.json"
    capability_path = tmp_path / "capability.json"
    ir_path.write_text(json.dumps(ir), encoding="utf-8")
    capability_path.write_text(json.dumps(MANIFEST), encoding="utf-8")
    executable = shutil.which("hypodoc")
    assert executable is not None
    completed = subprocess.run(
        [executable, "negotiate", str(ir_path), "--manifest", str(capability_path), "--format", "json"],
        text=True, capture_output=True, check=False, env=os.environ.copy()
    )
    assert completed.returncode == 0, completed.stderr
    assert json.loads(completed.stdout) == expected
