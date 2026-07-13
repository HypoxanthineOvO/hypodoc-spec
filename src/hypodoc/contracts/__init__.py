"""Packaged machine-contract loading."""

from __future__ import annotations

from importlib import resources
import json
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator


SCHEMA_FILES = {
    "registry": "feature-registry.schema.json",
    "ir": "ir.schema.json",
    "diagnostics": "diagnostics.schema.json",
    "manifest": "fixture-manifest.schema.json",
    "capability": "capability-manifest.schema.json",
}


def load_schema(kind: str) -> dict[str, Any]:
    try:
        filename = SCHEMA_FILES[kind]
    except KeyError as exc:
        raise ValueError(f"unknown contract schema: {kind}") from exc

    packaged = resources.files("hypodoc").joinpath("resources", "schemas", filename)
    if packaged.is_file():
        return json.loads(packaged.read_text(encoding="utf-8"))

    source = Path(__file__).resolve().parents[3] / "schemas" / filename
    return json.loads(source.read_text(encoding="utf-8"))


def validate_contract(kind: str, value: Any) -> None:
    schema = load_schema(kind)
    Draft202012Validator.check_schema(schema)
    Draft202012Validator(schema).validate(value)
