from __future__ import annotations

import json
from pathlib import Path

import pytest

import hypodoc


ROOT = Path(__file__).resolve().parents[3]
FIXTURES = ROOT / "fixtures/m5"
EXPECTED = json.loads(
    (ROOT / "fixtures/expected/m5/canonical-comparison.json").read_text(
        encoding="utf-8"
    )
)


def _validate(relative: str, mode: str = "canonical") -> dict:
    return hypodoc.validate_path(FIXTURES / relative, mode=mode).to_dict()


def _table_node(ir: dict) -> dict:
    nodes = [
        node
        for node in ir["semantic_nodes"].values()
        if node["feature_id"] == "table"
    ]
    assert len(nodes) == 1
    return nodes[0]


def _table_div(ir: dict) -> dict:
    blocks = ir["document"]["blocks"]
    assert len(blocks) == 1 and blocks[0]["t"] == "Div"
    return blocks[0]


def test_canonical_table_emits_typed_id_kind_caption_and_one_pandoc_table():
    result = _validate("canonical/comparison.md")
    assert result["valid"] is True, result["diagnostics"]
    ir = result["ir"]
    assert ir["pandoc_version"] == EXPECTED["pandoc_version"] == "3.10"
    assert ir["pandoc_api_version"] == EXPECTED["pandoc_api_version"] == [1, 23, 1, 2]
    assert ir["features_used"] == EXPECTED["features_used"] == ["table"]
    assert ir["compatibility_extensions"] == {}

    node = _table_node(ir)
    assert node == EXPECTED["table"]
    assert isinstance(node["source_id"], str)
    assert node["attributes"] == {"caption": "Comparison", "kind": "comparison"}

    controlled = _table_div(ir)
    assert controlled["c"][0] == [
        "table-id",
        ["table"],
        [["kind", "comparison"], ["caption", "Comparison"]],
    ]
    assert [block["t"] for block in controlled["c"][1]] == ["Table"]


@pytest.mark.parametrize("kind", ["default", "comparison", "checklist", "rubric"])
def test_every_canonical_semantic_kind_is_typed_without_visual_promises(kind):
    source = (
        f'::: {{.table #table-{kind} kind="{kind}" caption="Typed"}}\n'
        "| Item | Result |\n|---|---|\n| A | Pass |\n:::\n"
    )
    result = hypodoc.validate_text(source, f"{kind}.md", mode="canonical").to_dict()
    assert result["valid"] is True, result["diagnostics"]
    node = _table_node(result["ir"])
    assert node["source_id"] == f"table-{kind}"
    assert node["attributes"] == {"caption": "Typed", "kind": kind}
    assert not {
        "long",
        "density",
        "width",
        "striped",
        "columns",
        "alignment",
        "weight",
    } & set(node["attributes"])


def test_omitted_kind_has_the_renderer_neutral_default_and_caption_is_optional():
    result = _validate("canonical/default.md")
    assert result["valid"] is True, result["diagnostics"]
    node = _table_node(result["ir"])
    assert node["source_id"] == "default-table"
    assert node["attributes"] == {"kind": "default"}


def test_controlled_table_reuses_the_unmodified_ordinary_pandoc_table_ast():
    controlled = _validate("canonical/comparison.md")["ir"]
    ordinary = _validate("ordinary/table.md")["ir"]
    controlled_table = _table_div(controlled)["c"][1][0]
    assert ordinary["semantic_nodes"] == {}
    assert ordinary["features_used"] == []
    assert ordinary["document"]["blocks"] == [controlled_table]


def test_canonical_source_is_mode_invariant_and_needs_no_compatibility_sidecar():
    canonical = _validate("canonical/comparison.md", mode="canonical")
    compatible = _validate("canonical/comparison.md", mode="compatibility")
    assert canonical["valid"] and compatible["valid"]
    assert compatible["ir"]["document"] == canonical["ir"]["document"]
    assert compatible["ir"]["semantic_nodes"] == canonical["ir"]["semantic_nodes"]
    assert compatible["ir"]["compatibility_extensions"] == {}
