from __future__ import annotations

import json
from pathlib import Path

import hypodoc


ROOT = Path(__file__).resolve().parents[3]
FIXTURES = ROOT / "fixtures/m4"
EXPECTED = json.loads((ROOT / "fixtures/expected/m4/positive.json").read_text())


def _validate(relative: str, mode: str = "canonical"):
    return hypodoc.validate_path(FIXTURES / relative, mode=mode).to_dict()


def _nodes(ir, feature):
    return sorted(
        (node for node in ir["semantic_nodes"].values() if node["feature_id"] == feature),
        key=lambda node: node["ast_path"],
    )


def _divs(blocks):
    for block in blocks:
        if block.get("t") != "Div":
            continue
        yield block
        yield from _divs(block["c"][1])


def _choice_div(ir, source_id):
    for block in _divs(ir["document"]["blocks"]):
        attr = block["c"][0]
        if attr[0] == source_id and "choice" in attr[1]:
            return block
    raise AssertionError(f"choice Div {source_id!r} not found")


def test_open_qa_retains_free_form_answer_and_solution():
    expected = EXPECTED["open"]
    result = _validate("canonical/open.md")
    assert result["valid"] is True, result["diagnostics"]
    ir = result["ir"]
    assert ir["features_used"] == expected["features"]
    qa = _nodes(ir, "qa")[0]
    assert qa["source_id"] == expected["qa_id"]
    assert qa["attributes"]["kind"] == expected["kind"]
    answer = _nodes(ir, "answer")[0]
    assert "choices" not in answer["attributes"]
    for feature in expected["retained"]:
        assert len(_nodes(ir, feature)) == 1


def test_single_choice_uses_explicit_ids_and_typed_selected_list():
    expected = EXPECTED["single"]
    result = _validate("canonical/single.md")
    assert result["valid"] is True, result["diagnostics"]
    ir = result["ir"]
    assert ir["features_used"] == expected["features"]
    assert _nodes(ir, "qa")[0]["source_id"] == expected["qa_id"]
    assert _nodes(ir, "qa")[0]["attributes"]["kind"] == expected["kind"]
    assert [node["source_id"] for node in _nodes(ir, "choice")] == expected["choice_order"]
    selected = _nodes(ir, "answer")[0]["attributes"]["choices"]
    assert selected == expected["selected"]
    assert isinstance(selected, list) and all(isinstance(item, str) for item in selected)


def test_multiple_choice_preserves_arbitrary_blocks_and_codeblock_exactly():
    expected = EXPECTED["multiple"]
    result = _validate("canonical/multiple.md")
    assert result["valid"] is True, result["diagnostics"]
    ir = result["ir"]
    assert ir["features_used"] == expected["features"]
    assert [node["source_id"] for node in _nodes(ir, "choice")] == expected["choice_order"]
    assert _nodes(ir, "answer")[0]["attributes"]["choices"] == expected["selected"]

    choice = _choice_div(ir, "choice-a")
    block_types = [block["t"] for block in choice["c"][1]]
    assert block_types == expected["choice_a_block_types"]
    code = next(block for block in choice["c"][1] if block["t"] == "CodeBlock")
    attr, text = code["c"]
    assert attr[0] == expected["codeblock"]["identifier"]
    assert attr[1] == expected["codeblock"]["classes"]
    assert attr[2] == expected["codeblock"]["attributes"]
    assert text == expected["codeblock"]["text"]
    assert not any(node.get("source_id") == "not-a-node" for node in ir["semantic_nodes"].values())


def test_reorder_changes_source_order_not_selected_correctness_ids():
    original = _validate("canonical/multiple.md")["ir"]
    reordered = _validate("canonical/multiple-reordered.md")["ir"]
    expected_original = EXPECTED["multiple"]
    expected_reordered = EXPECTED["multiple_reordered"]
    assert [node["source_id"] for node in _nodes(original, "choice")] == expected_original["choice_order"]
    assert [node["source_id"] for node in _nodes(reordered, "choice")] == expected_reordered["choice_order"]
    assert _nodes(original, "answer")[0]["attributes"]["choices"] == expected_original["selected"]
    assert _nodes(reordered, "answer")[0]["attributes"]["choices"] == expected_reordered["selected"]


def test_standalone_question_is_prompt_only_and_has_no_implicit_association():
    result = _validate("canonical/standalone-question.md")
    assert result["valid"] is True, result["diagnostics"]
    ir = result["ir"]
    assert ir["features_used"] == EXPECTED["standalone"]["features"]
    for feature in EXPECTED["standalone"]["forbidden_associated_features"]:
        assert _nodes(ir, feature) == []


def test_answer_visibility_sidecar_never_removes_answer_or_solution():
    source = (FIXTURES / "canonical/open.md").read_text()
    source = "---\nanswer_mode: student\n---\n\n" + source
    result = hypodoc.validate_text(source, "projection.md", mode="compatibility").to_dict()
    assert result["valid"] is True, result["diagnostics"]
    ir = result["ir"]
    assert len(_nodes(ir, "answer")) == len(_nodes(ir, "solution")) == 1
    assert "answer_mode" not in ir["document"]["meta"]
    assert "student" in json.dumps(ir["compatibility_extensions"], sort_keys=True)


def test_shared_semantic_attributes_contain_no_renderer_or_ordinal_correctness():
    ir = _validate("canonical/multiple.md")["ir"]
    forbidden = {"correct", "label", "display_label", "ordinal", "style", "layout", "answer_mode"}
    for node in ir["semantic_nodes"].values():
        assert forbidden.isdisjoint(node["attributes"])
    assert all(node["source_id"].startswith("choice-") for node in _nodes(ir, "choice"))
