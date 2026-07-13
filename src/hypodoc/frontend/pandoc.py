"""Exact-version Pandoc JSON reader."""

from __future__ import annotations

import json
import os
from pathlib import Path
import re
import subprocess
from typing import Any

from hypodoc.frontend.source_index import SourceRange, range_at_line_column


PANDOC_VERSION = "3.10"
PANDOC_API_VERSION = [1, 23, 1, 2]
PANDOC_READER = "markdown+yaml_metadata_block+fenced_divs+header_attributes"


class PandocProtocolError(RuntimeError):
    def __init__(
        self,
        code: str,
        actual: Any,
        expected: Any,
        rule_id: str = "protocol.contract.valid",
        source_range: SourceRange | None = None,
    ) -> None:
        super().__init__(f"{code}: expected {expected!r}, got {actual!r}")
        self.code = code
        self.actual = actual
        self.expected = expected
        self.rule_id = rule_id
        self.source_range = source_range


def _parse_error_range(stderr: str, source: str) -> SourceRange | None:
    matches = list(
        re.finditer(
            r"(?:at\s+)?line\s+(?P<line>[0-9]+)"
            r"(?:,\s*column\s+(?P<column>[0-9]+))?",
            stderr,
            flags=re.IGNORECASE,
        )
    )
    if not matches:
        return None
    match = matches[-1]
    return range_at_line_column(
        source,
        int(match.group("line")),
        int(match.group("column") or "1"),
    )


def _binary() -> Path:
    configured = os.environ.get("HYPODOC_PANDOC")
    if not configured:
        raise PandocProtocolError(
            "PANDOC_VERSION_UNSUPPORTED",
            None,
            {"environment": "HYPODOC_PANDOC", "version": PANDOC_VERSION},
            "protocol.pandoc.version",
        )
    binary = Path(configured).expanduser()
    if not binary.is_file():
        raise PandocProtocolError(
            "PANDOC_VERSION_UNSUPPORTED",
            str(binary),
            PANDOC_VERSION,
            "protocol.pandoc.version",
        )
    return binary


def _version(binary: Path) -> str:
    try:
        completed = subprocess.run(
            [str(binary), "--version"],
            capture_output=True,
            check=False,
            text=True,
        )
    except OSError as exc:
        raise PandocProtocolError(
            "PANDOC_VERSION_UNSUPPORTED",
            str(exc),
            PANDOC_VERSION,
            "protocol.pandoc.version",
        ) from exc
    first = completed.stdout.splitlines()[0] if completed.stdout.splitlines() else ""
    actual = first.removeprefix("pandoc ").strip()
    if completed.returncode != 0 or actual != PANDOC_VERSION:
        raise PandocProtocolError(
            "PANDOC_VERSION_UNSUPPORTED",
            actual or completed.stderr.strip(),
            PANDOC_VERSION,
            "protocol.pandoc.version",
        )
    return actual


def read_markdown(source: str) -> tuple[dict[str, Any], str]:
    binary = _binary()
    version = _version(binary)
    pandoc_source = source[1:] if source.startswith("\ufeff") else source
    try:
        completed = subprocess.run(
            [str(binary), f"--from={PANDOC_READER}", "--to=json"],
            input=pandoc_source,
            capture_output=True,
            check=False,
            text=True,
            encoding="utf-8",
        )
    except OSError as exc:
        raise PandocProtocolError("CONTRACT_INVALID", str(exc), "valid Pandoc JSON") from exc
    if completed.returncode != 0:
        detail = completed.stderr.strip() or f"pandoc exit {completed.returncode}"
        raise PandocProtocolError(
            "CONTRACT_INVALID",
            detail,
            "parseable HypoDoc Markdown",
            source_range=_parse_error_range(detail, source),
        )
    try:
        document = json.loads(completed.stdout)
    except json.JSONDecodeError as exc:
        raise PandocProtocolError(
            "CONTRACT_INVALID", str(exc), "valid Pandoc JSON"
        ) from exc
    actual_api = document.get("pandoc-api-version")
    if actual_api != PANDOC_API_VERSION:
        raise PandocProtocolError(
            "PANDOC_VERSION_UNSUPPORTED",
            actual_api,
            PANDOC_API_VERSION,
            "protocol.pandoc.version",
        )
    if not isinstance(document.get("meta"), dict) or not isinstance(
        document.get("blocks"), list
    ):
        raise PandocProtocolError(
            "CONTRACT_INVALID", document, "Pandoc document object"
        )
    return document, version
