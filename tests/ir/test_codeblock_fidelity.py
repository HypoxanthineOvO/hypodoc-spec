from __future__ import annotations

import json
from pathlib import Path

import hypodoc


ROOT = Path(__file__).resolve().parents[2]
FIXTURES = ROOT / "fixtures/m5"
EXPECTED_CODE = json.loads(
    (ROOT / "fixtures/expected/m5/codeblock-fidelity.json").read_text(
        encoding="utf-8"
    )
)
EXPECTED_TABLE = json.loads(
    (ROOT / "fixtures/expected/m5/ordinary-table.json").read_text(encoding="utf-8")
)


def _walk(value):
    if isinstance(value, dict):
        yield value
        for child in value.values():
            yield from _walk(child)
    elif isinstance(value, list):
        for child in value:
            yield from _walk(child)


def _codeblocks(document: dict) -> list[dict]:
    result = []
    for block in _walk(document):
        if block.get("t") != "CodeBlock":
            continue
        attr, text = block["c"]
        result.append(
            {
                "identifier": attr[0],
                "classes": attr[1],
                "attributes": attr[2],
                "text": text,
            }
        )
    return result


def test_ordinary_yaml_non_yaml_and_nested_codeblocks_are_exactly_opaque():
    path = FIXTURES / "opaque/codeblocks.md"
    canonical = hypodoc.validate_path(path, mode="canonical").to_dict()
    compatible = hypodoc.validate_path(path, mode="compatibility").to_dict()
    assert canonical["valid"] and compatible["valid"], (
        canonical["diagnostics"],
        compatible["diagnostics"],
    )
    assert _codeblocks(canonical["ir"]["document"]) == EXPECTED_CODE["codeblocks"]
    assert _codeblocks(compatible["ir"]["document"]) == EXPECTED_CODE["codeblocks"]
    assert compatible["ir"]["document"] == canonical["ir"]["document"]
    assert compatible["ir"]["semantic_nodes"] == canonical["ir"]["semantic_nodes"]
    assert compatible["ir"]["compatibility_extensions"] == {}


def test_yaml_looking_text_outside_legacy_table_is_never_decoded():
    result = hypodoc.validate_path(
        FIXTURES / "opaque/codeblocks.md", mode="compatibility"
    ).to_dict()
    assert result["valid"] is True, result["diagnostics"]
    ir = result["ir"]
    assert ir["features_used"] == ["note"]
    assert set(ir["semantic_nodes"]) == {"note@/blocks/2"}
    encoded = json.dumps(ir["compatibility_extensions"], sort_keys=True)
    assert "comparison" not in encoded
    assert "rubric" not in encoded
    assert "must-not-be-decoded" not in encoded


def test_ordinary_markdown_table_remains_nonsemantic_and_unmodified():
    canonical = hypodoc.validate_path(
        FIXTURES / "ordinary/table.md", mode="canonical"
    ).to_dict()
    compatible = hypodoc.validate_path(
        FIXTURES / "ordinary/table.md", mode="compatibility"
    ).to_dict()
    assert canonical["valid"] and compatible["valid"]
    assert canonical["ir"]["features_used"] == EXPECTED_TABLE["features_used"] == []
    assert canonical["ir"]["semantic_nodes"] == EXPECTED_TABLE["semantic_nodes"] == {}
    assert canonical["ir"]["document"]["blocks"][0]["t"] == EXPECTED_TABLE["block_type"]
    assert compatible["ir"]["document"] == canonical["ir"]["document"]
    assert compatible["ir"]["semantic_nodes"] == {}
    assert compatible["ir"]["compatibility_extensions"] == {}
