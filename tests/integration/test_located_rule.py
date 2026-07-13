from __future__ import annotations

import dataclasses
import importlib
import json
from pathlib import Path
import shutil
import subprocess
from typing import Any

import pytest


ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "fixtures" / "negative" / "core" / "unknown-attribute.md"
EXPECTED = ROOT / "fixtures" / "expected" / "m2" / "unknown-attribute.json"


def _json_value(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(key): _json_value(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_value(item) for item in value]
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if hasattr(value, "to_dict"):
        return _json_value(value.to_dict())
    if dataclasses.is_dataclass(value) and not isinstance(value, type):
        return _json_value(dataclasses.asdict(value))
    raise TypeError(f"public result value is not JSON encodable: {type(value)!r}")


def _cli(*args):
    executable = shutil.which("hypodoc")
    assert executable is not None, "public hypodoc CLI is unavailable"
    return subprocess.run([executable, *args], text=True, capture_output=True, check=False)


def test_unknown_attribute_public_api_matches_hand_authored_located_golden():
    public_api = importlib.import_module("hypodoc")
    expected = json.loads(EXPECTED.read_text(encoding="utf-8"))
    first = _json_value(public_api.validate_path(SOURCE, mode="canonical"))
    second = _json_value(public_api.validate_path(SOURCE, mode="canonical"))
    assert first == second == expected


def test_unknown_attribute_cli_matches_api_machine_contract_and_exit_one():
    public_api = importlib.import_module("hypodoc")
    api_result = _json_value(public_api.validate_path(SOURCE, mode="canonical"))
    first = _cli("validate", str(SOURCE), "--mode", "canonical", "--format", "json")
    second = _cli("validate", str(SOURCE), "--mode", "canonical", "--format", "json")
    assert first.returncode == second.returncode == 1
    assert first.stderr == second.stderr == ""
    assert first.stdout == second.stdout
    assert json.loads(first.stdout) == api_result


@pytest.mark.parametrize(
    "relative",
    [
        "list-directive.md",
        "quote-directive.md",
        "unclosed-fence.md",
        "duplicate-metadata.md",
        "ambiguous-alignment.md",
    ],
)
def test_alignment_failures_are_cli_protocol_exit_two(relative):
    path = ROOT / "fixtures" / "m2" / "negative" / relative
    completed = _cli("validate", str(path), "--mode", "canonical", "--format", "json")
    assert completed.returncode == 2
    assert completed.stderr == ""
    result = json.loads(completed.stdout)
    assert result["valid"] is False and result["exit_code"] == 2 and result["ir"] is None
    assert len(result["diagnostics"]) == 1
    assert result["diagnostics"][0]["code"].startswith(("SOURCE_INDEX_", "DUPLICATE_METADATA_"))
