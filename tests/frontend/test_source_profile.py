from __future__ import annotations

import json
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[2]
FIXTURES = ROOT / "fixtures" / "m2"


def _validate(public_api, result_data, relative):
    return result_data(public_api.validate_path(FIXTURES / relative, mode="canonical"))


def _walk(value):
    if isinstance(value, dict):
        yield value
        for item in value.values():
            yield from _walk(item)
    elif isinstance(value, list):
        for item in value:
            yield from _walk(item)


def test_nested_variable_fences_align_to_their_pandoc_ast_paths(public_api, result_data):
    result = _validate(public_api, result_data, "positive/nested-variable-fences.md")
    assert result["valid"] is True and result["diagnostics"] == []
    nodes = result["ir"]["semantic_nodes"]
    assert isinstance(nodes, dict) and len(nodes) == 2
    paths = [node["ast_path"] for node in nodes.values()]
    assert paths == ["/blocks/0", "/blocks/0/c/1/1"]


def test_repeated_nodes_align_by_parent_and_order_without_guessing(public_api, result_data):
    result = _validate(public_api, result_data, "positive/repeated-nodes.md")
    assert result["valid"] is True
    nodes = list(result["ir"]["semantic_nodes"].values())
    assert [node["ast_path"] for node in nodes] == ["/blocks/0", "/blocks/1"]
    assert [node["attributes"]["title"] for node in nodes] == ["Repeated", "Repeated"]


@pytest.mark.parametrize(
    ("fixture", "identifier", "language", "attribute", "payload"),
    [
        (
            "positive/code-pseudo-backtick.md",
            "sample",
            "python",
            ["data-mode", "literal"],
            'line one\n\n::: {.question mystery="inside-code"}\n\\HypoKeep{raw_text}',
        ),
        (
            "positive/code-pseudo-tilde.md",
            "tilde",
            "text",
            ["data-mode", "literal"],
            '::: {.question mystery="inside-tilde"}\n  indented payload',
        ),
    ],
)
def test_code_fences_ignore_pseudo_directives_and_preserve_opaque_payload(
    public_api, result_data, fixture, identifier, language, attribute, payload
):
    result = _validate(public_api, result_data, fixture)
    assert result["valid"] is True and result["diagnostics"] == []
    blocks = [node for node in _walk(result["ir"]["document"]) if node.get("t") == "CodeBlock"]
    assert len(blocks) == 1
    attr, text = blocks[0]["c"]
    assert attr == [identifier, [language], [attribute]]
    assert text == payload
    assert len(result["ir"]["semantic_nodes"]) == 1


def test_indented_code_pseudo_directive_is_ordinary_markdown(public_api, result_data):
    result = _validate(public_api, result_data, "positive/indented-code-pseudo.md")
    assert result["valid"] is True and result["diagnostics"] == []
    assert result["ir"]["semantic_nodes"] == {}
    assert any(node.get("t") == "CodeBlock" for node in _walk(result["ir"]["document"]))


@pytest.mark.parametrize(
    ("fixture", "code"),
    [
        ("negative/list-directive.md", "SOURCE_INDEX_UNSUPPORTED_CONTAINER"),
        ("negative/quote-directive.md", "SOURCE_INDEX_UNSUPPORTED_CONTAINER"),
        ("negative/unclosed-fence.md", "SOURCE_INDEX_UNCLOSED_FENCE"),
        ("negative/duplicate-metadata.md", "DUPLICATE_METADATA_KEY"),
        ("negative/ambiguous-alignment.md", "SOURCE_INDEX_ALIGNMENT_FAILED"),
    ],
)
def test_fail_closed_source_profile_errors_are_protocol_results(
    public_api, result_data, fixture, code
):
    result = _validate(public_api, result_data, fixture)
    assert result["valid"] is False and result["exit_code"] == 2 and result["ir"] is None
    assert len(result["diagnostics"]) == 1
    diagnostic = result["diagnostics"][0]
    assert diagnostic["code"] == code
    assert isinstance(diagnostic["rule_id"], str) and diagnostic["rule_id"]
    assert "source_range" in diagnostic and "repair" in diagnostic


def test_later_metadata_fails_closed_in_canonical_mode(public_api, result_data):
    result = _validate(public_api, result_data, "negative/later-metadata.md")
    assert result["valid"] is False and result["exit_code"] == 2 and result["ir"] is None
    assert result["diagnostics"][0]["code"] in {
        "SOURCE_INDEX_ALIGNMENT_FAILED",
        "SOURCE_INDEX_UNSUPPORTED_CONTAINER",
        "DUPLICATE_METADATA_KEY",
    }


def test_source_mapping_stays_outside_semantic_equality_payload(public_api, result_data):
    canonical = result_data(
        public_api.validate_path(ROOT / "fixtures/m1/canonical/question.md", mode="canonical")
    )["ir"]
    compatible = result_data(
        public_api.validate_path(
            ROOT / "fixtures/m1/compatibility/question-style-text.md", mode="compatibility"
        )
    )["ir"]
    assert canonical["document"] == compatible["document"]
    assert canonical["semantic_nodes"] == compatible["semantic_nodes"]
    core = json.dumps(
        {"document": canonical["document"], "semantic_nodes": canonical["semantic_nodes"]},
        sort_keys=True,
    )
    assert "byte_offset" not in core and "source_range" not in core and "source_map" not in core
