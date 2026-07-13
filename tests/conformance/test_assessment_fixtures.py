from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import subprocess

import hypodoc


ROOT = Path(__file__).resolve().parents[2]
MANIFEST_PATH = ROOT / "fixtures/manifest.json"


def _assessment_cases():
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    return [case for case in manifest["cases"] if "assessment" in case.get("tags", [])]


def _run_conformance():
    executable = shutil.which("hypodoc")
    assert executable is not None
    return subprocess.run(
        [executable, "conformance", "--manifest", str(MANIFEST_PATH), "--select", "assessment", "--format", "json"],
        text=True,
        capture_output=True,
        check=False,
        env=os.environ.copy(),
    )


def test_assessment_selection_runs_every_and_only_declared_assessment_case():
    declared = _assessment_cases()
    completed = _run_conformance()
    assert completed.returncode == 0, completed.stderr
    assert completed.stderr == ""
    report = json.loads(completed.stdout)
    assert report["valid"] is True and report["exit_code"] == 0
    assert [case["id"] for case in report["cases"]] == [case["id"] for case in declared]
    assert all(case["passed"] is True for case in report["cases"])


def test_assessment_conformance_observes_the_same_public_api_exit_contract():
    completed = _run_conformance()
    assert completed.returncode == 0
    by_id = {case["id"]: case for case in json.loads(completed.stdout)["cases"]}
    for case in _assessment_cases():
        api = hypodoc.validate_path(ROOT / "fixtures" / case["input"], mode=case["mode"])
        observed = by_id[case["id"]]
        assert api.exit_code == case["expected_exit_code"] == observed["actual_exit_code"]
        assert api.to_dict() == observed["result"]


def test_validate_cli_matches_public_api_for_typed_graph_and_diagnostic():
    executable = shutil.which("hypodoc")
    assert executable is not None
    for relative, mode in [
        ("m4/canonical/multiple.md", "canonical"),
        ("m4/negative/dangling-answer-ref.md", "canonical"),
    ]:
        path = ROOT / "fixtures" / relative
        api = hypodoc.validate_path(path, mode=mode).to_dict()
        completed = subprocess.run(
            [executable, "validate", str(path), "--mode", mode, "--format", "json"],
            text=True, capture_output=True, check=False, env=os.environ.copy()
        )
        assert completed.returncode == api["exit_code"]
        assert json.loads(completed.stdout) == api


def test_assessment_conformance_json_is_deterministic():
    first = _run_conformance()
    second = _run_conformance()
    assert first.returncode == second.returncode == 0
    assert first.stdout == second.stdout
