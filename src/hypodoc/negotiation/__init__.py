"""Public renderer capability negotiation with fixed stage ordering."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from jsonschema.exceptions import SchemaError, ValidationError
from packaging.specifiers import InvalidSpecifier, SpecifierSet
from packaging.version import InvalidVersion, Version

from hypodoc.contracts import validate_contract
from hypodoc.protocol import canonical_json


@dataclass(frozen=True, slots=True)
class NegotiationResult:
    compatible: bool
    exit_code: int
    stage: str
    code: str | None
    renderer: str | None
    actual: Any = None
    expected: Any = None
    renderer_version: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "protocol": "hypodoc.negotiation/v1",
            "compatible": self.compatible,
            "exit_code": self.exit_code,
            "stage": self.stage,
            "code": self.code,
            "renderer": self.renderer,
            "renderer_version": self.renderer_version,
            "actual": self.actual,
            "expected": self.expected,
        }

    def to_json(self) -> str:
        return canonical_json(self.to_dict())


def _failure(
    stage: str,
    code: str,
    renderer: str | None,
    renderer_version: str | None,
    actual: Any,
    expected: Any,
    *,
    protocol: bool = False,
) -> NegotiationResult:
    return NegotiationResult(
        compatible=False,
        exit_code=2 if protocol else 1,
        stage=stage,
        code=code,
        renderer=renderer,
        actual=actual,
        expected=expected,
        renderer_version=renderer_version,
    )


def negotiate_capabilities(
    ir: dict[str, Any], manifest: dict[str, Any]
) -> NegotiationResult:
    renderer = manifest.get("renderer") if isinstance(manifest, dict) else None
    renderer_version = (
        manifest.get("renderer_version") if isinstance(manifest, dict) else None
    )
    try:
        validate_contract("capability", manifest)
        specifier = SpecifierSet(manifest["spec_version_range"])
    except (ValidationError, SchemaError, InvalidSpecifier, TypeError, KeyError) as exc:
        return _failure(
            "schema",
            "CAPABILITY_SCHEMA_INVALID",
            renderer if isinstance(renderer, str) else None,
            renderer_version if isinstance(renderer_version, str) else None,
            str(exc),
            "valid hypodoc.capability/v1 manifest",
            protocol=True,
        )

    try:
        spec_version = Version(ir["spec_version"])
    except (KeyError, TypeError, InvalidVersion) as exc:
        return _failure(
            "spec_version",
            "CAPABILITY_SPEC_UNSUPPORTED",
            renderer,
            renderer_version,
            str(exc),
            manifest["spec_version_range"],
        )
    if spec_version not in specifier:
        return _failure(
            "spec_version", "CAPABILITY_SPEC_UNSUPPORTED", renderer,
            renderer_version,
            ir["spec_version"], manifest["spec_version_range"],
        )
    if ir.get("ir_version") not in manifest["ir_versions"]:
        return _failure(
            "ir_version", "CAPABILITY_IR_UNSUPPORTED", renderer,
            renderer_version,
            ir.get("ir_version"), manifest["ir_versions"],
        )
    if ir.get("pandoc_api_version") not in manifest["pandoc_api_versions"]:
        return _failure(
            "pandoc_api", "CAPABILITY_PANDOC_API_UNSUPPORTED", renderer,
            renderer_version,
            ir.get("pandoc_api_version"), manifest["pandoc_api_versions"],
        )
    if ir.get("profile") not in manifest["profiles"]:
        return _failure(
            "profile", "CAPABILITY_PROFILE_UNSUPPORTED", renderer,
            renderer_version,
            ir.get("profile"), manifest["profiles"],
        )
    required = set(ir.get("features_used", []))
    supported = set(manifest["features"])
    missing = sorted(required - supported)
    if missing:
        return _failure(
            "features", "CAPABILITY_FEATURE_UNSUPPORTED", renderer,
            renderer_version,
            missing, sorted(supported),
        )
    return NegotiationResult(
        compatible=True,
        exit_code=0,
        stage="complete",
        code=None,
        renderer=renderer,
        renderer_version=renderer_version,
    )


negotiate = negotiate_capabilities


__all__ = ["NegotiationResult", "negotiate", "negotiate_capabilities"]
