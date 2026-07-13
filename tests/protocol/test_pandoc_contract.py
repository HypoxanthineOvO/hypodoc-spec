from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path


FIXTURES = Path(__file__).resolve().parents[2] / "fixtures" / "m1"


def test_wrong_pandoc_binary_is_protocol_failure_not_validation_failure(
    public_api, result_data, expected_diagnostics, monkeypatch
):
    system_pandoc = shutil.which("pandoc")
    assert system_pandoc is not None
    version = subprocess.run([system_pandoc, "--version"], text=True, capture_output=True, check=True).stdout
    assert version.splitlines()[0] == "pandoc 3.1.3"
    monkeypatch.setenv("HYPODOC_PANDOC", system_pandoc)
    result = result_data(public_api.validate_path(FIXTURES / "canonical" / "question.md", mode="canonical"))
    assert result["valid"] is False
    assert result["ir"] is None
    diagnostic = result["diagnostics"][0]
    expected = expected_diagnostics["pandoc_version"]
    expected_contains = expected.get("expected_contains", [])
    for field, value in expected.items():
        if field == "expected_contains":
            continue
        assert diagnostic[field] == value
    for field in ("actual", "expected", "repair"):
        assert field in diagnostic
    actual_text = json.dumps(diagnostic["actual"], sort_keys=True)
    expected_text = json.dumps(diagnostic["expected"], sort_keys=True)
    assert "3.1.3" in actual_text
    for value in expected_contains:
        assert value in expected_text


def test_wrong_pandoc_cli_exit_is_two_not_one(expected_diagnostics):
    executable = shutil.which("hypodoc")
    assert executable is not None, "M1 public CLI executable is unavailable"
    env = os.environ.copy()
    env["HYPODOC_PANDOC"] = shutil.which("pandoc") or "pandoc"
    completed = subprocess.run(
        [executable, "validate", str(FIXTURES / "canonical" / "question.md"), "--format", "json"],
        text=True,
        capture_output=True,
        check=False,
        env=env,
    )
    assert completed.returncode == 2, completed.stderr
    diagnostic = json.loads(completed.stdout)["diagnostics"][0]
    assert diagnostic["code"] == expected_diagnostics["pandoc_version"]["code"]
