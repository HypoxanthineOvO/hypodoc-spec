from __future__ import annotations

import copy
import json
import os
from pathlib import Path
import shutil
import subprocess

import hypodoc
import pytest


ROOT = Path(__file__).resolve().parents[2]
MANIFEST = ROOT / "fixtures/manifest.json"
PANDOC = ROOT / ".tools/pandoc/3.10/bin/pandoc"


def _manifest() -> dict:
    return json.loads(MANIFEST.read_text(encoding="utf-8"))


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
    report = manifest.parent / "coverage-report.json"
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


def _expected_diagnostic(reference: str) -> dict:
    relative, separator, anchor = reference.partition("#")
    assert separator and anchor, reference
    document = json.loads((ROOT / "fixtures" / relative).read_text(encoding="utf-8"))
    expected = document[anchor]
    assert set(expected) == {"code", "rule_id"}
    return expected


def test_all_m6_negative_cases_are_valid_public_fixture_and_golden_pairs(monkeypatch):
    monkeypatch.setenv("HYPODOC_PANDOC", str(PANDOC))
    manifest = _manifest()
    cases = [
        case
        for case in manifest["cases"]
        if {"m6", "negative"} <= set(case.get("tags", []))
    ]
    assert len(cases) == 31
    assert len({case["id"] for case in cases}) == len(cases)

    declared_inputs = {case["input"] for case in cases}
    physical_negatives = {
        path.relative_to(ROOT / "fixtures").as_posix()
        for path in (ROOT / "fixtures/m6/negative").glob("*.md")
    }
    assert physical_negatives <= declared_inputs

    for case in cases:
        result = hypodoc.validate_path(
            ROOT / "fixtures" / case["input"], mode=case["mode"]
        )
        assert result.exit_code == case["expected_exit_code"], case["id"]
        assert result.ir is None, case["id"]
        expected = _expected_diagnostic(case["expected_result"])
        matches = [
            diagnostic
            for diagnostic in result.diagnostics
            if diagnostic["code"] == expected["code"]
            and diagnostic["rule_id"] == expected["rule_id"]
        ]
        assert len(matches) == 1, case["id"]


def test_public_manifest_accepts_the_complete_bidirectional_coverage_graph(tmp_path):
    manifest = _copy_contract(tmp_path)
    completed, report = _run_conformance(manifest)
    assert completed.returncode == 0
    assert report["protocol"] == "hypodoc.conformance/v1"
    assert report["valid"] is True and report["exit_code"] == 0
    assert len(report["cases"]) == len(_manifest()["cases"])
    assert all(case["passed"] is True for case in report["cases"])


MUTATIONS = [
    ("missing-registry-digest", "registry_digest"),
    ("wrong-registry-digest", "0000000000000000000000000000000000000000000000000000000000000000"),
    ("missing-feature", "note"),
    ("unknown-feature", "not-a-registry-feature"),
    ("missing-rule", "surface.directive.known"),
    ("unknown-rule", "not.a.registry.rule"),
    ("missing-handler", "known_directive"),
    ("unknown-handler", "not_a_public_handler"),
    ("unowned-diagnostic", "UNKNOWN_DIRECTIVE"),
    ("missing-focused-negative", "surface.directive.known"),
    ("orphan-fixture", "orphan-fixture.md"),
    ("orphan-golden", "orphan-golden.json"),
    ("orphan-schema", "orphan.schema.json"),
    ("malformed-coverage", "rules"),
]


def _mutate(kind: str, manifest: dict, workspace: Path) -> None:
    coverage = manifest["coverage"]
    if kind == "missing-registry-digest":
        manifest.pop("registry_digest")
    elif kind == "wrong-registry-digest":
        manifest["registry_digest"] = f"sha256:{'0' * 64}"
    elif kind == "missing-feature":
        coverage["features"].pop("note")
    elif kind == "unknown-feature":
        coverage["features"]["not-a-registry-feature"] = copy.deepcopy(
            coverage["features"]["note"]
        )
    elif kind == "missing-rule":
        coverage["rules"].pop("surface.directive.known")
    elif kind == "unknown-rule":
        coverage["rules"]["not.a.registry.rule"] = copy.deepcopy(
            coverage["rules"]["surface.directive.known"]
        )
    elif kind == "missing-handler":
        coverage["handlers"].pop("known_directive")
    elif kind == "unknown-handler":
        coverage["rules"]["surface.directive.known"]["handlers"].append(
            "not_a_public_handler"
        )
    elif kind == "unowned-diagnostic":
        coverage["diagnostics"].pop("UNKNOWN_DIRECTIVE")
    elif kind == "missing-focused-negative":
        coverage["rules"]["surface.directive.known"]["negative_cases"] = []
    elif kind == "orphan-fixture":
        (workspace / "fixtures/m6/orphan-fixture.md").write_text(
            "::: {.note}\nOrphan.\n:::\n", encoding="utf-8"
        )
    elif kind == "orphan-golden":
        (workspace / "fixtures/expected/m6/orphan-golden.json").write_text(
            "{}\n", encoding="utf-8"
        )
    elif kind == "orphan-schema":
        (workspace / "schemas/orphan.schema.json").write_text(
            '{"$schema":"https://json-schema.org/draft/2020-12/schema"}\n',
            encoding="utf-8",
        )
    elif kind == "malformed-coverage":
        coverage["rules"] = []
    else:  # pragma: no cover - the parametrization is the closed mutation set
        raise AssertionError(kind)


@pytest.mark.parametrize(("kind", "marker"), MUTATIONS, ids=[item[0] for item in MUTATIONS])
def test_public_runner_rejects_incomplete_unknown_or_orphaned_coverage(
    tmp_path, kind, marker
):
    manifest_path = _copy_contract(tmp_path)
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    _mutate(kind, manifest, tmp_path)
    _write_manifest(manifest_path, manifest)

    completed, result = _run_conformance(manifest_path)
    assert completed.returncode == 2
    assert result["protocol"] == "hypodoc.validation/v1"
    assert result["valid"] is False and result["exit_code"] == 2
    assert result["ir"] is None
    assert result["diagnostics"]
    rendered_diagnostics = json.dumps(result["diagnostics"], ensure_ascii=False)
    if "'coverage' was unexpected" in rendered_diagnostics:
        pytest.fail("runner rejected the coverage field before evaluating the mutation")
    assert marker in rendered_diagnostics
