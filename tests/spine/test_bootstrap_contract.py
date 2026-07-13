from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]


def test_public_api_contract_is_executable_from_a_clean_python_process():
    probe = r'''
import importlib
import json

result = {
    "module": False,
    "validate_text": False,
    "validate_path": False,
    "ValidationResult": False,
}
try:
    public = importlib.import_module("hypodoc")
except ModuleNotFoundError:
    public = None
if public is not None:
    result["module"] = True
    for name in ("validate_text", "validate_path", "ValidationResult"):
        result[name] = hasattr(public, name)
print(json.dumps(result, sort_keys=True))
'''
    completed = subprocess.run([sys.executable, "-c", probe], text=True, capture_output=True, check=False)
    assert completed.returncode == 0, completed.stderr
    assert json.loads(completed.stdout) == {
        "module": True,
        "validate_text": True,
        "validate_path": True,
        "ValidationResult": True,
    }


def test_public_cli_contract_is_executable():
    executable = shutil.which("hypodoc")
    observed = {"executable": executable is not None}
    if executable is not None:
        completed = subprocess.run(
            [
                executable,
                "validate",
                str(ROOT / "fixtures" / "m1" / "canonical" / "question.md"),
                "--mode",
                "canonical",
                "--format",
                "json",
            ],
            text=True,
            capture_output=True,
            check=False,
        )
        observed["exit_code"] = completed.returncode
        try:
            observed["valid"] = json.loads(completed.stdout).get("valid")
        except json.JSONDecodeError:
            observed["valid"] = None
    assert observed == {"executable": True, "exit_code": 0, "valid": True}
