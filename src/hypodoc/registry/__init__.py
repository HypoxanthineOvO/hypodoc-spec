"""Read-only access to the canonical feature registry."""

from __future__ import annotations

import hashlib
from importlib import resources
from importlib.resources.abc import Traversable
import json
from pathlib import Path
from typing import Any

from hypodoc.contracts import validate_contract
from hypodoc.protocol import canonical_json


class RegistryError(RuntimeError):
    """Raised when the packaged registry violates its public contract."""


REGISTRY_DOCUMENTS = (
    "spec/hypodoc-markdown.md",
    "spec/migration.md",
    "spec/ai-authoring.md",
    "spec/renderer-consumer-contract.md",
)
REGISTRY_FACTS_START = "<!-- hypodoc-registry-facts:start -->"
REGISTRY_FACTS_END = "<!-- hypodoc-registry-facts:end -->"


def registry_resource() -> Traversable:
    """Return the installed canonical registry as a public package resource."""

    return resources.files("hypodoc").joinpath(
        "resources", "registry", "features.json"
    )


def load_registry() -> dict[str, Any]:
    try:
        resource = registry_resource()
        registry = json.loads(resource.read_text(encoding="utf-8"))
        validate_contract("registry", registry)
    except Exception as exc:
        raise RegistryError(f"feature registry is invalid: {exc}") from exc
    return registry


def registry_digest(registry: dict[str, Any] | None = None) -> str:
    value = load_registry() if registry is None else registry
    encoded = canonical_json(value).encode("utf-8")
    return f"sha256:{hashlib.sha256(encoded).hexdigest()}"


def registry_document_section(registry: dict[str, Any] | None = None) -> str:
    """Generate the exact documentation facts block from the registry authority."""

    value = load_registry() if registry is None else registry
    facts = {
        "ir_version": value["ir_version"],
        "protocol": value["protocol"],
        "registry_digest": registry_digest(value),
        "spec_version": value["spec_version"],
    }
    return "\n".join(
        (
            REGISTRY_FACTS_START,
            "```json",
            canonical_json(facts),
            "```",
            REGISTRY_FACTS_END,
        )
    )


def check_registry_documents(root: str | Path = ".") -> tuple[dict[str, Any], int]:
    """Check candidate documentation against one generated registry facts block."""

    repository = Path(root)
    expected = registry_document_section()
    documents: list[dict[str, str]] = []
    valid = True
    for relative in REGISTRY_DOCUMENTS:
        path = repository / relative
        if not path.is_file():
            status = "missing"
        else:
            try:
                text = path.read_text(encoding="utf-8")
            except (OSError, UnicodeError):
                status = "unreadable"
            else:
                status = "current" if text.count(expected) == 1 else "drifted"
        valid = valid and status == "current"
        documents.append({"path": relative, "status": status})
    report = {
        "protocol": "hypodoc.registry-check/v1",
        "valid": valid,
        "exit_code": 0 if valid else 1,
        "registry_digest": registry_digest(),
        "documents": documents,
    }
    canonical_json(report)
    return report, report["exit_code"]


def directive_index(registry: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {
        feature["syntax"]["canonical_class"]: feature
        for feature in registry["features"]
        if feature["status"] == "implemented"
    }
