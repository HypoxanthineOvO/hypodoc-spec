"""Stable public validation result models and deterministic JSON codecs."""

from __future__ import annotations

from dataclasses import dataclass
import json
import os
from pathlib import Path
import tempfile
from typing import Any


JsonObject = dict[str, Any]


def canonical_json(value: Any) -> str:
    """Serialize a JSON value deterministically without machine-local formatting."""

    return json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    )


def atomic_write_json(path: str | Path, value: Any) -> None:
    """Atomically persist the same canonical JSON line used by public CLIs."""

    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            newline="\n",
            dir=destination.parent,
            prefix=f".{destination.name}.",
            suffix=".tmp",
            delete=False,
        ) as stream:
            temporary = Path(stream.name)
            stream.write(canonical_json(value))
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, destination)
    finally:
        if temporary is not None and temporary.exists():
            temporary.unlink()


@dataclass(frozen=True, slots=True)
class ValidationResult:
    """Complete outcome of one validation operation."""

    valid: bool
    exit_code: int
    diagnostics: tuple[JsonObject, ...] = ()
    ir: JsonObject | None = None

    def to_dict(self) -> JsonObject:
        return {
            "protocol": "hypodoc.validation/v1",
            "valid": self.valid,
            "exit_code": self.exit_code,
            "diagnostics": [dict(item) for item in self.diagnostics],
            "ir": self.ir,
        }

    def to_json(self) -> str:
        return canonical_json(self.to_dict())


def valid_result(ir: JsonObject) -> ValidationResult:
    return ValidationResult(valid=True, exit_code=0, ir=ir)


def validation_error(*diagnostics: JsonObject) -> ValidationResult:
    return ValidationResult(valid=False, exit_code=1, diagnostics=tuple(diagnostics))


def protocol_error(
    code: str,
    actual: Any,
    expected: Any,
    *,
    rule_id: str = "protocol.contract.valid",
    source_range: JsonObject | None = None,
) -> ValidationResult:
    diagnostic = {
        "code": code,
        "rule_id": rule_id,
        "severity": "error",
        "source_range": source_range,
        "actual": actual,
        "expected": expected,
        "repair": {"kind": "none", "replacement": None},
    }
    return ValidationResult(valid=False, exit_code=2, diagnostics=(diagnostic,))
