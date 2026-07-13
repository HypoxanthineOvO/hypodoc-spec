from __future__ import annotations

import json
from pathlib import Path


FIXTURES = Path(__file__).resolve().parents[2] / "fixtures" / "m1"


def _walk(node):
    if isinstance(node, dict):
        yield node
        for value in node.values():
            yield from _walk(value)
    elif isinstance(node, list):
        for value in node:
            yield from _walk(value)


def test_codeblock_payload_is_opaque_and_byte_for_byte_stable(public_api, result_data):
    expected = json.loads((FIXTURES / "expected" / "codeblock.json").read_text(encoding="utf-8"))
    result = result_data(public_api.validate_path(FIXTURES / "protocol" / "codeblock.md", mode="canonical"))
    assert result["valid"] is True
    assert result["diagnostics"] == []
    codeblocks = [node for node in _walk(result["ir"]["document"]) if node.get("t") == "CodeBlock"]
    assert len(codeblocks) == 1
    attr, text = codeblocks[0]["c"]
    identifier, classes, attributes = attr
    assert {
        "identifier": identifier,
        "classes": classes,
        "attributes": attributes,
        "text": text,
    } == expected
