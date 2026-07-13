from __future__ import annotations

import hashlib
import importlib.resources
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
FIXTURES = ROOT / "fixtures" / "m1"


def _canonical_digest(data):
    encoded = json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _digest_hex(value):
    assert isinstance(value, str)
    return value.removeprefix("sha256:")


def _named_resources(root, name):
    for child in root.iterdir():
        if child.is_dir():
            yield from _named_resources(child, name)
        elif child.name == name:
            yield child


def test_source_bundled_runtime_and_emitted_registry_digests_match(public_api, result_data):
    source_path = ROOT / "registry" / "features.json"
    source_registry = json.loads(source_path.read_text(encoding="utf-8")) if source_path.is_file() else {}
    source_digest = _canonical_digest(source_registry)

    try:
        candidates = [
            json.loads(resource.read_text(encoding="utf-8"))
            for resource in _named_resources(importlib.resources.files("hypodoc"), "features.json")
        ]
    except (ModuleNotFoundError, FileNotFoundError):
        candidates = []

    runtime_digest = public_api.registry_digest()
    result = result_data(public_api.validate_path(FIXTURES / "canonical" / "question.md", mode="canonical"))
    assert source_registry, "source registry must contain executable feature data"
    assert source_registry in candidates
    bundled_digest = _canonical_digest(source_registry)
    assert _digest_hex(runtime_digest) == source_digest == bundled_digest
    assert _digest_hex(result["ir"]["registry_digest"]) == source_digest
