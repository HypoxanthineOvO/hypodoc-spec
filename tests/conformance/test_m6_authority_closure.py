from __future__ import annotations

import copy
import json
import os
from pathlib import Path
import shutil
import subprocess
from zipfile import ZipFile

import hypodoc
import pytest


ROOT = Path(__file__).resolve().parents[2]
MANIFEST = ROOT / "fixtures/manifest.json"
PANDOC = ROOT / ".tools/pandoc/3.10/bin/pandoc"
WHEEL = ROOT / "dist/hypodoc-0.2.0rc1-py3-none-any.whl"

AUDIT_OUT_OF_ROOT = {
    "fixtures": {
        "m1/protocol/codeblock.md",
        "m1/protocol/malformed-manifest.json",
        "m2/positive/code-pseudo-backtick.md",
        "m2/positive/code-pseudo-tilde.md",
        "m2/positive/indented-code-pseudo.md",
        "m2/positive/nested-variable-fences.md",
        "m2/positive/repeated-nodes.md",
        "m3/capability/compatible.json",
        "m3/core-feature-cases.json",
        "m5/opaque/codeblocks.md",
        "m5/ordinary/table.md",
        "minimal.md",
        "negative/core/unknown-attribute.md",
    },
    "goldens": {
        "expected/m2/unicode-range.json",
        "expected/m2/unknown-attribute.json",
    },
}

CANONICAL_HANDLERS = {
    "ancestor_attribute_cardinality": {
        "category": "constraint",
        "rules": ["structure.cardinality.valid"],
    },
    "assessment_compatibility": {
        "category": "constraint",
        "rules": ["compatibility.assessment.association"],
    },
    "attribute_value": {
        "category": "constraint",
        "rules": ["surface.attribute.value"],
    },
    "capability_negotiation": {"category": "service", "rules": []},
    "block_cardinality": {
        "category": "constraint",
        "rules": ["structure.cardinality.valid"],
    },
    "child_cardinality": {
        "category": "constraint",
        "rules": ["structure.cardinality.valid"],
    },
    "conditional_child_cardinality": {
        "category": "constraint",
        "rules": ["structure.cardinality.valid"],
    },
    "conformance_manifest": {"category": "service", "rules": []},
    "content_model": {
        "category": "constraint",
        "rules": ["structure.content.valid"],
    },
    "document_compatibility": {
        "category": "constraint",
        "rules": ["compatibility.metadata.profile", "compatibility.metadata.renderer"],
    },
    "known_directive": {
        "category": "constraint",
        "rules": ["surface.directive.known"],
    },
    "known_attributes": {
        "category": "constraint",
        "rules": ["surface.attribute.known"],
    },
    "node_compatibility": {
        "category": "constraint",
        "rules": ["compatibility.figure.renderer", "compatibility.question.style"],
    },
    "parent": {"category": "constraint", "rules": ["structure.parent.valid"]},
    "required_attributes": {
        "category": "constraint",
        "rules": ["surface.attribute.required"],
    },
    "required_identifier": {
        "category": "constraint",
        "rules": ["surface.identifier.required"],
    },
    "source_alignment": {
        "category": "constraint",
        "rules": ["source.alignment.unique"],
    },
    "source_index": {
        "category": "constraint",
        "rules": [
            "source.container.supported",
            "source.fence.closed",
            "source.frontmatter.initial",
            "source.metadata.unique",
        ],
    },
    "symbol_definition": {
        "category": "constraint",
        "rules": ["symbol.definition.unique"],
    },
    "symbol_reference": {
        "category": "constraint",
        "rules": ["symbol.reference.resolved"],
    },
    "table_compatibility_decoder": {
        "category": "constraint",
        "rules": ["compatibility.table.yaml"],
    },
}


def _write_manifest(path: Path, manifest: dict) -> None:
    encoded = json.dumps(
        manifest,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )
    path.write_text(f"{encoded}\n", encoding="utf-8", newline="\n")


def _copy_contract(tmp_path: Path) -> Path:
    shutil.copytree(ROOT / "fixtures", tmp_path / "fixtures")
    shutil.copytree(ROOT / "schemas", tmp_path / "schemas")
    return tmp_path / "fixtures/manifest.json"


def _run_conformance(manifest: Path) -> tuple[subprocess.CompletedProcess[bytes], dict]:
    executable = shutil.which("hypodoc")
    assert executable is not None
    report = manifest.parent / "authority-report.json"
    completed = subprocess.run(
        [
            executable,
            "conformance",
            "--manifest",
            str(manifest),
            "--report",
            str(report),
            "--format",
            "json",
        ],
        capture_output=True,
        check=False,
        env={**os.environ, "HYPODOC_PANDOC": str(PANDOC)},
    )
    assert completed.stderr == b""
    assert report.is_file(), completed.stdout.decode("utf-8", errors="replace")
    assert completed.stdout == report.read_bytes()
    return completed, json.loads(completed.stdout)


def _assert_contract_failure(
    completed: subprocess.CompletedProcess[bytes], result: dict, marker: str
) -> None:
    assert completed.returncode == 2
    assert result["protocol"] == "hypodoc.validation/v1"
    assert result["valid"] is False and result["exit_code"] == 2
    assert result["ir"] is None
    assert result["diagnostics"]
    assert marker in json.dumps(result["diagnostics"], ensure_ascii=False)


def _classify_fixture(relative: str) -> str:
    if relative.startswith("expected/") or relative.startswith("m1/expected/"):
        return "goldens"
    return "fixtures"


def _source_resource_universe() -> dict[str, set[str]]:
    universe = {"fixtures": set(), "goldens": set(), "schemas": set()}
    for path in (ROOT / "fixtures").rglob("*"):
        if not path.is_file() or path == MANIFEST:
            continue
        relative = path.relative_to(ROOT / "fixtures").as_posix()
        universe[_classify_fixture(relative)].add(relative)
    universe["schemas"] = {
        f"../schemas/{path.name}" for path in (ROOT / "schemas").glob("*.json")
    }
    return universe


def _wheel_resource_universe() -> dict[str, set[str]]:
    assert WHEEL.is_file()
    universe = {"fixtures": set(), "goldens": set(), "schemas": set()}
    conformance_prefix = "hypodoc/resources/conformance/"
    schema_prefix = "hypodoc/resources/schemas/"
    with ZipFile(WHEEL) as archive:
        for name in archive.namelist():
            if name.startswith(conformance_prefix) and not name.endswith("/"):
                relative = name.removeprefix(conformance_prefix)
                if relative != "manifest.json":
                    universe[_classify_fixture(relative)].add(relative)
            elif name.startswith(schema_prefix) and name.endswith(".json"):
                universe["schemas"].add(
                    f"../schemas/{name.removeprefix(schema_prefix)}"
                )
    return universe


def test_public_registry_declares_the_complete_source_and_package_resource_universe():
    source = _source_resource_universe()
    packaged = _wheel_resource_universe()
    assert source == packaged
    assert {category: len(paths) for category, paths in source.items()} == {
        "fixtures": 99,
        "goldens": 31,
        "schemas": 5,
    }
    for category, paths in AUDIT_OUT_OF_ROOT.items():
        assert paths <= source[category]

    registry = hypodoc.load_registry()
    authority = registry.get("coverage")
    assert isinstance(authority, dict), "registry lacks canonical coverage authority"
    assert authority.get("protocol") == "hypodoc.coverage-authority/v1"
    resources = authority.get("resources")
    assert isinstance(resources, dict)
    declared = {
        category: set(resources.get(category, []))
        for category in ("fixtures", "goldens", "schemas")
    }
    assert declared == source
    assert sum(len(paths) for paths in declared.values()) == len(
        set().union(*declared.values())
    )


def test_public_runner_rejects_a_manifest_selected_resource_root_shrink(tmp_path):
    manifest_path = _copy_contract(tmp_path)
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    target = "m5/opaque/codeblocks.md"
    coverage = manifest["coverage"]
    coverage["resources"]["fixtures"].remove(target)
    coverage["artifacts"]["fixtures"].pop(target)
    _write_manifest(manifest_path, manifest)

    completed, result = _run_conformance(manifest_path)
    _assert_contract_failure(completed, result, target)


def test_public_runner_rejects_duplicate_case_id_before_lookup_or_execution(tmp_path):
    manifest_path = _copy_contract(tmp_path)
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    duplicate = copy.deepcopy(manifest["cases"][0])
    manifest["cases"].append(duplicate)
    _write_manifest(manifest_path, manifest)

    completed, result = _run_conformance(manifest_path)
    _assert_contract_failure(completed, result, duplicate["id"])


def test_public_registry_declares_exact_constraint_and_service_handler_inventory():
    registry = hypodoc.load_registry()
    authority = registry.get("coverage")
    assert isinstance(authority, dict), "registry lacks canonical coverage authority"
    declared = authority.get("handlers")
    assert isinstance(declared, list)
    assert len(declared) == len({item.get("id") for item in declared})
    normalized = {
        item["id"]: {"category": item["category"], "rules": item["rules"]}
        for item in declared
    }
    assert normalized == CANONICAL_HANDLERS


def _mutate_handler_authority(kind: str, manifest: dict) -> str:
    coverage = manifest["coverage"]
    if kind == "extra-constraint":
        marker = "not_a_canonical_constraint"
        coverage["handlers"][marker] = {"rules": ["surface.directive.known"]}
        coverage["rules"]["surface.directive.known"]["handlers"].append(marker)
        return marker
    if kind == "extra-owned-service":
        marker = "not_a_canonical_service"
        coverage["handlers"][marker] = {"rules": []}
        coverage["artifacts"]["schemas"]["../schemas/ir.schema.json"].append(
            f"handler:{marker}"
        )
        return marker
    if kind == "missing-canonical":
        marker = "known_directive"
        coverage["handlers"].pop(marker)
        coverage["rules"]["surface.directive.known"]["handlers"] = [
            "known_attributes"
        ]
        coverage["handlers"]["known_attributes"]["rules"].append(
            "surface.directive.known"
        )
        return marker
    raise AssertionError(kind)


@pytest.mark.parametrize(
    "kind",
    ["extra-constraint", "extra-owned-service", "missing-canonical"],
)
def test_public_runner_compares_coverage_handlers_to_canonical_inventory(
    tmp_path, kind
):
    manifest_path = _copy_contract(tmp_path)
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    marker = _mutate_handler_authority(kind, manifest)
    _write_manifest(manifest_path, manifest)

    completed, result = _run_conformance(manifest_path)
    _assert_contract_failure(completed, result, marker)
