from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import subprocess

import pytest

import hypodoc


ROOT = Path(__file__).resolve().parents[3]
FIXTURES = ROOT / "fixtures/m5"
MANIFEST = ROOT / "fixtures/manifest.json"


def _run_cli(*args: str) -> subprocess.CompletedProcess[str]:
    executable = shutil.which("hypodoc")
    assert executable is not None, "public hypodoc CLI is unavailable"
    return subprocess.run(
        [executable, *args],
        text=True,
        capture_output=True,
        check=False,
        env=os.environ.copy(),
    )


@pytest.mark.parametrize(
    ("relative", "mode", "expected_exit"),
    [
        ("canonical/comparison.md", "canonical", 0),
        ("negative/invalid-kind.md", "canonical", 1),
        ("canonical/comparison.md", "unsupported", 2),
    ],
)
def test_validate_cli_and_public_api_share_exact_exit_and_machine_result(
    relative, mode, expected_exit
):
    path = FIXTURES / relative
    api = hypodoc.validate_path(path, mode=mode).to_dict()
    completed = _run_cli(
        "validate", str(path), "--mode", mode, "--format", "json"
    )
    assert completed.returncode == api["exit_code"] == expected_exit
    assert completed.stderr == ""
    assert json.loads(completed.stdout) == api


def _table_cases() -> list[dict]:
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    return [case for case in manifest["cases"] if "tables" in case.get("tags", [])]


def _run_table_conformance() -> subprocess.CompletedProcess[str]:
    return _run_cli(
        "conformance",
        "--manifest",
        str(MANIFEST),
        "--select",
        "tables",
        "--format",
        "json",
    )


def test_table_conformance_runs_every_and_only_declared_public_case():
    declared = _table_cases()
    assert declared
    completed = _run_table_conformance()
    assert completed.returncode == 0, completed.stderr or completed.stdout
    assert completed.stderr == ""
    report = json.loads(completed.stdout)
    assert report["valid"] is True and report["exit_code"] == 0
    assert [case["id"] for case in report["cases"]] == [
        case["id"] for case in declared
    ]
    assert all(case["passed"] is True for case in report["cases"])


def test_table_conformance_observes_the_same_public_api_results():
    completed = _run_table_conformance()
    assert completed.returncode == 0, completed.stderr or completed.stdout
    observed = {
        case["id"]: case for case in json.loads(completed.stdout)["cases"]
    }
    for case in _table_cases():
        api = hypodoc.validate_path(
            ROOT / "fixtures" / case["input"], mode=case["mode"]
        ).to_dict()
        assert observed[case["id"]]["actual_exit_code"] == case["expected_exit_code"]
        assert observed[case["id"]]["result"] == api


def test_api_and_independent_cli_processes_are_deterministic():
    paths = [
        (FIXTURES / "canonical/comparison.md", "canonical"),
        (FIXTURES / "compatibility/legacy-comparison.md", "compatibility"),
        (FIXTURES / "negative/unknown-legacy-key.md", "compatibility"),
    ]
    for path, mode in paths:
        assert hypodoc.validate_path(path, mode=mode).to_json() == hypodoc.validate_path(
            path, mode=mode
        ).to_json()

    first = _run_table_conformance()
    second = _run_table_conformance()
    assert first.returncode == second.returncode == 0
    assert first.stderr == second.stderr == ""
    assert first.stdout == second.stdout
