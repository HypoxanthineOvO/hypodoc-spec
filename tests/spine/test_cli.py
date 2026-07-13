from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest


FIXTURES = Path(__file__).resolve().parents[2] / "fixtures" / "m1"


def _run_cli(*args, env=None):
    executable = shutil.which("hypodoc")
    if executable is None:
        return subprocess.CompletedProcess(["hypodoc", *args], 127, "", "public CLI executable not found")
    return subprocess.run(
        [executable, *args], text=True, capture_output=True, check=False, env=env or os.environ.copy()
    )


@pytest.mark.parametrize(
    ("fixture", "mode", "exit_code"),
    [
        ("canonical/question.md", "canonical", 0),
        ("negative/unknown-directive.md", "canonical", 1),
    ],
)
def test_cli_json_is_structurally_equal_to_public_api_result(
    public_api, result_data, fixture, mode, exit_code
):
    path = FIXTURES / fixture
    expected = result_data(public_api.validate_path(path, mode=mode))
    completed = _run_cli("validate", str(path), "--mode", mode, "--format", "json")
    assert completed.returncode == exit_code, completed.stderr
    assert completed.stderr == ""
    assert json.loads(completed.stdout) == expected


def test_malformed_manifest_is_protocol_exit_two(expected_diagnostics):
    completed = _run_cli(
        "conformance", "--manifest", str(FIXTURES / "protocol" / "malformed-manifest.json"), "--format", "json"
    )
    assert completed.returncode == 2, completed.stderr
    payload = json.loads(completed.stdout)
    diagnostic = payload["diagnostics"][0]
    expected = expected_diagnostics["contract"]
    for field, value in expected.items():
        assert diagnostic[field] == value
    for field in ("actual", "expected", "repair"):
        assert field in diagnostic
