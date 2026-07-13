"""Stable machine-diagnostic construction and source ordering."""

from __future__ import annotations

from typing import Any

from hypodoc.frontend.source_index import SourceRange
from hypodoc.protocol import canonical_json


def diagnostic(
    code: str,
    rule_id: str,
    actual: Any,
    expected: Any,
    repair_kind: str = "none",
    replacement: Any = None,
    source_range: SourceRange | None = None,
) -> dict[str, Any]:
    return {
        "code": code,
        "rule_id": rule_id,
        "severity": "error",
        "source_range": source_range.to_dict() if source_range is not None else None,
        "actual": actual,
        "expected": expected,
        "repair": {"kind": repair_kind, "replacement": replacement},
    }


def sort_diagnostics(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    def key(item: dict[str, Any]) -> tuple[object, ...]:
        source_range = item.get("source_range")
        offset = (
            source_range["start"]["byte_offset"]
            if isinstance(source_range, dict)
            else 2**63 - 1
        )
        return (
            offset,
            item["code"],
            item["rule_id"],
            canonical_json(item.get("actual")),
        )

    return sorted(items, key=key)
