from __future__ import annotations

import dataclasses
import importlib
import json
from pathlib import Path
from typing import Any

import pytest


ROOT = Path(__file__).resolve().parents[2]
FIXTURES = ROOT / "fixtures" / "m1"


def _json_value(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(key): _json_value(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_value(item) for item in value]
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if hasattr(value, "to_dict"):
        return _json_value(value.to_dict())
    if hasattr(value, "model_dump"):
        return _json_value(value.model_dump(mode="json"))
    if dataclasses.is_dataclass(value) and not isinstance(value, type):
        return _json_value(dataclasses.asdict(value))
    if hasattr(value, "__dict__"):
        return _json_value(vars(value))
    raise TypeError(f"public result value is not JSON encodable: {type(value)!r}")


@pytest.fixture
def public_api():
    try:
        module = importlib.import_module("hypodoc")
    except ModuleNotFoundError:
        pytest.fail("M1 public module 'hypodoc' is unavailable")
    missing = [name for name in ("validate_text", "validate_path", "ValidationResult") if not hasattr(module, name)]
    assert not missing, f"M1 public API is missing exports: {missing}"
    return module


@pytest.fixture
def result_data():
    return _json_value


@pytest.fixture
def expected_diagnostics():
    return json.loads((FIXTURES / "expected" / "diagnostics.json").read_text(encoding="utf-8"))
