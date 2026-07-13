"""Public composition root for HypoDoc validation."""

from __future__ import annotations

import hashlib
from pathlib import Path, PureWindowsPath
from typing import Any, Literal

from hypodoc.contracts import validate_contract
from hypodoc.frontend import PANDOC_API_VERSION, PandocProtocolError, read_markdown
from hypodoc.frontend.align import SourceAlignmentError, align_source_index
from hypodoc.frontend.source_index import SourceIndexError, build_source_index
from hypodoc.protocol import (
    ValidationResult,
    protocol_error,
    valid_result,
    validation_error,
)
from hypodoc.registry import load_registry, registry_digest
from hypodoc.semantics import resolve


ValidationMode = Literal["canonical", "compatibility"]


def validate_text(
    source: str,
    source_name: str = "<memory>",
    mode: ValidationMode = "canonical",
) -> ValidationResult:
    """Validate UTF-8 Markdown text through the pinned Pandoc public spine."""

    if not isinstance(source, str):
        return protocol_error("CONTRACT_INVALID", type(source).__name__, "str")
    if (
        not isinstance(source_name, str)
        or not source_name
        or Path(source_name).is_absolute()
        or PureWindowsPath(source_name).is_absolute()
    ):
        return protocol_error(
            "CONTRACT_INVALID", source_name, "non-empty relative source name"
        )
    if mode not in ("canonical", "compatibility"):
        return protocol_error(
            "CONTRACT_INVALID", mode, ["canonical", "compatibility"]
        )
    try:
        registry = load_registry()
        source_index = build_source_index(source)
        document, pandoc_version = read_markdown(source)
        authoring_identifier_classes = frozenset(
            feature["syntax"]["canonical_class"]
            for feature in registry["features"]
            if feature["status"] == "implemented"
            and any(
                constraint.get("kind") == "symbol_definition"
                and constraint.get("field") == "source_id"
                for constraint in feature["constraints"]
            )
        )
        semantic_children_classes = frozenset(
            feature["syntax"]["canonical_class"]
            for feature in registry["features"]
            if feature["status"] == "implemented"
            and any(
                constraint.get("kind") == "content_model"
                and constraint.get("model") == "semantic_children"
                for constraint in feature["constraints"]
            )
        )
        source_map = align_source_index(
            source_index,
            document,
            authoring_identifier_classes=authoring_identifier_classes,
            semantic_children_classes=semantic_children_classes,
        )
        (
            normalized,
            semantic_nodes,
            extensions,
            diagnostics,
            profile,
            document_features,
        ) = resolve(
            document, registry, mode, source_map
        )
        if diagnostics:
            envelope = {
                "protocol": "hypodoc.diagnostics/v1",
                "diagnostics": diagnostics,
            }
            validate_contract("diagnostics", envelope)
            return validation_error(*diagnostics)
        features_used = sorted(
            {node["feature_id"] for node in semantic_nodes.values()}
            | document_features
        )
        source_sha256 = hashlib.sha256(source.encode("utf-8")).hexdigest()
        ir: dict[str, Any] = {
            "protocol": "hypodoc.ir/v1",
            "spec_version": registry["spec_version"],
            "ir_version": registry["ir_version"],
            "registry_version": registry["protocol"],
            "registry_digest": registry_digest(registry),
            "pandoc_version": pandoc_version,
            "pandoc_api_version": PANDOC_API_VERSION,
            "validation_mode": mode,
            "source_name": source_name,
            "source_sha256": source_sha256,
            "source_digest": f"sha256:{source_sha256}",
            "profile": profile,
            "features_used": features_used,
            "document": normalized,
            "semantic_nodes": semantic_nodes,
            "compatibility_extensions": extensions,
        }
        validate_contract("ir", ir)
        return valid_result(ir)
    except PandocProtocolError as exc:
        return protocol_error(
            exc.code,
            exc.actual,
            exc.expected,
            rule_id=exc.rule_id,
            source_range=(
                exc.source_range.to_dict() if exc.source_range is not None else None
            ),
        )
    except (SourceIndexError, SourceAlignmentError) as exc:
        return protocol_error(
            exc.code,
            exc.actual,
            exc.expected,
            rule_id=exc.rule_id,
            source_range=(
                exc.source_range.to_dict() if exc.source_range is not None else None
            ),
        )
    except Exception as exc:
        return protocol_error("CONTRACT_INVALID", str(exc), "valid runtime contracts")


def validate_path(
    path: str | Path, mode: ValidationMode = "canonical"
) -> ValidationResult:
    """Read and validate a UTF-8 Markdown path without leaking local paths to IR."""

    try:
        source = Path(path).read_bytes().decode("utf-8")
    except (OSError, UnicodeError) as exc:
        return protocol_error("CONTRACT_INVALID", str(exc), "readable UTF-8 input")
    return validate_text(source, source_name=Path(path).name, mode=mode)
