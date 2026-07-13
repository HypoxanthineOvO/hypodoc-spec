from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import subprocess

import pytest

import hypodoc


ROOT = Path(__file__).resolve().parents[2]
FIXTURES = ROOT / "fixtures/m5"
EXPECTED = json.loads(
    (ROOT / "fixtures/expected/m5/legacy-comparison.json").read_text(
        encoding="utf-8"
    )
)


def _table_node(ir: dict) -> dict:
    nodes = [
        node
        for node in ir["semantic_nodes"].values()
        if node["feature_id"] == "table"
    ]
    assert len(nodes) == 1
    return nodes[0]


def _canonical_source(table_id: str, kind: str | None, caption: str) -> str:
    kind_attribute = f' kind="{kind}"' if kind is not None else ""
    return (
        f'::: {{.table #{table_id}{kind_attribute} caption="{caption}"}}\n'
        "| Item | Result |\n|---|---|\n| A | Pass |\n:::\n"
    )


def _legacy_source(
    table_id: str,
    legacy_type: str,
    caption: str,
    extra_config: str = "",
) -> str:
    suffix = f"\n{extra_config.rstrip()}" if extra_config.strip() else ""
    return (
        "::: {.table}\n```yaml\n"
        f"type: {legacy_type}\ncaption: {caption}\nlabel: {table_id}{suffix}\n"
        "```\n\n| Item | Result |\n|---|---|\n| A | Pass |\n:::\n"
    )


def _assert_exact_core_equivalence(canonical: dict, legacy: dict) -> None:
    assert canonical["valid"] and legacy["valid"], (
        canonical["diagnostics"],
        legacy["diagnostics"],
    )
    assert legacy["ir"]["document"] == canonical["ir"]["document"]
    assert legacy["ir"]["semantic_nodes"] == canonical["ir"]["semantic_nodes"]


def _validate_text_with_public_cli(source: str, source_name: str, tmp_path: Path):
    api = hypodoc.validate_text(
        source, source_name=source_name, mode="compatibility"
    ).to_dict()
    path = tmp_path / source_name
    path.write_text(source, encoding="utf-8")
    executable = shutil.which("hypodoc")
    assert executable is not None, "public hypodoc CLI is unavailable"
    completed = subprocess.run(
        [
            executable,
            "validate",
            str(path),
            "--mode",
            "compatibility",
            "--format",
            "json",
        ],
        text=True,
        capture_output=True,
        check=False,
        env=os.environ.copy(),
    )
    assert completed.stderr == ""
    return api, completed.returncode, json.loads(completed.stdout)


def test_evidenced_legacy_table_normalizes_to_exact_canonical_core_payload():
    canonical = hypodoc.validate_path(
        FIXTURES / "canonical/comparison.md", mode="canonical"
    ).to_dict()
    legacy_path = FIXTURES / "compatibility/legacy-comparison.md"
    first = hypodoc.validate_path(legacy_path, mode="compatibility").to_dict()
    second = hypodoc.validate_path(legacy_path, mode="compatibility").to_dict()
    assert first == second
    _assert_exact_core_equivalence(canonical, first)

    ir = first["ir"]
    assert ir["pandoc_version"] == EXPECTED["pandoc_version"] == "3.10"
    assert ir["pandoc_api_version"] == EXPECTED["pandoc_api_version"]
    assert ir["features_used"] == EXPECTED["features_used"] == ["table"]
    assert _table_node(ir) == EXPECTED["table"]
    assert canonical["ir"]["compatibility_extensions"] == {}
    assert ir["compatibility_extensions"]


def test_every_legacy_visual_hint_is_sidecar_only_and_never_core_semantics():
    legacy = hypodoc.validate_path(
        FIXTURES / "compatibility/legacy-comparison.md", mode="compatibility"
    ).to_dict()
    assert legacy["valid"] is True, legacy["diagnostics"]
    ir = legacy["ir"]
    core = json.dumps(
        {"document": ir["document"], "semantic_nodes": ir["semantic_nodes"]},
        sort_keys=True,
    )
    sidecar = json.dumps(ir["compatibility_extensions"], sort_keys=True)

    for field in ("long", "density", "width", "header", "striped", "columns"):
        assert field not in core
        assert field in sidecar
    for field in ("align", "weight"):
        assert field not in json.dumps(ir["semantic_nodes"], sort_keys=True)
        assert field in sidecar
    for value in ("compact", "left", "right", "0.92"):
        assert value in sidecar
    assert _table_node(ir)["attributes"] == {
        "caption": "Comparison",
        "kind": "comparison",
    }


@pytest.mark.parametrize("kind", ["default", "comparison", "checklist", "rubric"])
def test_evidenced_legacy_semantic_types_map_to_the_same_canonical_kind(kind):
    canonical = hypodoc.validate_text(
        _canonical_source(
            f"table-{kind}", None if kind == "default" else kind, "Typed"
        ),
        f"canonical-{kind}.md",
        mode="canonical",
    ).to_dict()
    legacy = hypodoc.validate_text(
        _legacy_source(f"table-{kind}", kind, "Typed"),
        f"legacy-{kind}.md",
        mode="compatibility",
    ).to_dict()
    _assert_exact_core_equivalence(canonical, legacy)
    assert _table_node(legacy["ir"])["attributes"]["kind"] == kind


@pytest.mark.parametrize("visual_type", ["cheatsheet", "compact", "long"])
def test_legacy_visual_types_normalize_to_default_kind_and_remain_in_sidecar(
    visual_type,
):
    canonical = hypodoc.validate_text(
        _canonical_source("table-visual", None, "Visual"),
        f"canonical-{visual_type}.md",
        mode="canonical",
    ).to_dict()
    legacy = hypodoc.validate_text(
        _legacy_source("table-visual", visual_type, "Visual"),
        f"legacy-{visual_type}.md",
        mode="compatibility",
    ).to_dict()
    _assert_exact_core_equivalence(canonical, legacy)
    assert _table_node(legacy["ir"])["attributes"] == {
        "caption": "Visual",
        "kind": "default",
    }
    assert visual_type not in json.dumps(legacy["ir"]["semantic_nodes"], sort_keys=True)
    assert visual_type in json.dumps(
        legacy["ir"]["compatibility_extensions"], sort_keys=True
    )


@pytest.mark.parametrize(
    ("density", "alignment"),
    [("compact", "left"), ("normal", "center"), ("comfortable", "right")],
)
def test_only_ledger_enumerated_density_and_alignment_values_are_accepted(
    density, alignment
):
    extra = (
        f"density: {density}\n"
        "width: 1.0\n"
        "columns:\n"
        f"  - align: {alignment}\n"
        "    width: 1.0\n"
        "    weight: 1"
    )
    result = hypodoc.validate_text(
        _legacy_source("table-enum", "default", "Enums", extra),
        f"legacy-{density}-{alignment}.md",
        mode="compatibility",
    ).to_dict()
    assert result["valid"] is True, result["diagnostics"]
    assert _table_node(result["ir"])["attributes"] == {
        "caption": "Enums",
        "kind": "default",
    }
    sidecar = json.dumps(result["ir"]["compatibility_extensions"], sort_keys=True)
    assert density in sidecar and alignment in sidecar


@pytest.mark.parametrize(
    ("case_id", "caption"),
    [
        ("comment", "# comment"),
        ("sequence", "- item"),
        ("mapping-key", "? item"),
        ("mapping-value", ": item"),
        ("flow-entry", ",item"),
        ("directive", "%item"),
        ("flow_sequence_close", "]item"),
        ("flow_mapping_close", "}item"),
    ],
)
def test_legacy_caption_rejects_forbidden_plain_scalar_leading_indicators(
    case_id, caption
):
    result = hypodoc.validate_text(
        _legacy_source("table-scalar", "default", caption),
        f"legacy-caption-{case_id}.md",
        mode="compatibility",
    ).to_dict()
    assert result["valid"] is False
    assert result["exit_code"] == 1
    assert result["ir"] is None
    matches = [
        item
        for item in result["diagnostics"]
        if item["code"] == "COMPATIBILITY_VALUE_UNSUPPORTED"
        and item["rule_id"] == "compatibility.table.yaml"
    ]
    assert len(matches) == 1, result["diagnostics"]
    diagnostic = matches[0]
    assert diagnostic["severity"] == "error"
    assert diagnostic["source_range"] is not None
    assert diagnostic["source_range"]["start"]["line"] == 2
    assert diagnostic["actual"] is not None
    assert diagnostic["expected"] is not None
    assert diagnostic["repair"] == {"kind": "remove", "replacement": ""}


@pytest.mark.parametrize(
    ("case_id", "caption"),
    [
        ("dash_eof", "-"),
        ("dash_space", "- "),
        ("dash_two_spaces", "-  "),
        ("question_eof", "?"),
        ("question_space", "? "),
        ("question_two_spaces", "?  "),
        ("colon_space", ": "),
        ("colon_two_spaces", ":  "),
    ],
)
def test_legacy_caption_rejects_separator_indicator_eof_or_trailing_whitespace(
    case_id, caption, tmp_path
):
    source = _legacy_source("table-separator", "default", caption)
    api, cli_exit, cli = _validate_text_with_public_cli(
        source, f"legacy-caption-{case_id}.md", tmp_path
    )
    assert api["valid"] is False
    assert api["exit_code"] == cli_exit == 1
    assert api["ir"] is None
    assert cli == api
    matches = [
        item
        for item in api["diagnostics"]
        if item["code"] == "COMPATIBILITY_VALUE_UNSUPPORTED"
        and item["rule_id"] == "compatibility.table.yaml"
    ]
    assert len(matches) == 1, api["diagnostics"]
    diagnostic = matches[0]
    assert diagnostic["severity"] == "error"
    assert diagnostic["source_range"] is not None
    assert diagnostic["source_range"]["start"]["line"] == 2
    assert diagnostic["actual"] is not None
    assert diagnostic["expected"] is not None
    assert diagnostic["repair"] == {"kind": "remove", "replacement": ""}


def test_legacy_caption_preserves_valid_separator_indicator_boundaries(tmp_path):
    cases = [
        ("dash_no_separator", "-leading", "-leading"),
        ("question_no_separator", "?question", "?question"),
        ("colon_no_separator", ":mapping", ":mapping"),
        ("quoted_dash", '"-"', "-"),
        ("quoted_question", '"?"', "?"),
        ("quoted_colon", '":"', ":"),
    ]
    for case_id, caption, expected in cases:
        source = _legacy_source("table-separator", "default", caption)
        api, cli_exit, cli = _validate_text_with_public_cli(
            source, f"legacy-caption-{case_id}.md", tmp_path
        )
        assert api["valid"] is True, api["diagnostics"]
        assert api["exit_code"] == cli_exit == 0
        assert cli == api
        assert _table_node(api["ir"])["attributes"]["caption"] == expected
