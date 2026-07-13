from __future__ import annotations

import dataclasses
import importlib
from typing import Any

import pytest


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


@pytest.fixture
def public_api():
    module = importlib.import_module("hypodoc")
    assert hasattr(module, "validate_text") and hasattr(module, "validate_path")
    return module


@pytest.fixture
def result_data():
    return _json_value
