from __future__ import annotations

import json
from pathlib import Path

import pytest

import hypodoc


ROOT = Path(__file__).resolve().parents[2]


def _validate(source, mode):
    return hypodoc.validate_text(source, "compatibility.md", mode=mode).to_dict()


def _flatten(value, prefix=""):
    if isinstance(value, dict):
        for key, item in value.items():
            yield from _flatten(item, f"{prefix}/{key}")
    else:
        yield prefix, value


@pytest.mark.parametrize("style", ["text", "inline", "outline", "card", "plain"])
def test_question_style_aliases_are_sidecars_only(style):
    canonical_source = '::: {.question title="Question"}\nBody.\n:::\n'
    legacy_source = f'::: {{.question title="Question" style="{style}"}}\nBody.\n:::\n'
    canonical = _validate(canonical_source, "canonical")
    compatible = _validate(legacy_source, "compatibility")
    strict = _validate(legacy_source, "canonical")
    assert canonical["valid"] and compatible["valid"]
    assert compatible["ir"]["document"] == canonical["ir"]["document"]
    assert compatible["ir"]["semantic_nodes"] == canonical["ir"]["semantic_nodes"]
    flattened = list(_flatten(compatible["ir"]["compatibility_extensions"]))
    assert any(path.endswith("/style") and value == style for path, value in flattened)
    assert "style" not in json.dumps(compatible["ir"]["document"], sort_keys=True)
    assert strict["valid"] is False
    diagnostic = strict["diagnostics"][0]
    assert diagnostic["code"] == "LEGACY_RENDERER_ATTRIBUTE"
    assert diagnostic["source_range"] is not None
    assert diagnostic["repair"]["kind"] == "remove"


@pytest.mark.parametrize("placement", ["fixed", "here", "float"])
def test_figure_width_and_placement_are_renderer_sidecars(placement):
    canonical_source = '::: {.figure src="figure.png" caption="A figure" label="fig:one"}\n:::\n'
    legacy_source = canonical_source.replace("}", f' width="0.92" placement="{placement}"}}', 1)
    canonical = _validate(canonical_source, "canonical")
    compatible = _validate(legacy_source, "compatibility")
    assert canonical["valid"] and compatible["valid"]
    assert compatible["ir"]["document"] == canonical["ir"]["document"]
    assert compatible["ir"]["semantic_nodes"] == canonical["ir"]["semantic_nodes"]
    flattened = list(_flatten(compatible["ir"]["compatibility_extensions"]))
    assert any(path.endswith("/width") and value == "0.92" for path, value in flattened)
    assert any(path.endswith("/placement") and value == placement for path, value in flattened)
    assert _validate(legacy_source, "canonical")["valid"] is False


def test_document_renderer_options_normalize_to_profile_and_sidecar():
    canonical = hypodoc.validate_path(ROOT / "fixtures/m3/canonical/metadata-profile.md", mode="canonical").to_dict()
    legacy = hypodoc.validate_path(ROOT / "fixtures/m3/compatibility/renderer-document.md", mode="compatibility").to_dict()
    assert canonical["valid"] and legacy["valid"]
    assert legacy["ir"]["profile"] == "book"
    assert legacy["ir"]["document"] == canonical["ir"]["document"]
    flattened = dict(_flatten(legacy["ir"]["compatibility_extensions"]))
    for field, value in {"document_type": "longform", "theme": "classic-readable", "answer_mode": "review", "layout": "standard", "palette": "mono"}.items():
        assert any(path.endswith(f"/{field}") and actual == value for path, actual in flattened.items())
    strict = hypodoc.validate_path(ROOT / "fixtures/m3/compatibility/renderer-document.md", mode="canonical").to_dict()
    assert strict["valid"] is False
    assert all(item["source_range"] is not None for item in strict["diagnostics"])
    assert all(item["repair"]["kind"] in {"remove", "replace"} for item in strict["diagnostics"])


@pytest.mark.parametrize("answer_mode", ["student", "review", "teacher"])
def test_answer_visibility_modes_are_document_sidecars(answer_mode):
    canonical_source = "---\ntitle: Document\n---\n\nText.\n"
    legacy_source = f"---\ntitle: Document\nanswer_mode: {answer_mode}\n---\n\nText.\n"
    canonical = _validate(canonical_source, "canonical")
    legacy = _validate(legacy_source, "compatibility")
    assert canonical["valid"] and legacy["valid"]
    assert legacy["ir"]["document"] == canonical["ir"]["document"]
    assert any(path.endswith("/answer_mode") and value == answer_mode for path, value in _flatten(legacy["ir"]["compatibility_extensions"]))


@pytest.mark.parametrize("field,value", [
    ("theme", "classic-readable"), ("layout", "standard"), ("palette", "mono"),
    ("documentclass", "book"), ("aspectratio", "169"),
    ("footline", "page"), ("logo", "logo.png"),
])
def test_enumerated_document_renderer_fields_are_isolated(field, value):
    profile_line = "profile: book\n" if field == "documentclass" else ""
    canonical_source = f"---\ntitle: Document\n{profile_line}---\n\nText.\n"
    legacy_source = f"---\ntitle: Document\n{field}: {value}\n---\n\nText.\n"
    canonical = _validate(canonical_source, "canonical")
    legacy = _validate(legacy_source, "compatibility")
    assert canonical["valid"] and legacy["valid"]
    assert legacy["ir"]["document"] == canonical["ir"]["document"]
    assert any(path.endswith(f"/{field}") and actual == value for path, actual in _flatten(legacy["ir"]["compatibility_extensions"]))
    assert _validate(legacy_source, "canonical")["valid"] is False


@pytest.mark.parametrize("profile", ["book", "article", "beamer"])
def test_canonical_profiles_are_classified(profile):
    source = f"---\ntitle: Document\nprofile: {profile}\n---\n\nText.\n"
    result = _validate(source, "canonical")
    assert result["valid"] is True
    assert result["ir"]["profile"] == profile
    assert "profile" in result["ir"]["document"]["meta"]


@pytest.mark.parametrize("alias,profile", [
    ("longform", "book"), ("tutorial", "book"), ("manual", "article"),
    ("handbook", "article"), ("handout", "article"), ("short", "article"),
    ("presentation", "beamer"), ("slides", "beamer"),
])
def test_document_type_aliases_normalize_to_classified_profiles(alias, profile):
    canonical_source = f"---\ntitle: Document\nprofile: {profile}\n---\n\nText.\n"
    legacy_source = f"---\ntitle: Document\ndocument_type: {alias}\n---\n\nText.\n"
    canonical = _validate(canonical_source, "canonical")
    legacy = _validate(legacy_source, "compatibility")
    assert canonical["valid"] and legacy["valid"]
    assert legacy["ir"]["profile"] == profile
    assert legacy["ir"]["document"] == canonical["ir"]["document"]


def test_deferred_cheatsheet_grid_fails_closed_in_both_modes():
    legacy_source = (
        '::: {.cheatsheet-grid columns="2" gap="normal"}\n'
        '::: {.cheatsheet-cell type="fact" title="First" priority="high" span="1" keep="true"}\n'
        'First column.\n:::\n\nSecond column.\n:::\n'
    )
    legacy = _validate(legacy_source, "compatibility")
    strict = _validate(legacy_source, "canonical")
    assert legacy["valid"] is False and strict["valid"] is False
    assert legacy["diagnostics"][0]["code"] == "UNKNOWN_DIRECTIVE"
    assert strict["diagnostics"][0]["code"] == "UNKNOWN_DIRECTIVE"


@pytest.mark.parametrize("unknown", ["mystery", "renderer_rule", "default_style"])
def test_compatibility_mode_still_rejects_unknown_fields(unknown):
    source = f'::: {{.question {unknown}="x"}}\nBody.\n:::\n'
    result = _validate(source, "compatibility")
    assert result["valid"] is False
    assert result["diagnostics"][0]["code"] == "UNKNOWN_ATTRIBUTE"


@pytest.mark.parametrize("relative", ["examples/review-question.md", "fixtures/minimal.md"])
def test_repository_legacy_examples_validate_in_compatibility_mode(relative):
    result = hypodoc.validate_path(ROOT / relative, mode="compatibility").to_dict()
    assert result["valid"] is True, result["diagnostics"]
    assert result["ir"]["compatibility_extensions"]
